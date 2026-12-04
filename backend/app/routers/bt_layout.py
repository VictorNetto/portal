"""Integração Blue Team (admins): the columns of the lote export and of the RV import (D17)."""

from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.db import get_session
from app.deps import require_roles
from app.models.enums import UserRole
from app.models.user import User
from app.services import bt_layout as svc

router = APIRouter(prefix="/blue-team-layout", tags=["blue_team_layout"])
_admin = require_roles(UserRole.admin)
_MIME = {"csv": "text/csv; charset=utf-8",
         "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


class Column(BaseModel):
    header: str = Field(max_length=500)
    field: str = Field(max_length=50)
    value: str | None = Field(default=None, max_length=1000)   # the text of a "fixed" column
    key: bool | None = None                                     # the export's key column
    # Options of some export data (bt_layout.OPTIONS, LIMITED).
    sep: str | None = Field(default=None, max_length=20)
    date: str | None = Field(default=None, max_length=20)
    labels: str | None = Field(default=None, max_length=20)
    decimal: str | None = Field(default=None, max_length=20)
    limit: int | None = None


class Layout(BaseModel):
    export: list[Column] = Field(max_length=200)
    import_: list[Column] = Field(alias="import", max_length=200)

    model_config = {"populate_by_name": True}

    def plain(self) -> dict:
        return {"export": [c.model_dump(exclude_none=True) for c in self.export],
                "import": [c.model_dump(exclude_none=True) for c in self.import_]}


def _out(session: Session, layout: dict, row) -> dict:
    who = session.get(User, row.updated_by) if row and row.updated_by else None
    return {
        "layout": layout,   # None until an admin saves one: there is no default
        "export_fields": list(svc.EXPORT_FIELDS), "import_fields": list(svc.IMPORT_FIELDS),
        "key_fields": list(svc.KEY_FIELDS),
        "options": {f: {o: list(c) for o, c in opts.items()} for f, opts in svc.OPTIONS.items()},
        "limited": list(svc.LIMITED),
        "version": row.version if row else 0,
        "updated_at": row.updated_at if row else None,
        "updated_by": who.shown_name if who else None,
    }


@router.get("")
def read(_: User = Depends(_admin), session: Session = Depends(get_session)) -> dict:
    layout, row = svc.get(session)
    return _out(session, layout, row)


@router.put("")
def save(body: Layout, request: Request, user: User = Depends(_admin),
         session: Session = Depends(get_session)) -> dict:
    layout, row = svc.save(session, body.plain(), user, request)
    return _out(session, layout, row)


@router.post("/preview")
def preview(body: Layout, _: User = Depends(_admin)) -> dict:
    """The export's header and five sample rows, as the file would have them (nothing saved)."""
    layout = svc.validate(body.plain())
    group, vulns = svc.sample()
    headers, rows = svc.table(layout, group, vulns)
    return {"headers": headers, "rows": [["" if c is None else c for c in row] for row in rows]}


@router.post("/sample")
def sample(body: Layout, format: Literal["csv", "xlsx"] = Query(default="xlsx"),
           _: User = Depends(_admin)) -> Response:
    """A sample export file with the layout being edited, to try in the RV tool."""
    layout = svc.validate(body.plain())
    group, vulns = svc.sample()
    data = svc.file(layout, group, vulns, format)
    return Response(data, media_type=_MIME[format], headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(f'exemplo-lote.{format}')}",
        "Cache-Control": "no-store",
    })
