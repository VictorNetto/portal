"""The Blue Team's endpoints (D17). The only routes a Blue Team account can reach."""

import uuid
from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from fastapi.responses import Response, StreamingResponse
from sqlalchemy.orm import Session

from app import audit
from app.db import get_session
from app.deps import get_blue_team_user
from app.models.enums import AuditAction, VulnStatus
from app.models.user import User
from app.schemas.blue_team import (
    BlueTeamAccept,
    BlueTeamAcceptResult,
    BlueTeamAttachment,
    BlueTeamGroup,
    BlueTeamRiskAccept,
    BlueTeamRv,
    BlueTeamTransition,
    BlueTeamVuln,
    BlueTeamVulnItem,
)
from app.services import blue_team as svc
from app.services import rv_import
from app.storage import get_storage

router = APIRouter(prefix="/blue-team", tags=["blue_team"])


@router.get("/vulnerabilities", response_model=list[BlueTeamVulnItem])
def list_vulns(
    _: User = Depends(get_blue_team_user),
    session: Session = Depends(get_session),
) -> list:
    return svc.list_vulns(session)


@router.get("/vulnerabilities/{vuln_id}", response_model=BlueTeamVuln)
def get_vuln(
    vuln_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_blue_team_user),
    session: Session = Depends(get_session),
):
    vuln = svc.get_vuln(session, vuln_id)
    audit.record(
        session, action=AuditAction.read, user_id=user.id,
        entity_type="vulnerability", entity_id=vuln.id, request=request,
    )
    session.commit()
    return vuln


@router.post("/vulnerabilities/{vuln_id}/accept", response_model=BlueTeamVuln)
def accept(
    vuln_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_blue_team_user),
    session: Session = Depends(get_session),
):
    return svc.accept(session, vuln_id, user, request)


@router.post("/vulnerabilities/{vuln_id}/risk-accept", response_model=BlueTeamVuln)
def accept_risk(
    vuln_id: uuid.UUID,
    body: BlueTeamRiskAccept,
    request: Request,
    user: User = Depends(get_blue_team_user),
    session: Session = Depends(get_session),
):
    return svc.accept_risk(session, vuln_id, body.reason, user, request)


@router.post("/vulnerabilities/{vuln_id}/risk-undo", response_model=BlueTeamVuln)
def undo_risk(
    vuln_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_blue_team_user),
    session: Session = Depends(get_session),
):
    return svc.undo_risk(session, vuln_id, user, request)


@router.post("/vulnerabilities/{vuln_id}/rv", response_model=BlueTeamVuln)
def set_rv(
    vuln_id: uuid.UUID,
    body: BlueTeamRv,
    request: Request,
    user: User = Depends(get_blue_team_user),
    session: Session = Depends(get_session),
):
    return svc.set_rv(session, vuln_id, body.rv_id, user, request)


@router.post("/vulnerabilities/{vuln_id}/transition", response_model=BlueTeamVuln)
def transition(
    vuln_id: uuid.UUID,
    body: BlueTeamTransition,
    request: Request,
    user: User = Depends(get_blue_team_user),
    session: Session = Depends(get_session),
):
    return svc.transition(session, vuln_id, VulnStatus(body.to), user, request)


# --- Lotes (RV groups): accepted together, exported together ------------------------------

_MIME = {"csv": "text/csv; charset=utf-8",
         "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}


@router.post("/rv-groups", response_model=BlueTeamAcceptResult, status_code=201)
def accept_many(
    body: BlueTeamAccept,
    request: Request,
    user: User = Depends(get_blue_team_user),
    session: Session = Depends(get_session),
):
    return svc.accept_many(session, body.vuln_ids, user, request)


@router.get("/rv-groups", response_model=list[BlueTeamGroup])
def list_groups(
    _: User = Depends(get_blue_team_user),
    session: Session = Depends(get_session),
) -> list:
    return svc.list_groups(session)


@router.get("/rv-groups/{group_id}/export")
def export_group(
    group_id: uuid.UUID,
    request: Request,
    format: Literal["csv", "xlsx"] = Query(default="xlsx"),
    user: User = Depends(get_blue_team_user),
    session: Session = Depends(get_session),
):
    data, filename = svc.export_group(session, group_id, format, user, request)
    return Response(data, media_type=_MIME[format], headers={
        "Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}",
        "Cache-Control": "no-store",
    })


@router.post("/rv-groups/{group_id}/import")
def import_group(
    group_id: uuid.UUID,
    request: Request,
    file: UploadFile = File(...),
    user: User = Depends(get_blue_team_user),
    session: Session = Depends(get_session),
) -> dict:
    """The RV tool's file for this lote: records the RV ID of each vuln it names (D17)."""
    data = file.file.read(rv_import.MAX_BYTES + 1)
    return rv_import.import_group(session, group_id, file.filename or "", data, user, request)


@router.delete("/rv-groups/{group_id}", status_code=204)
def cancel_group(
    group_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_blue_team_user),
    session: Session = Depends(get_session),
) -> None:
    svc.cancel_group(session, group_id, user, request)


@router.delete("/rv-groups/{group_id}/vulnerabilities/{vuln_id}", response_model=BlueTeamVuln)
def remove_from_group(
    group_id: uuid.UUID,
    vuln_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_blue_team_user),
    session: Session = Depends(get_session),
):
    return svc.remove_from_group(session, group_id, vuln_id, user, request)


@router.get("/vulnerabilities/{vuln_id}/attachments", response_model=list[BlueTeamAttachment])
def list_attachments(
    vuln_id: uuid.UUID,
    _: User = Depends(get_blue_team_user),
    session: Session = Depends(get_session),
) -> list:
    return svc.attachments(session, vuln_id)


@router.get("/attachments/{attachment_id}/content")
def attachment_content(
    attachment_id: uuid.UUID,
    request: Request,
    user: User = Depends(get_blue_team_user),
    session: Session = Depends(get_session),
):
    att = svc.attachment(session, attachment_id)
    audit.record(
        session, action=AuditAction.read, user_id=user.id,
        entity_type="attachment", entity_id=att.id,
        detail={"filename": att.original_filename}, request=request,
    )
    session.commit()
    # Same headers as the red team's download (routers/attachments.py).
    disposition = "inline" if att.is_image else "attachment"
    headers = {
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, max-age=0, must-revalidate",
        "Content-Length": str(att.size_bytes),
        "Content-Disposition": f"{disposition}; filename*=UTF-8''{quote(att.original_filename)}",
    }
    return StreamingResponse(get_storage().open(att.s3_key), media_type=att.mime_type, headers=headers)
