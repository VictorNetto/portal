"""What the Blue Team may do (D17).

A Blue Team account sees only vulnerabilities that were sent to it: status sent or later,
never a draft, a ready vuln or anything inside a draft report. It accepts a sent vuln and
then records its RV ID, which moves it to fixing; or it assumes the risk instead
(risk_accepted). Once fixed, it asks for the retest or closes the vuln without one. Reports, internal notes, operators and sharing are the red team's and
are never shown.
"""

import uuid
from datetime import UTC, datetime

from fastapi import HTTPException, Request, status
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app import audit
from app.models.attachment import Attachment
from app.models.enums import AuditAction, VulnStatus
from app.models.user import User
from app.models.vulnerability import RvGroup, Vulnerability
from app.services import bt_layout, notifications
from app.services import vulnerability as vuln_svc

RELEASED = (VulnStatus.sent, VulnStatus.fixing, VulnStatus.retesting, VulnStatus.fixed,
            VulnStatus.risk_accepted)


def _released():
    return Vulnerability.deleted_at.is_(None), Vulnerability.status.in_(RELEASED)


def list_vulns(session: Session) -> list[Vulnerability]:
    return list(session.scalars(
        select(Vulnerability).where(*_released()).order_by(Vulnerability.sent_at.desc())))


def get_vuln(session: Session, vuln_id: uuid.UUID, *, for_update: bool = False) -> Vulnerability:
    stmt = select(Vulnerability).where(Vulnerability.id == vuln_id, *_released())
    vuln = session.scalar(stmt.with_for_update() if for_update else stmt)
    if vuln is None:  # unsent or unknown alike: nothing reveals that it exists
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vulnerability not found")
    return vuln


def attachments(session: Session, vuln_id: uuid.UUID) -> list[Attachment]:
    get_vuln(session, vuln_id)
    return list(session.scalars(
        select(Attachment).where(Attachment.vulnerability_id == vuln_id).order_by(Attachment.created_at)))


def attachment(session: Session, attachment_id: uuid.UUID) -> Attachment:
    """A file of a sent vuln. Report files stay with the red team."""
    att = session.get(Attachment, attachment_id)
    if att is None or att.vulnerability_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attachment not found")
    try:
        get_vuln(session, att.vulnerability_id)
    except HTTPException:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Attachment not found") from None
    return att


def accept(session: Session, vuln_id: uuid.UUID, user: User, request: Request) -> Vulnerability:
    """One vuln, from its page: a lote of one."""
    vuln = get_vuln(session, vuln_id, for_update=True)
    if vuln.status != VulnStatus.sent:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Only a sent vuln can be accepted (current: {vuln.status.value})")
    if vuln.accepted_at is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Already accepted")
    _accept_into(session, new_group(session, user.id), [vuln], user, request)
    session.commit()
    session.refresh(vuln)
    return vuln


# --- Lotes (RV groups) ------------------------------------------------------------------
# Vulns accepted together form a lote in Aguardando RV. A lote is exported whole (never part of
# it, never mixed with another) for the tool that creates the RVs, and waits for the RV IDs to
# come back. Its members are the vulns still waiting: sent, accepted, in it. A vuln leaves it,
# back to Novas, when it is taken out or the lote is cancelled; it also leaves when its risk is
# accepted (and an undo then returns it to Novas). Recording an RV ID ends the wait but keeps
# the link, as a record of the lote it came from.

def new_group(session: Session, user_id: uuid.UUID | None, at: datetime | None = None) -> RvGroup:
    n = session.execute(text("SELECT nextval('rv_group_seq')")).scalar_one()
    group = RvGroup(number=n, created_by=user_id, **({"created_at": at} if at else {}))
    session.add(group)
    session.flush()
    return group


def _accept_into(session: Session, group: RvGroup, vulns: list[Vulnerability], user: User,
                 request: Request) -> None:
    now = datetime.now(UTC)
    for vuln in vulns:
        vuln.accepted_at = now
        vuln.accepted_by = user.id
        vuln.rv_group_id = group.id
        vuln.version += 1
        audit.record(
            session, action=AuditAction.accept, user_id=user.id,
            entity_type="vulnerability", entity_id=vuln.id, detail={"lote": group.number}, request=request,
        )
        notifications.vuln_accepted(session, vuln, user)


