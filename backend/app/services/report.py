"""Report business rules (SPEC §3, §6, §7, §15.5–15.7; decisions D1, D4).

Reports are edited under a write lock (see report_lock). A draft report owns its
vulnerabilities; deleting the draft removes them too (D1). Once sent the
report is immutable except for its internal notes.
"""

import uuid

from fastapi import HTTPException, Request, status
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app import access, audit
from app.models.enums import AuditAction, ReportStatus, VulnStatus
from app.models.report import Report, ReportSection
from app.models.user import User
from app.models.vulnerability import Vulnerability
from app.schemas.report import (
    LockInfo,
    ReportCreate,
    ReportListItem,
    ReportOut,
    ReportUpdate,
    SectionCreate,
    SectionOut,
    SectionUpdate,
)
from app.schemas.vulnerability import OperatorRef, VulnCreate, VulnListItem
from app.services import notifications, report_lock
from app.services.vulnerability import _resolve_operators

# Pre-filled on creation (SPEC §6/§7); the operator rewrites it.
DEFAULT_EXECUTIVE_SUMMARY = """### Objetivo
Descreva o objetivo e o contexto do teste.

### Principais resultados
Resuma os achados mais relevantes e o nível de risco geral.

### Recomendações
Liste as ações prioritárias recomendadas.
"""

_DRAFT_FIELDS = {
    "name", "client_name", "start_date", "end_date", "executive_summary_md",
    "introduction_md", "test_type", "demand_origin", "environment", "scope",
    "test_model", "internal_notes", "operators",
}


def _next_report_internal_id(session: Session) -> str:
    n = session.execute(text("SELECT nextval('report_seq')")).scalar_one()
    return f"OP-{n:04d}"


def get_report(
    session: Session, report_id: uuid.UUID, user: User, *, for_update: bool = False,
    write: bool = False,
) -> Report:
    """A live report `user` may read (404 otherwise, D10); with `write`, one they may change."""
    stmt = select(Report).where(Report.id == report_id)
    if for_update:
        stmt = stmt.with_for_update()
    report = session.scalar(stmt)
    if report is None or report.deleted_at is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Report not found")
    if write:
        access.require_write_report(user, report)
    else:
        access.require_read_report(user, report)
    return report


def _vulns_of(session: Session, report: Report) -> list[Vulnerability]:
    vulns = list(
        session.scalars(
            select(Vulnerability).where(
                Vulnerability.report_id == report.id, Vulnerability.deleted_at.is_(None)
            )
        )
    )
    # Highest CVSS first (SPEC §7); unscored last.
    vulns.sort(key=lambda v: (v.cvss_score is None, -(float(v.cvss_score or 0)), v.created_at))
    return vulns


def _lock_info(session: Session, report: Report, user: User) -> LockInfo | None:
    if report.status != ReportStatus.draft or not report_lock.is_active(report):
        return None
    holder = session.get(User, report.lock_user_id)
    if holder is None:
        return None
    return LockInfo(
        holder_id=holder.id,
        holder_username=holder.username,
        holder_name=holder.shown_name,
        acquired_at=report.lock_acquired_at,
        expires_at=report.lock_last_activity_at + report_lock.LOCK_TTL,
        mine=holder.id == user.id,
    )


def _base(session: Session, report: Report, user: User, vulns: list[Vulnerability]) -> dict:
    scored = [float(v.cvss_score) for v in vulns if v.cvss_score is not None]
    return dict(
        fixed_count=sum(v.status == VulnStatus.fixed for v in vulns),
        closed_count=sum(v.status in (VulnStatus.fixed, VulnStatus.risk_accepted) for v in vulns),
        # A draft report is sent once it has vulns and none of them is still a draft.
        draft_count=sum(v.status == VulnStatus.draft for v in vulns),
        id=report.id, internal_id=report.internal_id, name=report.name,
        client_name=report.client_name, status=report.status,
        operators=[OperatorRef.model_validate(o) for o in report.operators],
        viewers=[OperatorRef.model_validate(o) for o in report.viewers],
        created_by=report.created_by,
        vuln_count=len(vulns), max_cvss=max(scored) if scored else None,
        start_date=report.start_date, end_date=report.end_date,
        lock=_lock_info(session, report, user), sent_at=report.sent_at,
        created_at=report.created_at, updated_at=report.updated_at,
    )


def to_list_item(session: Session, report: Report, user: User) -> ReportListItem:
    return ReportListItem(**_base(session, report, user, _vulns_of(session, report)))


