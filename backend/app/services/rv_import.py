"""The RV import (D17): the file the RV tool sends back for a lote, read with the import columns
the admin set (Integração Blue Team), records the RV ID of each vuln it names.

Each row's key is compared with what the export wrote in its key column for the lote's vulns
(case and spaces ignored). A row whose vuln is waiting and whose RV ID is new records it, and the
vuln moves to Em correção, exactly as when the RV ID is typed in. Every other row is reported and
left alone, with the reason; the rows that apply are applied together, in one transaction.
"""

import csv
import io
import uuid
import zipfile
from datetime import date, datetime

from fastapi import HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app import audit
from app.models.enums import AuditAction, VulnStatus
from app.models.user import User
from app.models.vulnerability import Vulnerability
from app.services import blue_team, bt_layout
from app.services import vulnerability as vuln_svc

MAX_BYTES = 5 * 1024 * 1024          # the uploaded file
MAX_UNZIPPED = 50 * 1024 * 1024      # an .xlsx is a zip: what it may expand to
MAX_ROWS = 5000
MAX_RV = 200                          # as when an RV ID is typed in

# What happened to each row.
APPLIED = "applied"            # the RV ID was recorded
NO_RV = "no_rv"                # the RV ID cell is blank: the vuln keeps waiting
NO_KEY = "no_key"              # an RV ID but no key
UNKNOWN = "unknown"            # the key is not a vuln of this lote
AMBIGUOUS = "ambiguous"        # the key matches several vulns of this lote
SAME_RV = "same_rv"            # already recorded (an earlier import, or no RV ID for a vuln that has one)
OTHER_RV = "other_rv"          # the vuln already has another RV ID
NOT_WAITING = "not_waiting"    # the vuln left the wait some other way (accepted without a fix…)
KEY_REPEATED = "key_repeated"  # the same vuln twice in the file with different RV IDs
RV_REPEATED = "rv_repeated"    # the same RV ID for different vulns in the file
RV_TAKEN = "rv_taken"          # the RV ID belongs to another vulnerability of the portal
RV_TOO_LONG = "rv_too_long"


def _norm(value: str) -> str:
    return " ".join(value.split()).casefold()


def _cell(value) -> str:
    """A cell as text: whole numbers without ".0", dates as the day, no formula guard."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if isinstance(value, datetime | date):
        value = value.isoformat()
    text = " ".join(str(value).split())
    # The export prefixes "'" to text a spreadsheet would run as a formula (render._csv_cell).
    if len(text) > 1 and text[0] == "'" and text[1] in "=+-@":
        text = text[1:]
    return text


def _bad_file() -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The file is not a readable .xlsx or .csv")


def _read_xlsx(data: bytes) -> list[list[str]]:
    from openpyxl import load_workbook  # parses XML through defusedxml

    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            if sum(i.file_size for i in z.infolist()) > MAX_UNZIPPED:
                raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "The file is too large once opened")
        wb = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except HTTPException:
        raise
    except Exception:  # noqa: BLE001 - any broken workbook is the same answer
        raise _bad_file() from None
    rows: list[list[str]] = []
    try:
        for row in wb.worksheets[0].iter_rows(values_only=True):
            rows.append([_cell(v) for v in row])
            if len(rows) > MAX_ROWS + 1:
                break
    finally:
        wb.close()
    return rows


def _read_csv(data: bytes) -> list[list[str]]:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise _bad_file()
    first = text.split("\n", 1)[0]
    delimiter = max(";,\t", key=first.count) if any(d in first for d in ";,\t") else ","
    rows = []
    for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter):
        rows.append([_cell(v) for v in row])
        if len(rows) > MAX_ROWS + 1:
            break
    return rows


def read_table(filename: str, data: bytes) -> list[list[str]]:
    """The file's rows as text, the header first. An .xlsx is told by its content, not its name."""
    if not data:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The file is empty")
    if len(data) > MAX_BYTES:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "The file exceeds the 5 MB limit")
    rows = _read_xlsx(data) if data[:2] == b"PK" else _read_csv(data)
    if len(rows) > MAX_ROWS + 1:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"The file has more than {MAX_ROWS} rows")
    return rows


def _columns(layout: dict, header: list[str]) -> tuple[int, int]:
    """Where the import's key and RV columns are in the file, found by their headers."""
    at = {}
    for i, h in enumerate(header):
        if h:
            at.setdefault(_norm(h), []).append(i)
    found = []
    for field in ("key", "rv_id"):
        name = next(c["header"] for c in layout["import"] if c["field"] == field)
        where = at.get(_norm(name), [])
        if not where:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"The file has no '{name}' column")
        if len(where) > 1:
            raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, f"The file has more than one '{name}' column")
        found.append(where[0])
    return found[0], found[1]