def accept_many(session: Session, vuln_ids: list[uuid.UUID], user: User, request: Request) -> dict:
    """Accept these vulns as one lote. Those no longer new (accepted meanwhile, decided, or
    gone) are skipped and counted; if none is left, nothing is created (409)."""
    ids = list(dict.fromkeys(vuln_ids))
    vulns = list(session.scalars(
        select(Vulnerability).where(
            Vulnerability.id.in_(ids), *_released(),
            Vulnerability.status == VulnStatus.sent, Vulnerability.accepted_at.is_(None))
        .order_by(Vulnerability.cvss_score.desc().nulls_last(), Vulnerability.internal_id)
        .with_for_update()))
    if not vulns:
        raise HTTPException(status.HTTP_409_CONFLICT, "None of these vulnerabilities is new any more")
    group = new_group(session, user.id)
    _accept_into(session, group, vulns, user, request)
    audit.record(
        session, action=AuditAction.create, user_id=user.id, entity_type="rv_group", entity_id=group.id,
        detail={"lote": group.number, "vulns": len(vulns)}, request=request,
    )
    session.commit()
    session.refresh(group)
    return {"group": _with_count(group, len(vulns)), "accepted": len(vulns), "skipped": len(ids) - len(vulns)}


def _waiting(group_id: uuid.UUID):
    return (Vulnerability.rv_group_id == group_id, *_released(), Vulnerability.status == VulnStatus.sent,
            Vulnerability.accepted_at.is_not(None))


def _with_count(group: RvGroup, n: int) -> RvGroup:
    group.vuln_count = n
    return group


def list_groups(session: Session) -> list[RvGroup]:
    """The lotes still waiting for RV IDs, newest first."""
    rows = session.execute(
        select(RvGroup, func.count(Vulnerability.id))
        .join(Vulnerability, Vulnerability.rv_group_id == RvGroup.id)
        .where(*_released(), Vulnerability.status == VulnStatus.sent, Vulnerability.accepted_at.is_not(None))
        .group_by(RvGroup.id).order_by(RvGroup.number.desc())).all()
    return [_with_count(g, n) for g, n in rows]


def get_group(session: Session, group_id: uuid.UUID, *, for_update: bool = False) -> tuple[RvGroup, list]:
    stmt = select(RvGroup).where(RvGroup.id == group_id)
    group = session.scalar(stmt.with_for_update() if for_update else stmt)
    members = [] if group is None else list(session.scalars(
        select(Vulnerability).where(*_waiting(group.id))
        .order_by(Vulnerability.cvss_score.desc().nulls_last(), Vulnerability.internal_id)))
    if not members:  # unknown, or nothing left waiting in it
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Lote not found")
    return group, members


def export_group(session: Session, group_id: uuid.UUID, fmt: str, user: User, request: Request) -> tuple[bytes, str]:
    """The whole lote, as a file for the RV tool. Can be downloaded again at any time."""
    group, members = get_group(session, group_id, for_update=True)
    layout, _row = bt_layout.get(session)   # the columns the admin set (Integração Blue Team)
    data = bt_layout.file(layout, group, members, fmt)
    group.exported_at = datetime.now(UTC)
    group.exported_by = user.id
    group.export_count += 1
    audit.record(
        session, action=AuditAction.export, user_id=user.id, entity_type="rv_group", entity_id=group.id,
        detail={"lote": group.number, "format": fmt, "vulns": len(members)}, request=request,
    )
    session.commit()
    return data, f"lote-{group.number:04d}.{fmt}"


def _leave_group(vuln: Vulnerability) -> None:
    """Back to Novas: neither accepted nor in a lote."""
    vuln.accepted_at = vuln.accepted_by = vuln.rv_group_id = None
    vuln.version += 1


def cancel_group(session: Session, group_id: uuid.UUID, user: User, request: Request) -> int:
    """Undo the acceptance of a whole lote: its waiting vulns go back to Novas."""
    group, members = get_group(session, group_id, for_update=True)
    for vuln in members:
        _leave_group(vuln)
        audit.record(
            session, action=AuditAction.update, user_id=user.id, entity_type="vulnerability",
            entity_id=vuln.id, detail={"left_lote": group.number, "back_to": "new"}, request=request,
        )
    audit.record(
        session, action=AuditAction.delete, user_id=user.id, entity_type="rv_group", entity_id=group.id,
        detail={"lote": group.number, "vulns": len(members)}, request=request,
    )
    session.commit()
    return len(members)