def to_out(session: Session, report: Report, user: User) -> ReportOut:
    vulns = _vulns_of(session, report)
    sections = sorted(report.sections, key=lambda s: s.position)
    return ReportOut(
        **_base(session, report, user, vulns),
        sending=report.sending, send_error=report.send_error,
        executive_summary_md=report.executive_summary_md,
        introduction_md=report.introduction_md,
        test_type=report.test_type, demand_origin=report.demand_origin,
        environment=report.environment, scope=report.scope, test_model=report.test_model,
        internal_notes=report.internal_notes,
        export_hidden=report.export_hidden or [],
        sections=[SectionOut.model_validate(s) for s in sections],
        vulnerabilities=[VulnListItem.model_validate(v) for v in vulns],
    )


# --- CRUD ------------------------------------------------------------------

def list_reports(session: Session, user: User) -> list[ReportListItem]:
    conditions = [Report.deleted_at.is_(None)]
    visible = access.report_visible_clause(user)
    if visible is not None:
        conditions.append(visible)
    reports = session.scalars(select(Report).where(*conditions).order_by(Report.updated_at.desc()))
    return [to_list_item(session, r, user) for r in reports]


def read(session: Session, report_id: uuid.UUID, user: User, request: Request) -> ReportOut:
    report = get_report(session, report_id, user)
    # D8: who read which report, and when.
    audit.record(
        session, action=AuditAction.read, user_id=user.id,
        entity_type="report", entity_id=report.id, request=request,
    )
    session.commit()
    return to_out(session, report, user)


def create(session: Session, body: ReportCreate, user: User, request: Request) -> ReportOut:
    now = report_lock.utcnow()
    report = Report(
        name=body.name.strip(),
        client_name=body.client_name,
        start_date=body.start_date,
        end_date=body.end_date,
        status=ReportStatus.draft,
        executive_summary_md=DEFAULT_EXECUTIVE_SUMMARY,
        created_by=user.id,
        # The creator starts out holding the lock, so they can keep writing.
        lock_user_id=user.id, lock_acquired_at=now, lock_last_activity_at=now,
    )
    report.operators = _resolve_operators(session, body.operator_ids)
    report.viewers = access.resolve_users(session, body.viewer_ids, "viewer")
    if body.template_id is not None:
        _apply_template(session, report, body.template_id, user)
    session.add(report)
    session.flush()
    audit.record(
        session, action=AuditAction.create, user_id=user.id,
        entity_type="report", entity_id=report.id,
        detail={"template_id": str(body.template_id)} if body.template_id else None,
        request=request,
    )
    session.commit()
    session.refresh(report)
    return to_out(session, report, user)


def _apply_template(session: Session, report: Report, template_id: uuid.UUID, user: User) -> None:
    """Copy a template's text into a new report. The copy is independent: later changes
    to the template never reach the report."""
    from app.services import report_template

    try:
        tpl = report_template.get_usable(session, template_id, user)
    except HTTPException:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "Unknown template") from None
    report.template_id = tpl.id
    report.executive_summary_md = tpl.executive_summary_md
    report.introduction_md = tpl.introduction_md
    report.sections = [
        ReportSection(position=i, title=s["title"], content_markdown=s.get("content_markdown"))
        for i, s in enumerate(tpl.sections or [], start=1)
    ]


def update(
    session: Session, report_id: uuid.UUID, body: ReportUpdate, user: User, request: Request
) -> ReportOut:
    report = get_report(session, report_id, user, for_update=True, write=True)
    changes = body.model_dump(exclude_unset=True)
    set_operators = "operator_ids" in changes
    op_ids = changes.pop("operator_ids", None)
    set_viewers = "viewer_ids" in changes
    viewer_ids = changes.pop("viewer_ids", None)
    requested = (
        set(changes) | ({"operators"} if set_operators else set())
        | ({"viewers"} if set_viewers else set())
    )

    if "name" in changes and not (changes["name"] or "").strip():
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "name cannot be empty")

    if report.status == ReportStatus.sent:
        # Immutable, except internal notes and sharing (no lock needed: single field each).
        extra = requested - {"internal_notes", "viewers"}
        if extra:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_ENTITY,
                "A sent report only allows internal_notes and sharing: "
                + ", ".join(sorted(extra)),
            )
    else:
        report_lock.require_editable(report, user)  # 409 if being sent / no lock

    start = changes.get("start_date", report.start_date)
    end = changes.get("end_date", report.end_date)
    if start and end and end < start:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY, "end_date must not be before start_date"
        )

    for field, value in changes.items():
        setattr(report, field, value.strip() if field == "name" else value)
    if set_operators:
        report.operators = _resolve_operators(session, op_ids or [], report.operators)
    if set_viewers:
        report.viewers = access.resolve_users(session, viewer_ids or [], "viewer", report.viewers)

    audit.record(
        session, action=AuditAction.update, user_id=user.id,
        entity_type="report", entity_id=report.id,
        detail={"fields": sorted(requested)}, request=request,
    )
    session.commit()
    session.refresh(report)
    return to_out(session, report, user)


