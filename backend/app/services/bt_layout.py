"""The Blue Team integration layout (D17): the columns of the lote export file and of the file
that comes back with the RV IDs. An admin sets both in the UI (Integração Blue Team).

Export: an ordered list of columns, each a header (free text, what the RV tool expects) and the
data that fills it, picked from a fixed catalog, so nothing the Blue Team must not see (internal
notes, operators) can be put in a file.

One export column is the **key** (`key: true`): the value that identifies each vuln in the file
(its internal ID by default). The returned file must bring that same value back.

Some export data have options: the list separator, the date format, how severity is written,
the CVSS decimal mark, a length limit for long texts, and the text of a fixed column.

Import: the columns of the returned file, in order (A, B, C…), each a header and what it holds:
the key (`key`, compared with the export's key column to find the vuln), the RV ID (`rv_id`) or
nothing the portal reads (`ignore`). Exactly one key and one RV column, always.

There is no default: until an admin saves a layout, lotes can't be exported.
"""

import uuid
from datetime import datetime
from decimal import Decimal
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from fastapi import HTTPException, Request, status
from sqlalchemy.orm import Session

from app import audit, render
from app.config import settings
from app.models.app_setting import AppSetting
from app.models.enums import AuditAction
from app.models.user import User

KEY = "blue_team_layout"

# Export data: key -> what fills the column. "fixed" takes the column's own `value`.
EXPORT_FIELDS = (
    "lote", "uuid", "internal_id", "identifier", "cvss", "severity", "cvss_vector", "cwe", "targets",
    "report", "report_number", "report_name", "sent_at", "accepted_at", "description",
    "mitigation", "references", "fixed",
)
# The export columns that may be the key: values that tell one vuln from another.
KEY_FIELDS = ("uuid", "internal_id", "identifier")
# Import data: what a column of the returned file holds.
IMPORT_FIELDS = ("key", "rv_id", "ignore")

MAX_COLUMNS = 40
MAX_HEADER = 100
MAX_FIXED = 200
MAX_LIMIT = 32000   # a text cell's length limit (Excel holds 32 767 characters)

# The options of each export data: option -> its choices, the first being the default.
_SEP = {"sep": ("newline", "semicolon", "comma")}
OPTIONS = {
    "targets": _SEP,
    "references": _SEP,
    "sent_at": {"date": ("datetime", "date", "iso")},
    "accepted_at": {"date": ("datetime", "date", "iso")},
    "severity": {"labels": ("name", "number")},
    "cvss": {"decimal": ("point", "comma")},
}
# The data that may be cut to a length (`limit`, characters; none = the whole text).
LIMITED = ("identifier", "description", "mitigation")
_JOIN = {"newline": "\n", "semicolon": "; ", "comma": ", "}
_DATE = {"datetime": "%d/%m/%Y %H:%M", "date": "%d/%m/%Y"}
_SEVERITY_NUMBER = {"Crítica": 4, "Alta": 3, "Média": 2, "Baixa": 1, "Nenhuma": 0}


class NotConfigured(HTTPException):
    def __init__(self):
        super().__init__(status.HTTP_409_CONFLICT,
                         "The Blue Team integration is not configured yet: an admin must set the "
                         "export columns (Administração › Integração Blue Team)")


# --- reading and saving ------------------------------------------------------------------

def _norm(header: str) -> str:
    return " ".join(header.split()).casefold()