def remove_from_group(session: Session, group_id: uuid.UUID, vuln_id: uuid.UUID, user: User,
                      request: Request) -> Vulnerability:
    """Take one vuln out of its lote, back to Novas."""
    group, members = get_group(session, group_id, for_update=True)
    vuln = next((v for v in members if v.id == vuln_id), None)
    if vuln is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "This vulnerability is not waiting in this lote")
    _leave_group(vuln)
    audit.record(
        session, action=AuditAction.update, user_id=user.id, entity_type="vulnerability",
        entity_id=vuln.id, detail={"left_lote": group.number, "back_to": "new"}, request=request,
    )
    session.commit()
    session.refresh(vuln)
    return vuln


def accept_risk(session: Session, vuln_id: uuid.UUID, reason: str, user: User, request: Request) -> Vulnerability:
    """sent -> risk_accepted: the team will not fix it, and says why. Accepted or not."""
    vuln = get_vuln(session, vuln_id, for_update=True)
    if vuln.status != VulnStatus.sent:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Only a sent vuln can have its risk accepted (current: {vuln.status.value})")
    vuln.status = VulnStatus.risk_accepted
    vuln.rv_group_id = None  # it leaves its lote: no RV ID is coming for it
    vuln.risk_accepted_at = datetime.now(UTC)
    vuln.risk_accepted_by = user.id
    vuln.risk_reason = reason.strip()
    vuln.version += 1
    audit.record(
        session, action=AuditAction.status_change, user_id=user.id,
        entity_type="vulnerability", entity_id=vuln.id,
        detail={"from": "sent", "to": "risk_accepted", "reason": vuln.risk_reason}, request=request,
    )
    notifications.vuln_changed(session, vuln, "sent", "risk_accepted", user, reason=vuln.risk_reason)
    session.commit()
    session.refresh(vuln)
    return vuln


def undo_risk(session: Session, vuln_id: uuid.UUID, user: User, request: Request) -> Vulnerability:
    """risk_accepted -> sent: the team will fix it after all. It goes back to Novas, to be
    accepted (into a lote) again; the old reason is kept in the audit log."""
    vuln = get_vuln(session, vuln_id, for_update=True)
    if vuln.status != VulnStatus.risk_accepted:
        raise HTTPException(
            status.HTTP_409_CONFLICT, f"Only a risk-accepted vuln can be reopened (current: {vuln.status.value})")
    reason = vuln.risk_reason
    vuln.status = VulnStatus.sent
    vuln.risk_accepted_at = vuln.risk_accepted_by = vuln.risk_reason = None
    vuln.accepted_at = vuln.accepted_by = vuln.rv_group_id = None
    vuln.version += 1
    audit.record(
        session, action=AuditAction.status_change, user_id=user.id,
        entity_type="vulnerability", entity_id=vuln.id,
        detail={"from": "risk_accepted", "to": "sent", "previous_reason": reason}, request=request,
    )
    notifications.vuln_changed(session, vuln, "risk_accepted", "sent", user)
    session.commit()
    session.refresh(vuln)
    return vuln


def transition(session: Session, vuln_id: uuid.UUID, to: VulnStatus, user: User, request: Request) -> Vulnerability:
    """fixing -> retesting (the fix is ready, the red team checks it) or fixing -> fixed (the team
    closes it without a retest). The retest's outcome stays with the red team."""
    vuln = get_vuln(session, vuln_id, for_update=True)
    return vuln_svc.apply_transition(session, vuln, to, user, request, vuln_svc.BLUE_TEAM_TRANSITIONS)


def set_rv(session: Session, vuln_id: uuid.UUID, rv_id: str, user: User, request: Request) -> Vulnerability:
    vuln = get_vuln(session, vuln_id, for_update=True)
    if vuln.status == VulnStatus.sent and vuln.accepted_at is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Accept the vuln before recording its RV ID")
    return vuln_svc.apply_rv(session, vuln, rv_id, user, request)