def set_export_sections(
    session: Session, report_id: uuid.UUID, hidden: list[str] | None, sections: dict,
    user: User, request: Request,
) -> dict:
    """Which sections go into the report's documents. A presentation choice, not content:
    any status, no lock (an editor holding it keeps its unsaved text)."""
    report = get_report(session, report_id, user, for_update=True, write=True)
    by_id = {s.id: s for s in report.sections}
    unknown = [str(i) for i in sections if i not in by_id]
    if unknown:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Section not found: " + ", ".join(unknown))
    changed: dict = {}
    if hidden is not None and sorted(report.export_hidden or []) != hidden:
        report.export_hidden = hidden
        changed["export_hidden"] = hidden
    for sid, on in sections.items():
        if by_id[sid].exported != on:
            by_id[sid].exported = on
            changed.setdefault("sections", {})[str(sid)] = on
    if changed:
        audit.record(
            session, action=AuditAction.update, user_id=user.id,
            entity_type="report", entity_id=report.id, detail=changed, request=request,
        )
    session.commit()
    return {"export_hidden": report.export_hidden or [],
            "sections": {s.id: s.exported for s in report.sections}}


def delete(session: Session, report_id: uuid.UUID, user: User, request: Request) -> None:
    """D1: only a draft report can be deleted; its (draft) vulns go with it."""
    report = get_report(session, report_id, user, for_update=True)
    access.require_delete_report(user, report)
    if report.status != ReportStatus.draft or report.sending:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Only draft reports can be deleted (D1)"
        )
    if report_lock.is_active(report) and not report_lock.held_by(report, user):
        raise HTTPException(
            status.HTTP_409_CONFLICT, "The report is locked by another operator"
        )
    now = report_lock.utcnow()
    vulns = _vulns_of(session, report)
    for v in vulns:
        v.deleted_at = now
    report.deleted_at = now
    report.lock_user_id = None
    audit.record(
        session, action=AuditAction.delete, user_id=user.id,
        entity_type="report", entity_id=report.id,
        detail={"vulns_removed": len(vulns)}, request=request,
    )
    notifications.report_gone(session, report, vulns)
    session.commit()


# --- Lock (§3, D4) ---------------------------------------------------------

def acquire_lock(session: Session, report_id: uuid.UUID, user: User) -> ReportOut:
    report = get_report(session, report_id, user, for_update=True, write=True)
    if report.status != ReportStatus.draft or report.sending:
        raise HTTPException(status.HTTP_409_CONFLICT, "This report is no longer editable")
    now = report_lock.utcnow()
    if report_lock.is_active(report, now) and report.lock_user_id != user.id:
        holder = session.get(User, report.lock_user_id)
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"The report is locked by {holder.shown_name if holder else 'another operator'} "
            f"until {(report.lock_last_activity_at + report_lock.LOCK_TTL):%H:%M} (UTC) "
            "unless they stop working on it",
        )
    if not report_lock.held_by(report, user, now):
        report.lock_acquired_at = now
    report.lock_user_id = user.id
    report.lock_last_activity_at = now
    session.commit()
    session.refresh(report)
    return to_out(session, report, user)


def heartbeat(session: Session, report_id: uuid.UUID, user: User) -> ReportOut:
    """Keep-alive while the editor is open and the operator is active."""
    report = get_report(session, report_id, user, for_update=True, write=True)
    report_lock.require_editable(report, user)  # also bumps the activity clock
    session.commit()
    session.refresh(report)
    return to_out(session, report, user)