def import_group(session: Session, group_id: uuid.UUID, filename: str, data: bytes, user: User,
                 request: Request) -> dict:
    layout = bt_layout.required(session)
    group, _members = blue_team.get_group(session, group_id, for_update=True)
    table = read_table(filename, data)
    if not table or not any(table[0]):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The file has no header row")
    key_at, rv_at = _columns(layout, table[0])

    # Every vuln that is or was in this lote (one with an RV ID keeps the link): an import done
    # twice, or after an RV ID was typed in, finds them and says so instead of "unknown".
    vulns = list(session.scalars(
        select(Vulnerability).where(Vulnerability.rv_group_id == group.id, Vulnerability.deleted_at.is_(None))
        .order_by(Vulnerability.internal_id).with_for_update()))
    by_key: dict[str, list[Vulnerability]] = {}
    for v in vulns:
        by_key.setdefault(bt_layout.key_value(layout, group, v), []).append(v)

    rows: list[dict] = []
    for n, line in enumerate(table[1:], start=2):
        key = line[key_at] if key_at < len(line) else ""
        rv = line[rv_at] if rv_at < len(line) else ""
        if not key and not rv:
            continue   # a blank row
        rows.append({"row": n, "key": key, "rv_id": rv, "vuln": None, "outcome": None})
    if not rows:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "The file has no rows")

    # Match each row with its vuln, and what it would do.
    for r in rows:
        if not r["key"]:
            r["outcome"] = NO_KEY
            continue
        found = by_key.get(_norm(r["key"]), [])
        if not found:
            r["outcome"] = UNKNOWN
            continue
        if len(found) > 1:
            r["outcome"] = AMBIGUOUS
            continue
        v = r["vuln"] = found[0]
        waiting = v.status == VulnStatus.sent and v.accepted_at is not None and not v.rv_id
        if not r["rv_id"]:
            r["outcome"] = NO_RV if waiting else SAME_RV if v.rv_id else NOT_WAITING
        elif len(r["rv_id"]) > MAX_RV:
            r["outcome"] = RV_TOO_LONG
        elif v.rv_id:
            r["outcome"] = SAME_RV if _norm(v.rv_id) == _norm(r["rv_id"]) else OTHER_RV
        elif not waiting:
            r["outcome"] = NOT_WAITING

    # Within the file: a vuln given two RV IDs, or one RV ID given to two vulns, is left out.
    pending = [r for r in rows if r["outcome"] is None]
    rvs_of: dict[uuid.UUID, set[str]] = {}
    vulns_of: dict[str, set[uuid.UUID]] = {}
    for r in pending:
        rvs_of.setdefault(r["vuln"].id, set()).add(_norm(r["rv_id"]))
        vulns_of.setdefault(_norm(r["rv_id"]), set()).add(r["vuln"].id)
    done: set[uuid.UUID] = set()
    for r in pending:
        v, rv = r["vuln"], _norm(r["rv_id"])
        if len(rvs_of[v.id]) > 1:
            r["outcome"] = KEY_REPEATED
        elif len(vulns_of[rv]) > 1:
            r["outcome"] = RV_REPEATED
        elif v.id in done:   # the same row twice: once is enough
            r["outcome"] = SAME_RV
        elif session.scalar(select(Vulnerability.id).where(
                func.lower(func.btrim(Vulnerability.rv_id)) == r["rv_id"].lower(),
                Vulnerability.deleted_at.is_(None))):
            r["outcome"] = RV_TAKEN
        else:
            vuln_svc.record_rv(session, v, r["rv_id"], user, request)
            r["outcome"] = APPLIED
            done.add(v.id)

    counts: dict[str, int] = {}
    for r in rows:
        counts[r["outcome"]] = counts.get(r["outcome"], 0) + 1
    audit.record(
        session, action=AuditAction.update, user_id=user.id, entity_type="rv_group", entity_id=group.id,
        detail={"lote": group.number, "rv_import": filename[:200], "rows": len(rows), **counts},
        request=request,
    )
    try:
        session.commit()
    except IntegrityError:   # an RV ID recorded elsewhere at the same moment: nothing was applied
        session.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT,
                            "An RV ID of the file was just recorded on another vulnerability; nothing was "
                            "imported. Try again.") from None
    waiting = session.scalar(select(func.count()).select_from(Vulnerability).where(*blue_team._waiting(group.id)))
    return {
        "applied": len(done),
        "waiting": waiting,
        "rows": [{"row": r["row"], "key": r["key"], "rv_id": r["rv_id"], "outcome": r["outcome"],
                  "internal_id": r["vuln"].internal_id if r["vuln"] else None,
                  "identifier": r["vuln"].identifier if r["vuln"] else None} for r in rows],
    }
