"""In-app notifications: what someone has to do next.

A notice is a to-do. It is created when a status change leaves an action to someone, and it is
resolved by itself when that action is taken, by whoever takes it: any later status change of
the record resolves its open notices, and the ones about a whole report or batch are resolved
when nothing in it is left to do. Called by the services that change a status, inside their
transaction. Nobody gets a to-do for something they have just done themselves, except a failed
report send, which leaves the report blocked until someone retries.

Who acts. On the red team, a vuln's operators (else its report's operators, else its creator),
among the roles that can write; viewers only follow. Sending is for administrators only, so
"send it" goes to every active admin, and so does a failed email: email is not about one
record, so its notice hangs on a fixed id (entity_type "email"). On the Blue Team, every active blue_team
account: the team shares one queue. Imports (vulns:import) notify nobody.

| kind                    | the action                                        | who       | resolved when |
|-------------------------|---------------------------------------------------|-----------|---------------|
| vuln.to_complete        | a tool created a draft: review and complete it    | red team  | the vuln moves on |
| vuln.to_send            | it is ready (completed, from a tool): send it      | admins    | the vuln moves on |
| batch.review            | a tool run left N drafts/ready vulns (one notice) | red team  | none of the batch is left draft/ready |
| vuln.retest_requested   | the fix is ready: retest it                       | red team  | the retest passes or fails |
| vuln.corrected          | an admin moved it back: act on it again           | whoever acts in the new status (admins for ready) | the vuln moves on |
| email.failed            | an email could not be delivered (one open notice, counting) | admins | an email goes out again |
| blue_team.new_vulns       | new vulns arrived: accept them or accept the risk | blue_team   | all of them decided |
| vuln.risk_undone        | the accepted risk was undone: decide again        | blue_team   | the vuln moves on |
| vuln.retest_failed      | the retest failed: get it fixed again             | blue_team   | the vuln moves on |
"""

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models.enums import UserRole, VulnStatus
from app.models.notification import Notification
from app.models.report import Report
from app.models.user import ApiKey, User
from app.models.vulnerability import VulnBatch, Vulnerability

_WRITERS = (UserRole.admin, UserRole.write_all, UserRole.write_restricted)
# Where a corrected vuln lands decides who has to act on it.
_RED_TEAM_ACTS = ("draft", "ready", "retesting")
_BLUE_TEAM_ACTS = ("sent", "fixing")


def _now():
    return datetime.now(UTC).replace(tzinfo=None)


def _actor_name(actor) -> str | None:
    if isinstance(actor, User):
        return actor.shown_name
    if isinstance(actor, ApiKey):
        return f"api:{actor.key_prefix}"
    return None


def _red_team(session: Session, vuln: Vulnerability) -> set[User]:
    """Who must act on a vuln: its operators, else its report's, else its creator."""
    people = set(vuln.operators)
    if not people and vuln.report_id:
        report = session.get(Report, vuln.report_id)
        people = set(report.operators) if report else set()
    if not people:
        creator = session.get(User, vuln.created_by)
        people = {creator} if creator else set()
    return {u for u in people if u.role in _WRITERS}


def _report_team(session: Session, report: Report) -> set[User]:
    people = set(report.operators)
    creator = session.get(User, report.created_by)
    if creator:
        people.add(creator)
    return {u for u in people if u.role in _WRITERS}


def _senders(session: Session) -> set[User]:
    """Who sends (only administrators): asked to send what is ready, or to retry a failed send."""
    return set(session.scalars(select(User).where(User.role == UserRole.admin, User.is_active.is_(True))))


def _blue_team_team(session: Session) -> set[User]:
    return set(session.scalars(select(User).where(User.role == UserRole.blue_team, User.is_active.is_(True))))


def _add(session: Session, users, kind: str, entity_type: str, entity_id, params: dict, *, skip=None) -> None:
    for u in {u for u in users if u.is_active and u.id != skip}:
        session.add(Notification(user_id=u.id, kind=kind, entity_type=entity_type,
                                 entity_id=entity_id, params=params))


