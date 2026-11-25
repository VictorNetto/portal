"""In-app notifications: something a user has to do next (services/notifications.py).

A notice is a to-do; one row per recipient. The text is not stored: `kind` and `params`
(numbers, names, the statuses) are turned into a sentence by the frontend, in the reader's
language.
"""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base
from app.models.mixins import UUIDPK


class Notification(UUIDPK, Base):
    __tablename__ = "notifications"
    __table_args__ = (Index("ix_notifications_user_created", "user_id", "created_at"),)

    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )
    kind: Mapped[str] = mapped_column(Text, nullable=False)          # vuln.retest_requested, batch.review, ...
    entity_type: Mapped[str] = mapped_column(Text, nullable=False)   # vulnerability | report | batch
    entity_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False)
    params: Mapped[dict] = mapped_column(JSONB, nullable=False, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), nullable=False)
    read_at: Mapped[datetime | None] = mapped_column(nullable=True)
    # The action it asked for was taken (by anyone): it is done, and no longer counted.
    resolved_at: Mapped[datetime | None] = mapped_column(nullable=True)