def validate(layout: dict) -> dict:
    """A clean copy of `layout`, or 422 naming every problem."""
    problems: list[str] = []
    out: dict = {"export": [], "import": []}
    for part, fields in (("export", EXPORT_FIELDS), ("import", IMPORT_FIELDS)):
        cols = layout.get(part) or []
        if not cols:
            problems.append(f"{part}: at least one column")
        if len(cols) > MAX_COLUMNS:
            problems.append(f"{part}: at most {MAX_COLUMNS} columns")
        seen: set[str] = set()
        for i, col in enumerate(cols, start=1):
            header = " ".join(str(col.get("header") or "").split())
            field = col.get("field")
            if not header:
                problems.append(f"{part} column {i}: a header is required")
            elif len(header) > MAX_HEADER:
                problems.append(f"{part} column {i}: header longer than {MAX_HEADER} characters")
            elif _norm(header) in seen:
                problems.append(f"{part} column {i}: header '{header}' is repeated")
            seen.add(_norm(header))
            if field not in fields:
                problems.append(f"{part} column {i}: unknown data '{field}'")
            clean = {"header": header, "field": field}
            if part == "export" and col.get("key"):
                if field not in KEY_FIELDS:
                    problems.append(f"export column {i}: '{field}' cannot be the key")
                clean["key"] = True
            if part == "export" and field == "fixed":
                value = str(col.get("value") or "")
                if len(value) > MAX_FIXED:
                    problems.append(f"export column {i}: fixed text longer than {MAX_FIXED} characters")
                clean["value"] = value
            if part == "export":
                for opt, choices in OPTIONS.get(field, {}).items():
                    choice = col.get(opt) or choices[0]
                    if choice not in choices:
                        problems.append(f"export column {i}: unknown {opt} '{choice}'")
                    clean[opt] = choice
                if field in LIMITED and col.get("limit") is not None:
                    limit = col.get("limit")
                    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= MAX_LIMIT:
                        problems.append(f"export column {i}: the limit must be between 1 and {MAX_LIMIT}")
                    clean["limit"] = limit
            out[part].append(clean)
    keys = sum(1 for c in out["export"] if c.get("key"))
    if keys != 1:
        problems.append(f"export: exactly one column must be the key (found {keys})")
    for field in ("key", "rv_id"):
        n = sum(1 for c in out["import"] if c["field"] == field)
        if n != 1:
            problems.append(f"import: exactly one column must hold '{field}' (found {n})")
    if problems:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, "; ".join(problems))
    return out


def _upgrade(layout: dict) -> dict:
    """A layout saved by an earlier version: an "empty" column became a fixed text with no text,
    and, before the key existed, the internal ID column became the key."""
    export = [{"header": c["header"], "field": "fixed", "value": ""} if c.get("field") == "empty" else dict(c)
              for c in layout.get("export", [])]
    if any(c.get("key") for c in export):
        return {"export": export, "import": layout.get("import", [])}
    first = next((c for c in export if c["field"] == "internal_id"), None)
    if first is not None:
        first["key"] = True
    imp = [{**c, "field": "key"} if c["field"] == "internal_id" else c for c in layout.get("import", [])]
    return {"export": export, "import": imp}


def get(session: Session) -> tuple[dict | None, AppSetting | None]:
    """The saved layout, or None if no admin has set one."""
    row = session.get(AppSetting, KEY)
    return (_upgrade(row.value) if row else None), row


def required(session: Session) -> dict:
    """The saved layout, for an export: 409 while there is none."""
    layout, _row = get(session)
    if layout is None:
        raise NotConfigured()
    return layout


def key_value(layout: dict, group, vuln) -> str:
    """What the export wrote in its key column for this vuln: the returned file's key is
    compared with it (case and surrounding spaces ignored)."""
    col = next(c for c in layout["export"] if c.get("key"))
    return " ".join(str(_value(col, vuln, group) or "").split()).casefold()


def save(session: Session, layout: dict, user: User, request: Request) -> tuple[dict, AppSetting]:
    clean = validate(layout)
    row = session.get(AppSetting, KEY, with_for_update=True)
    if row is None:
        row = AppSetting(key=KEY, value=clean, version=1, updated_by=user.id)
        session.add(row)
    else:
        row.value, row.version, row.updated_by = clean, row.version + 1, user.id
        row.updated_at = datetime.utcnow()
    session.flush()
    audit.record(
        session, action=AuditAction.update, user_id=user.id, entity_type="setting",
        detail={"setting": KEY, "version": row.version,
                "export": [c["header"] for c in clean["export"]],
                "import": [c["header"] for c in clean["import"]]},
        request=request,
    )
    session.commit()
    session.refresh(row)
    return row.value, row


# --- rendering a lote ----------------------------------------------------------------------

_TZ = ZoneInfo(settings.portal_timezone)


def _local(d, fmt: str = "datetime") -> str:
    if not d:
        return ""
    if d.tzinfo is None:   # stored as UTC
        from datetime import UTC
        d = d.replace(tzinfo=UTC)
    d = d.astimezone(_TZ)
    return d.isoformat(timespec="seconds") if fmt == "iso" else d.strftime(_DATE[fmt])


def _cut(text: str, limit) -> str:
    """At most `limit` characters, ending in "…" when cut."""
    if not limit or len(text) <= limit:
        return text
    return text[: max(limit - 1, 0)].rstrip() + "…"


def _value(col: dict, v, group):
    value = _raw(col, v, group)
    if col["field"] in LIMITED and isinstance(value, str):
        return _cut(value, col.get("limit"))
    return value