def resolve(session: Session, entity_type: str, entity_id, kinds: tuple[str, ...] | None = None) -> None:
    """The action asked of these notices was taken: they are done (and read)."""
    stmt = update(Notification).where(
        Notification.entity_type == entity_type, Notification.entity_id == entity_id,
        Notification.resolved_at.is_(None))
    if kinds:
        stmt = stmt.where(Notification.kind.in_(kinds))
    now = _now()
    session.execute(stmt.values(resolved_at=now, read_at=func.coalesce(Notification.read_at, now)),
                    execution_options={"synchronize_session": False})


def _vuln_params(vuln: Vulnerability, actor=None, **extra) -> dict:
    return {"internal_id": vuln.internal_id, "identifier": vuln.identifier,
            **({"actor": _actor_name(actor)} if _actor_name(actor) else {}),
            **{k: v for k, v in extra.items() if v is not None}}


def _blue_team_params(vuln: Vulnerability, **extra) -> dict:
    """What the Blue Team is told: no red team names (it never sees operators)."""
    return {"internal_id": vuln.internal_id, "identifier": vuln.identifier, **extra}


def _settle_groups(session: Session, vuln: Vulnerability) -> None:
    """Resolve the report- and batch-wide notices once nothing in them is left to do."""
    session.flush()
    if vuln.report_id:
        undecided = session.scalar(select(Vulnerability.id).where(
            Vulnerability.report_id == vuln.report_id, Vulnerability.deleted_at.is_(None),
            Vulnerability.status == VulnStatus.sent, Vulnerability.accepted_at.is_(None)).limit(1))
        if undecided is None:
            resolve(session, "report", vuln.report_id, ("blue_team.new_vulns",))
    if vuln.batch_id:
        batch = session.scalar(select(VulnBatch).where(VulnBatch.internal_id == vuln.batch_id))
        pending = session.scalar(select(Vulnerability.id).where(
            Vulnerability.batch_id == vuln.batch_id, Vulnerability.deleted_at.is_(None),
            Vulnerability.status.in_((VulnStatus.draft, VulnStatus.ready))).limit(1))
        if batch and pending is None:
            resolve(session, "batch", batch.id)


def _in_draft_report(vuln: Vulnerability) -> bool:
    from app.services.vulnerability import is_in_report
    return is_in_report(vuln)


def vuln_changed(session: Session, vuln: Vulnerability, frm: str, to: str, actor, **extra) -> None:
    """A lifecycle step: what it asked for is done, and it may ask something of someone else."""
    resolve(session, "vulnerability", vuln.id)
    _settle_groups(session, vuln)
    skip = actor.id if isinstance(actor, User) else None
    if to == "retesting":
        _add(session, _red_team(session, vuln), "vuln.retest_requested", "vulnerability", vuln.id,
             _vuln_params(vuln, actor), skip=skip)
    elif (frm, to) == ("draft", "ready") and not _in_draft_report(vuln):
        _add(session, _senders(session), "vuln.to_send", "vulnerability", vuln.id,
             _vuln_params(vuln, actor), skip=skip)
    elif (frm, to) == ("retesting", "fixing"):
        _add(session, _blue_team_team(session), "vuln.retest_failed", "vulnerability", vuln.id,
             _blue_team_params(vuln), skip=skip)
    elif (frm, to) == ("risk_accepted", "sent"):
        _add(session, _blue_team_team(session), "vuln.risk_undone", "vulnerability", vuln.id,
             _blue_team_params(vuln), skip=skip)
    elif (frm, to) == ("ready", "sent"):   # sent alone (a report's vulns are announced by report_sent)
        _add(session, _blue_team_team(session), "blue_team.new_vulns", "vulnerability", vuln.id,
             _blue_team_params(vuln, count=1), skip=skip)


def vuln_gone(session: Session, vuln: Vulnerability) -> None:
    """Deleted: nothing is left to do on it, and the groups it was in may be settled."""
    resolve(session, "vulnerability", vuln.id)
    _settle_groups(session, vuln)


def report_gone(session: Session, report: Report, vulns: list[Vulnerability]) -> None:
    """A draft report deleted with its vulns: their to-dos and its own go too."""
    for v in vulns:
        resolve(session, "vulnerability", v.id)
    resolve(session, "report", report.id)


def vuln_joined_report(session: Session, vuln: Vulnerability) -> None:
    """Linked into a draft report: it is sent with the report, so "send it" no longer applies."""
    resolve(session, "vulnerability", vuln.id, ("vuln.to_send",))