def release_lock(session: Session, report_id: uuid.UUID, user: User) -> None:
    report = get_report(session, report_id, user, for_update=True, write=True)
    if report_lock.is_active(report) and report.lock_user_id != user.id:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "The lock is held by another operator"
        )
    report.lock_user_id = None
    report.lock_acquired_at = None
    report.lock_last_activity_at = None
    session.commit()


def force_release(
    session: Session, report_id: uuid.UUID, admin: User, request: Request
) -> None:
    """D4: an admin frees a lock held by someone else; always audited."""
    report = get_report(session, report_id, admin, for_update=True, write=True)
    previous = session.get(User, report.lock_user_id) if report_lock.is_active(report) else None
    report.lock_user_id = None
    report.lock_acquired_at = None
    report.lock_last_activity_at = None
    audit.record(
        session, action=AuditAction.lock_override, user_id=admin.id,
        entity_type="report", entity_id=report.id,
        detail={"previous_holder": previous.username if previous else None}, request=request,
    )
    session.commit()


# --- Free-form sections (§15.6) --------------------------------------------

def _locked_draft(session: Session, report_id: uuid.UUID, user: User) -> Report:
    report = get_report(session, report_id, user, for_update=True, write=True)
    report_lock.require_editable(report, user)
    return report


def _get_section(report: Report, section_id: uuid.UUID) -> ReportSection:
    for s in report.sections:
        if s.id == section_id:
            return s
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Section not found")


def add_section(
    session: Session, report_id: uuid.UUID, body: SectionCreate, user: User, request: Request
) -> ReportOut:
    report = _locked_draft(session, report_id, user)
    position = max((s.position for s in report.sections), default=0) + 1
    report.sections.append(
        ReportSection(position=position, title=body.title.strip(),
                      content_markdown=body.content_markdown, exported=body.exported)
    )
    audit.record(
        session, action=AuditAction.update, user_id=user.id,
        entity_type="report", entity_id=report.id,
        detail={"section_added": body.title.strip()}, request=request,
    )
    session.commit()
    session.refresh(report)
    return to_out(session, report, user)


def update_section(
    session: Session, report_id: uuid.UUID, section_id: uuid.UUID, body: SectionUpdate,
    user: User, request: Request,
) -> ReportOut:
    report = _locked_draft(session, report_id, user)
    section = _get_section(report, section_id)
    changes = body.model_dump(exclude_unset=True)
    if "title" in changes:
        if not (changes["title"] or "").strip():
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "title cannot be empty")
        section.title = changes["title"].strip()
    if "content_markdown" in changes:
        section.content_markdown = changes["content_markdown"]
    audit.record(
        session, action=AuditAction.update, user_id=user.id,
        entity_type="report", entity_id=report.id,
        detail={"section_updated": section.title}, request=request,
    )
    session.commit()
    session.refresh(report)
    return to_out(session, report, user)


def delete_section(
    session: Session, report_id: uuid.UUID, section_id: uuid.UUID, user: User, request: Request
) -> ReportOut:
    report = _locked_draft(session, report_id, user)
    section = _get_section(report, section_id)
    title = section.title
    report.sections.remove(section)
    session.flush()
    # Close the gap, ascending so no two rows ever share a position.
    for index, s in enumerate(sorted(report.sections, key=lambda x: x.position), start=1):
        if s.position != index:
            s.position = index
            session.flush()
    audit.record(
        session, action=AuditAction.update, user_id=user.id,
        entity_type="report", entity_id=report.id,
        detail={"section_removed": title}, request=request,
    )
    session.commit()
    session.refresh(report)
    return to_out(session, report, user)


def reorder_sections(
    session: Session, report_id: uuid.UUID, ids: list[uuid.UUID], user: User, request: Request
) -> ReportOut:
    report = _locked_draft(session, report_id, user)
    existing = {s.id: s for s in report.sections}
    if sorted(map(str, ids)) != sorted(map(str, existing)):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_ENTITY,
            "ids must list every section of the report exactly once",
        )
    # (report_id, position) is unique: park rows on negative positions first.
    for i, sid in enumerate(ids, start=1):
        existing[sid].position = -i
    session.flush()
    for i, sid in enumerate(ids, start=1):
        existing[sid].position = i
    audit.record(
        session, action=AuditAction.update, user_id=user.id,
        entity_type="report", entity_id=report.id,
        detail={"sections_reordered": True}, request=request,
    )
    session.commit()
    session.refresh(report)
    return to_out(session, report, user)


# --- Vulnerabilities inside a report ----------------------------------------