def _raw(col: dict, v, group):
    f = col["field"]
    report = getattr(v, "report", None)
    shown = lambda key: render.shown(v, key)  # noqa: E731 - a section left out of the documents is empty
    if f == "lote":
        return group.number
    if f == "uuid":
        return str(v.id)
    if f == "cvss":
        if v.cvss_score is None:
            return None
        if col.get("decimal") == "comma":   # a text, as a pt-BR spreadsheet writes it
            return f"{float(v.cvss_score):.1f}".replace(".", ",")
        return float(v.cvss_score)
    if f == "severity":
        label = render.severity_label(v.cvss_score)
        return _SEVERITY_NUMBER.get(label, "") if col.get("labels") == "number" else label
    if f == "targets":
        return _JOIN[col.get("sep") or "newline"].join(render.vuln_targets(v))
    if f == "references":
        return _JOIN[col.get("sep") or "newline"].join(render.vuln_refs(v))
    if f == "report":
        return render.report_label(report) if report else ""
    if f == "report_number":
        return (report.internal_id or "") if report else ""
    if f == "report_name":
        return report.name if report else ""
    if f in ("sent_at", "accepted_at"):
        return _local(getattr(v, f), col.get("date") or "datetime")
    if f in ("description", "mitigation"):
        return (getattr(v, f) or "") if shown(f) else ""
    if f == "fixed":
        return col.get("value") or ""
    return getattr(v, f, None) or ""   # internal_id, identifier, cvss_vector, cwe


def table(layout: dict, group, vulns: list) -> tuple[list[str], list[list]]:
    cols = layout["export"]
    return [c["header"] for c in cols], [[_value(c, v, group) for c in cols] for v in vulns]


def file(layout: dict, group, vulns: list, fmt: str) -> bytes:
    headers, rows = table(layout, group, vulns)
    if fmt == "xlsx":
        return render.table_xlsx(f"Lote {group.number}", headers, rows)
    return render.table_csv(headers, rows)


# --- a sample, for the admin's preview ---------------------------------------------------------

_SAMPLES = [
    ("VULN-0042", "Injeção de SQL no login do Portal do Cliente", "9.8",
     "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H", "CWE-89", ["10.0.0.5", "portal.exemplo.com.br"], True,
     "O parâmetro `usuario` é concatenado na consulta SQL sem tratamento.", "Usar consultas parametrizadas."),
    ("VULN-0043", "Senha padrão no painel do roteador de borda", "8.1",
     "CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H", "CWE-1392", ["10.0.0.1"], True,
     "O painel aceita o usuário e a senha de fábrica.", "Trocar a senha e restringir o acesso ao painel."),
    ("VULN-0044", "Cabeçalhos de segurança ausentes na intranet", "5.3",
     "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:L/I:N/A:N", "CWE-693", ["intranet.exemplo.com.br"], False,
     "As respostas não trazem CSP nem HSTS.", "Configurar os cabeçalhos no proxy reverso."),
    ("VULN-0045", "Listagem de diretórios no servidor de arquivos", "4.3",
     "CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:L/I:N/A:N", "CWE-548", ["files.exemplo.com.br", "10.0.2.15"], True,
     "O servidor lista o conteúdo das pastas sem índice.", "Desativar a listagem de diretórios."),
    ("VULN-0046", "Versão do servidor exposta no banner", "2.6",
     "CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:L/I:N/A:N", "CWE-200", ["api.exemplo.com.br"], False,
     "O cabeçalho Server revela o produto e a versão.", "Ocultar a versão no cabeçalho."),
]


def sample() -> tuple[SimpleNamespace, list[SimpleNamespace]]:
    """Five made-up vulns of a made-up lote, for the preview and the sample file."""
    now = datetime.utcnow()
    report = SimpleNamespace(internal_id="OP-0012", name="Avaliação da Rede do Data Center")
    vulns = [SimpleNamespace(
        id=uuid.uuid5(uuid.NAMESPACE_URL, f"sample/{iid}"), internal_id=iid, identifier=ident, cvss_score=Decimal(score), cvss_vector=vector, cwe=cwe,
        targets=targets, references=["https://owasp.org/www-project-top-ten/"],
        report=report if in_report else None, sent_at=now, accepted_at=now, export_hidden=[],
        description=desc, mitigation=fix,
    ) for iid, ident, score, vector, cwe, targets, in_report, desc, fix in _SAMPLES]
    return SimpleNamespace(number=7), vulns
