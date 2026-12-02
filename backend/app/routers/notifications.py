"""The signed-in user's notifications: their to-dos (services/notifications.py decides who
gets what, and resolves them when the action is taken).

Every role has them, the Blue Team included, so the gate is get_any_user. The UI polls
`/notifications/unread-count` and opens the list on demand: pending to-dos first, then the
recently done ones.
"""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import and_, delete, exists, func, not_, or_, select, update
from sqlalchemy.orm import Session

from app import access
from app.db import get_session
from app.deps import get_any_user
from app.models.enums import UserRole
from app.models.notification import Notification
from app.models.report import Report
from app.models.user import User
from app.models.vulnerability import VulnBatch, Vulnerability
from app.services import blue_team as blue_team_svc

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _alive(user: User):
    """The record a notice is about still exists, isn't deleted and the reader may still open
    it: a notice must never lead to a page that says "not found"."""
    if user.role == UserRole.blue_team:  # the team's pages show released vulns; a report is a count
        vuln_ok = [*blue_team_svc._released()]
        report_ok = []
    else:
        vuln_ok = [c for c in [access.vuln_visible_clause(user)] if c is not None]
        report_ok = [c for c in [access.report_visible_clause(user)] if c is not None]
    vuln = exists().where(Vulnerability.id == Notification.entity_id, Vulnerability.deleted_at.is_(None), *vuln_ok)
    report = exists().where(Report.id == Notification.entity_id, Report.deleted_at.is_(None), *report_ok)
    batch = exists().where(VulnBatch.id == Notification.entity_id)
    return or_(and_(Notification.entity_type == "vulnerability", vuln),
               and_(Notification.entity_type == "report", report),
               and_(Notification.entity_type == "batch", batch),
               Notification.entity_type == "email")             # about no record: always there

KEEP_DONE = timedelta(days=30)  # done (resolved) to-dos older than this are dropped; pending ones stay


class NotificationOut(BaseModel):
    id: uuid.UUID
    kind: str
    entity_type: str
    entity_id: uuid.UUID
    params: dict
    created_at: datetime
    read_at: datetime | None
    resolved_at: datetime | None

    model_config = {"from_attributes": True}


class NotificationList(BaseModel):
    items: list[NotificationOut]
    unread: int


class UnreadCount(BaseModel):
    unread: int


class MarkRead(BaseModel):
    ids: list[uuid.UUID] = Field(default_factory=list, max_length=500)
    all: bool = False


def _unread(session: Session, user: User) -> int:
    return session.scalar(select(func.count()).where(
        Notification.user_id == user.id, Notification.read_at.is_(None),
        Notification.resolved_at.is_(None), _alive(user))) or 0


@router.get("", response_model=NotificationList)
def list_notifications(
    limit: int = Query(default=30, ge=1, le=100),
    user: User = Depends(get_any_user),
    session: Session = Depends(get_session),
):
    now = datetime.now(UTC).replace(tzinfo=None)
    session.execute(delete(Notification).where(
        Notification.user_id == user.id, or_(Notification.resolved_at < now - KEEP_DONE, not_(_alive(user)))))
    session.commit()
    items = session.scalars(
        select(Notification).where(Notification.user_id == user.id)
        .order_by(Notification.resolved_at.is_not(None), Notification.created_at.desc(), Notification.id)
        .limit(limit))
    return NotificationList(items=list(items), unread=_unread(session, user))


@router.get("/unread-count", response_model=UnreadCount)
def unread_count(user: User = Depends(get_any_user), session: Session = Depends(get_session)):
    return UnreadCount(unread=_unread(session, user))


@router.post("/read", response_model=UnreadCount)
def mark_read(body: MarkRead, user: User = Depends(get_any_user), session: Session = Depends(get_session)):
    """Mark some (`ids`) or all (`all: true`) of the user's notifications as read."""
    cond = [Notification.user_id == user.id, Notification.read_at.is_(None)]
    if not body.all:
        cond.append(Notification.id.in_(body.ids or [uuid.uuid4()]))
    session.execute(update(Notification).where(*cond).values(read_at=datetime.now(UTC).replace(tzinfo=None)))
    session.commit()
    return UnreadCount(unread=_unread(session, user))