def vuln_left_report(session: Session, vuln: Vulnerability, actor) -> None:
    """Taken out of a draft report: a ready one is a standalone ready vuln, for an admin to send."""
    if vuln.status == VulnStatus.ready:
        _add(session, _senders(session), "vuln.to_send", "vulnerability", vuln.id,
             _vuln_params(vuln, actor), skip=actor.id if isinstance(actor, User) else None)


def vuln_accepted(session: Session, vuln: Vulnerability, actor) -> None:
    """The Blue Team took it: the decision asked for is made (the RV ID is the same person's)."""
    resolve(session, "vulnerability", vuln.id)
    _settle_groups(session, vuln)


def vuln_corrected(session: Session, vuln: Vulnerability, frm: str, to: str, reason: str, actor) -> None:
    resolve(session, "vulnerability", vuln.id)
    _settle_groups(session, vuln)
    params = {"from": frm, "to": to, "reason": reason}
    skip = actor.id if isinstance(actor, User) else None
    if to == "ready":      # what is left is sending it, which administrators do
        _add(session, _senders(session), "vuln.corrected", "vulnerability", vuln.id,
             _vuln_params(vuln, actor, **params), skip=skip)
    elif to in _RED_TEAM_ACTS:
        _add(session, _red_team(session, vuln), "vuln.corrected", "vulnerability", vuln.id,
             _vuln_params(vuln, actor, **params), skip=skip)
    elif to in _BLUE_TEAM_ACTS:
        _add(session, _blue_team_team(session), "vuln.corrected", "vulnerability", vuln.id,
             _blue_team_params(vuln, **params), skip=skip)


def vuln_created_by_tool(session: Session, vuln: Vulnerability, key: ApiKey) -> None:
    """A tool created a vuln through the API: someone has to review it. One notice per batch."""
    people = _red_team(session, vuln)
    if vuln.batch_id:
        batch = session.scalar(select(VulnBatch).where(VulnBatch.internal_id == vuln.batch_id))
        if batch is None:
            return
        session.flush()
        for u in people:
            open_ = session.scalar(select(Notification).where(
                Notification.user_id == u.id, Notification.kind == "batch.review",
                Notification.entity_id == batch.id, Notification.resolved_at.is_(None)))
            if open_:  # the run goes on: the same notice counts one more
                open_.params = {**open_.params, "count": open_.params.get("count", 0) + 1}
                open_.read_at = None
            else:
                _add(session, [u], "batch.review", "batch", batch.id,
                     {"batch": batch.internal_id, "count": 1, "actor": _actor_name(key)})
        return
    if vuln.status == VulnStatus.ready:
        _add(session, _senders(session), "vuln.to_send", "vulnerability", vuln.id, _vuln_params(vuln, key))
    else:
        _add(session, people, "vuln.to_complete", "vulnerability", vuln.id, _vuln_params(vuln, key))


def report_sent(session: Session, report: Report, vulns: list[Vulnerability], actor) -> None:
    resolve(session, "report", report.id)
    for v in vulns:  # a vuln sent with the report has nothing left to complete or send
        resolve(session, "vulnerability", v.id)
        if v.batch_id:
            _settle_groups(session, v)
    if vulns:
        _add(session, _blue_team_team(session), "blue_team.new_vulns", "report", report.id,
             {"count": len(vulns), "internal_id": report.internal_id, "name": report.name}, skip=actor.id if isinstance(actor, User) else None)


# Email is not about one record: its notices hang on this fixed id (entity_type "email").
EMAIL = uuid.UUID(int=0)


def email_result(session: Session, ok: bool, subject: str, error: str | None = None) -> None:
    """After every email the dispatcher tries. A failure is one open notice per administrator
    (the next failures count on it, with the latest subject and error); a success resolves it,
    since email works again. The caller commits."""
    if ok:
        resolve(session, "email", EMAIL, ("email.failed",))
        return
    for u in _senders(session):
        open_ = session.scalar(select(Notification).where(
            Notification.user_id == u.id, Notification.kind == "email.failed",
            Notification.resolved_at.is_(None)))
        params = {"name": subject[:200], "reason": (error or "")[:300]}
        if open_:
            open_.params = {**params, "count": open_.params.get("count", 1) + 1}
            open_.read_at = None
        else:
            _add(session, [u], "email.failed", "email", EMAIL, {**params, "count": 1})
