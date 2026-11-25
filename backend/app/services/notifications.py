"""In-app notifications: who hears about which status change.

Called by the services that change a status, inside their transaction, so a notification exists
exactly when the change does. The person who acted is never told about their own action.

The red team hears about its records: the vuln's creator, operators and viewers (*Compartilhado
com*), and, for a vuln inside a report, the report's too. The defense team (every active defense
account) hears about what reaches it or concerns its decisions. Imports (vulns:import) notify
nobody: they bring history, not news.

| kind                       | when                                   | red team | defense |
|----------------------------|----------------------------------------|----------|---------|
| vuln.sent                  | a standalone vuln is sent              | yes      | as defense.new_vulns |
| vuln.accepted              | the defense team accepted it           | yes      |         |
| vuln.rvs_recorded          | sent -> fixing (RVS ID recorded)        | yes      |         |
| vuln.risk_accepted         | sent -> risk_accepted                  | yes      |         |
| vuln.risk_undone           | risk_accepted -> sent                  | yes      |         |
| vuln.retest_requested      | fixing -> retesting                    | yes      |         |
| vuln.fixed_without_retest  | fixing -> fixed (defense, no retest)   | yes      |         |
| vuln.retest_passed         | retesting -> fixed                     | yes      | yes     |
| vuln.retest_failed         | retesting -> fixing                    | yes      | yes     |
| vuln.corrected             | admin correction (D6)                  | yes      | if still sent or later |
| report.sent                | a report was delivered                 | yes      | as defense.new_vulns |
| report.send_failed         | its delivery failed                    | yes      |         |
| report.completed           | its last open vuln was closed          | yes      |         |
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.enums import UserRole, VulnStatus
from app.models.notification import Notification
from app.models.report import Report
from app.models.user import ApiKey, User
from app.models.vulnerability import Vulnerability

_NOT_RED_TEAM = (UserRole.defense, UserRole.dashboard)
_CLOSED = (VulnStatus.fixed, VulnStatus.risk_accepted)
# Sent or later: what the defense team sees.
_DEFENSE_SEES = (VulnStatus.sent, VulnStatus.fixing, VulnStatus.retesting, VulnStatus.fixed,
                 VulnStatus.risk_accepted)

_TRANSITION_KIND = {
    ("ready", "sent"): "vuln.sent",
    ("sent", "fixing"): "vuln.rvs_recorded",
    ("sent", "risk_accepted"): "vuln.risk_accepted",
    ("risk_accepted", "sent"): "vuln.risk_undone",
    ("fixing", "retesting"): "vuln.retest_requested",
    ("fixing", "fixed"): "vuln.fixed_without_retest",
    ("retesting", "fixed"): "vuln.retest_passed",
    ("retesting", "fixing"): "vuln.retest_failed",
}
_DEFENSE_HEARS = {"vuln.retest_passed", "vuln.retest_failed"}


def _actor_id(actor) -> object:
    return actor.id if isinstance(actor, User) else None


def _actor_name(actor) -> str | None:
    if isinstance(actor, User):
        return actor.shown_name
    if isinstance(actor, ApiKey):
        return f"api:{actor.key_prefix}"
    return None


def _red_team_of(session: Session, rec: Vulnerability | Report) -> set[User]:
    people = {*rec.operators, *rec.viewers}
    creator = session.get(User, rec.created_by)
    if creator:
        people.add(creator)
    return people


def _vuln_people(session: Session, vuln: Vulnerability) -> set[User]:
    people = _red_team_of(session, vuln)
    if vuln.report_id:  # a report's vulnerabilities follow the report's access
        report = session.get(Report, vuln.report_id)
        if report:
            people |= _red_team_of(session, report)
    return {u for u in people if u.role not in _NOT_RED_TEAM}


def _defense_team(session: Session) -> set[User]:
    return set(session.scalars(select(User).where(User.role == UserRole.defense, User.is_active.is_(True))))


def _notify(session: Session, users, kind: str, entity_type: str, entity_id, params: dict, actor) -> None:
    skip = _actor_id(actor)
    for u in {u for u in users if u.is_active and u.id != skip}:
        session.add(Notification(user_id=u.id, kind=kind, entity_type=entity_type,
                                 entity_id=entity_id, params=params))


def _vuln_params(vuln: Vulnerability, actor, **extra) -> dict:
    return {"internal_id": vuln.internal_id, "identifier": vuln.identifier, "actor": _actor_name(actor),
            **{k: v for k, v in extra.items() if v is not None}}


def _defense_params(vuln: Vulnerability, **extra) -> dict:
    """What the defense team is told: no red team names (it never sees operators)."""
    return {"internal_id": vuln.internal_id, "identifier": vuln.identifier, **extra}


def vuln_changed(session: Session, vuln: Vulnerability, frm: str, to: str, actor, **extra) -> None:
    """A lifecycle step (see the table above); anything not in it notifies nobody."""
    kind = _TRANSITION_KIND.get((frm, to))
    if kind is None:
        return
    _notify(session, _vuln_people(session, vuln), kind, "vulnerability", vuln.id,
            _vuln_params(vuln, actor, **extra), actor)
    if kind == "vuln.sent" and not vuln.report_id:
        _notify(session, _defense_team(session), "defense.new_vulns", "vulnerability", vuln.id,
                _defense_params(vuln, count=1), actor)
    if kind in _DEFENSE_HEARS:
        _notify(session, _defense_team(session), kind, "vulnerability", vuln.id, _defense_params(vuln), actor)
    if to in (s.value for s in _CLOSED):
        _report_completed(session, vuln, actor)


def vuln_accepted(session: Session, vuln: Vulnerability, actor) -> None:
    _notify(session, _vuln_people(session, vuln), "vuln.accepted", "vulnerability", vuln.id,
            _vuln_params(vuln, actor), actor)


def vuln_corrected(session: Session, vuln: Vulnerability, frm: str, to: str, reason: str, actor) -> None:
    params = {"from": frm, "to": to, "reason": reason}
    _notify(session, _vuln_people(session, vuln), "vuln.corrected", "vulnerability", vuln.id,
            _vuln_params(vuln, actor, **params), actor)
    if VulnStatus(to) in _DEFENSE_SEES:
        _notify(session, _defense_team(session), "vuln.corrected", "vulnerability", vuln.id,
                _defense_params(vuln, **params), actor)


def _report_params(report: Report, actor, **extra) -> dict:
    return {"internal_id": report.internal_id, "name": report.name, "actor": _actor_name(actor), **extra}


def report_sent(session: Session, report: Report, vulns: list[Vulnerability], actor) -> None:
    people = {u for u in _red_team_of(session, report) if u.role not in _NOT_RED_TEAM}
    _notify(session, people, "report.sent", "report", report.id,
            _report_params(report, actor, count=len(vulns)), actor)
    if vulns:
        _notify(session, _defense_team(session), "defense.new_vulns", "report", report.id,
                {"count": len(vulns)}, actor)


def report_send_failed(session: Session, report: Report, error: str, actor) -> None:
    people = {u for u in _red_team_of(session, report) if u.role not in _NOT_RED_TEAM}
    _notify(session, people, "report.send_failed", "report", report.id,
            _report_params(report, actor, error=error[:200]), actor)


def _report_completed(session: Session, vuln: Vulnerability, actor) -> None:
    """The vuln just closed: if it was its report's last open one, the report is completed."""
    if not vuln.report_id:
        return
    report = session.get(Report, vuln.report_id)
    if report is None or report.deleted_at is not None:
        return
    session.flush()
    open_left = session.scalar(
        select(Vulnerability.id).where(
            Vulnerability.report_id == report.id, Vulnerability.deleted_at.is_(None),
            Vulnerability.status.not_in(_CLOSED),
        ).limit(1)
    )
    if open_left is None:
        people = {u for u in _red_team_of(session, report) if u.role not in _NOT_RED_TEAM}
        _notify(session, people, "report.completed", "report", report.id,
                _report_params(report, None), None)