def create_vuln(
    session: Session, report_id: uuid.UUID, body: VulnCreate, user: User, request: Request
) -> Vulnerability:
    report = _locked_draft(session, report_id, user)
    data = body.model_dump(exclude={"operator_ids", "viewer_ids"})
    if data.get("created_at") is None:
        data.pop("created_at", None)  # the database default: now
    vuln = Vulnerability(
        status=VulnStatus.draft, report_id=report.id, created_by=user.id, **data
    )
    vuln.operators = _resolve_operators(session, body.operator_ids)
    vuln.viewers = access.resolve_users(session, body.viewer_ids, "viewer")
    session.add(vuln)
    session.flush()
    audit.record(
        session, action=AuditAction.create, user_id=user.id,
        entity_type="vulnerability", entity_id=vuln.id,
        detail={"report_id": str(report.id)}, request=request,
    )
    session.commit()
    session.refresh(vuln)
    return vuln


# Only a vuln not yet sent can join a report: it is then sent with the report.
LINKABLE_STATUSES = (VulnStatus.draft, VulnStatus.ready)


def link_vulns(
    session: Session, report_id: uuid.UUID, ids: list[uuid.UUID], user: User, request: Request
) -> ReportOut:
    """Bring standalone vulns into a draft report. A `ready` one stays ready (the report is sent
    when all its vulns are); from now on it is edited under the report's lock and sent with it.
    Its internal ID stays."""
    report = _locked_draft(session, report_id, user)
    vulns = []
    for vid in dict.fromkeys(ids):
        vuln = session.scalar(select(Vulnerability).where(Vulnerability.id == vid).with_for_update())
        if vuln is None or vuln.deleted_at is not None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "Vulnerability not found")
        access.require_write_vuln(session, user, vuln)
        if vuln.report_id is not None:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"{vuln.identifier or vuln.id} already belongs to a report",
            )
        if vuln.status not in LINKABLE_STATUSES:
            raise HTTPException(
                status.HTTP_409_CONFLICT,
                f"{vuln.identifier or vuln.id} was already sent (status: {vuln.status.value})",
            )
        vulns.append(vuln)
    for vuln in vulns:
        was = vuln.status
        vuln.report_id = report.id
        vuln.version += 1
        audit.record(
            session, action=AuditAction.update, user_id=user.id,
            entity_type="vulnerability", entity_id=vuln.id,
            detail={"linked_to_report": str(report.id), "from": was.value}, request=request,
        )
        notifications.vuln_joined_report(session, vuln)
    audit.record(
        session, action=AuditAction.update, user_id=user.id,
        entity_type="report", entity_id=report.id,
        detail={"vulns_linked": [str(v.id) for v in vulns]}, request=request,
    )
    session.commit()
    session.refresh(report)
    return to_out(session, report, user)


def unlink_vuln(
    session: Session, report_id: uuid.UUID, vuln_id: uuid.UUID, user: User, request: Request
) -> ReportOut:
    """Take a vuln out of a draft report: it becomes standalone again, in its status. A ready one
    is numbered now, as a standalone ready vuln always is (inside the report it would have been
    numbered on send)."""
    report = _locked_draft(session, report_id, user)
    vuln = session.scalar(select(Vulnerability).where(Vulnerability.id == vuln_id).with_for_update())
    if vuln is None or vuln.deleted_at is not None or vuln.report_id != report.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Vulnerability not found in this report")
    # Out of the report, the vuln keeps only its own access. Someone who reaches it only
    # through the report would lose it, so they may not take it out.
    if not (access.writes_all(user) or access._involved(user, vuln)):
        raise HTTPException(status.HTTP_403_FORBIDDEN, access.FORBIDDEN)
    vuln.report_id = None
    if vuln.status == VulnStatus.ready and not vuln.internal_id:
        from app.services.vulnerability import _next_vuln_internal_id
        vuln.internal_id = _next_vuln_internal_id(session)
    vuln.version += 1
    audit.record(
        session, action=AuditAction.update, user_id=user.id,
        entity_type="vulnerability", entity_id=vuln.id,
        detail={"unlinked_from_report": str(report.id)}, request=request,
    )
    notifications.vuln_left_report(session, vuln, user)
    audit.record(
        session, action=AuditAction.update, user_id=user.id,
        entity_type="report", entity_id=report.id,
        detail={"vuln_unlinked": str(vuln.id)}, request=request,
    )
    session.commit()
    session.refresh(report)
    return to_out(session, report, user)
