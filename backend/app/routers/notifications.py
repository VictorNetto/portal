"""The signed-in user's notifications (services/notifications.py decides who gets what).

Every role has them, the defense team included, so the gate is get_any_user. The UI polls
`/notifications/unread-count` and opens the list on demand.
"""

import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.db import get_session
from app.deps import get_any_user
from app.models.notification import Notification
from app.models.user import User

router = APIRouter(prefix="/notifications", tags=["notifications"])

KEEP_READ = timedelta(days=90)  # read notifications older than this are dropped


class NotificationOut(BaseModel):
    id: uuid.UUID
    kind: str
    entity_type: str
    entity_id: uuid.UUID
    params: dict
    created_at: datetime
    read_at: datetime | None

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
        Notification.user_id == user.id, Notification.read_at.is_(None))) or 0


@router.get("", response_model=NotificationList)
def list_notifications(
    limit: int = Query(default=30, ge=1, le=100),
    user: User = Depends(get_any_user),
    session: Session = Depends(get_session),
):
    now = datetime.now(UTC).replace(tzinfo=None)
    session.execute(delete(Notification).where(
        Notification.user_id == user.id, Notification.read_at < now - KEEP_READ))
    session.commit()
    items = session.scalars(
        select(Notification).where(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc(), Notification.id).limit(limit))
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
