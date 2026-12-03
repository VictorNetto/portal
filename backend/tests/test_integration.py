"""Integration API (/v1): API keys with scopes (D13)."""

import httpx
import pytest
from conftest import (
    BASE_URL,
    fixing_vuln,
    new_report,
    new_vuln,
    png_bytes,
    report_vuln,
    saved_vuln,
    send_vuln,
    tag,
    upload,
)

ALL = ["vulns:read", "vulns:write", "rv:write", "reports:read", "exports"]


def make_key(admin, scopes):
    r = admin.post("/api-keys", {"label": f"pytest-{tag()}", "scopes": scopes})
    assert r.status_code == 201, r.text
    return r.json()["plaintext"]


def call(key, method, path, **kw):
    return httpx.request(method, f"{BASE_URL}/v1{path}", headers={"X-API-Key": key}, timeout=60, **kw)


@pytest.fixture(scope="module")
def full(admin):
    return make_key(admin, ALL)


def sent_vuln(c):
    v = saved_vuln(c)
    assert send_vuln(v['id']).status_code == 200
    return v


# --- keys and scopes ---------------------------------------------------------

def test_scopes_are_validated_when_a_key_is_created(admin):
    assert admin.post("/api-keys", {"label": "pytest-x", "scopes": []}).status_code == 422
    assert admin.post("/api-keys", {"label": "pytest-x", "scopes": ["users:write"]}).status_code == 422
    r = admin.post("/api-keys", {"label": f"pytest-{tag()}", "scopes": ["exports", "vulns:read", "exports"]})
    assert r.status_code == 201 and r.json()["scopes"] == ["exports", "vulns:read"]


def test_every_endpoint_needs_its_scope(admin, writer):
    v = new_vuln(writer)
    rep = new_report(writer)
    none = make_key(admin, ["vulns:write"])                 # a key with only an unrelated scope
    for method, path in [
        ("GET", "/vulnerabilities"), ("GET", f"/vulnerabilities/{v['id']}"),
        ("GET", f"/vulnerabilities/{v['id']}/attachments"), ("GET", f"/vulnerabilities/{v['id']}/export"),
        ("POST", f"/vulnerabilities/{v['id']}/rv"), ("GET", "/rv-queue"),
        ("GET", "/reports"), ("GET", f"/reports/{rep['id']}"), ("GET", f"/reports/{rep['id']}/export"),
    ]:
        r = call(none, method, path, json={"rv_id": "x"} if method == "POST" else None)
        assert r.status_code == 403, (path, r.status_code)
        assert "lacks the scope" in r.json()["detail"]
    assert call("wrong", "GET", "/vulnerabilities").status_code == 401
    assert httpx.get(f"{BASE_URL}/v1/vulnerabilities", headers={"Authorization": f"Bearer {writer.token}"}).status_code == 401


def test_keys_still_cannot_reach_the_ui_endpoints(full):
    for path in ("/vulnerabilities", "/reports", "/users", "/audit-logs", "/api-keys"):
        assert httpx.get(f"{BASE_URL}{path}", headers={"X-API-Key": full}).status_code == 401


# --- vulnerabilities -------------------------------------------------------------

def test_read_a_vulnerability_by_uuid_or_number_without_internal_notes(full, writer):
    v = saved_vuln(writer, internal_notes="segredo interno", cvss_score=7.5, source="nuclei",
                   operator_ids=[writer.user["id"]])
    by_id = call(full, "GET", f"/vulnerabilities/{v['id']}").json()
    by_number = call(full, "GET", f"/vulnerabilities/{v['internal_id'].lower()}").json()
    assert by_id == by_number
    assert by_id["internal_id"] == v["internal_id"] and by_id["status"] == "ready"
    assert by_id["operators"] == [writer.user["username"]]
    assert "internal_notes" not in by_id and "segredo" not in str(by_id)
    assert call(full, "GET", "/vulnerabilities/VULN-999999").status_code == 404


def test_list_filters_and_pages_in_update_order(full, writer):
    src = f"pytest-src-{tag()}"
    made = [new_vuln(writer, source=src, cvss_score=s) for s in (3, 6, 9)]
    page = call(full, "GET", "/vulnerabilities", params={"source": src}).json()
    assert [x["id"] for x in page["items"]] == [m["id"] for m in made] and page["next_cursor"] is None
    hi = call(full, "GET", "/vulnerabilities", params={"source": src, "cvss_min": 6}).json()["items"]
    assert len(hi) == 2
    assert call(full, "GET", "/vulnerabilities", params={"source": src, "status": "fixed"}).json()["items"] == []

    seen, cursor = [], None
    while True:
        p = call(full, "GET", "/vulnerabilities", params={"source": src, "limit": 1, **({"cursor": cursor} if cursor else {})}).json()
        seen += [x["id"] for x in p["items"]]
        cursor = p["next_cursor"]
        if not cursor:
            break
    assert seen == [m["id"] for m in made]
    assert call(full, "GET", "/vulnerabilities", params={"cursor": "garbage"}).status_code == 422


def test_updated_since_returns_what_changed(full, writer):
    src = f"pytest-sync-{tag()}"
    old = new_vuln(writer, source=src)
    changed = new_vuln(writer, source=src)
    mark = call(full, "GET", f"/vulnerabilities/{changed['id']}").json()["updated_at"]
    assert writer.patch(f"/vulnerabilities/{changed['id']}", {"version": changed["version"], "cvss_score": 4}).status_code == 200
    items = call(full, "GET", "/vulnerabilities", params={"source": src, "updated_since": mark}).json()["items"]
    assert [x["id"] for x in items] == [changed["id"]]
    assert old["id"] not in [x["id"] for x in items]
    with_z = call(full, "GET", "/vulnerabilities", params={"source": src, "updated_since": mark + "Z"}).json()["items"]
    assert [x["id"] for x in with_z] == [changed["id"]]                  # an ISO time in UTC with "Z" works too


def test_set_rv_through_the_queue(admin, full, writer):
    v = sent_vuln(writer)
    queue = [x["id"] for x in call(full, "GET", "/rv-queue").json()]
    assert v["id"] in queue
    rv_only = make_key(admin, ["rv:write"])                      # a ticketing system needs nothing else
    rv = f"RV-pytest-{tag()}"
    r = call(rv_only, "POST", f"/vulnerabilities/{v['internal_id']}/rv", json={"rv_id": rv})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "fixing" and r.json()["rv_id"] == rv
    assert r.json()["accepted_at"]                                   # recording it counts as accepting (D17)
    assert v["id"] not in [x["id"] for x in call(rv_only, "GET", "/rv-queue").json()]
    again = call(rv_only, "POST", f"/vulnerabilities/{v['id']}/rv", json={"rv_id": f"RV-2-{tag()}"})
    assert again.status_code == 409                                  # immutable once set
    draft = new_vuln(writer)
    assert call(rv_only, "POST", f"/vulnerabilities/{draft['id']}/rv", json={"rv_id": "x"}).status_code == 409
    rows = admin.get("/audit-logs", params={"action": "status_change", "page_size": 200}).json()["items"]
    assert any(x["entity_id"] == v["id"] and x["actor"].startswith("api:") for x in rows)   # the key is the actor


def test_exports_and_evidence(admin, full, writer):
    v = fixing_vuln(writer)
    up = upload(writer, f"/vulnerabilities/{new_vuln(writer)['id']}/attachments", "shot.png", png_bytes())
    assert up.status_code == 201, up.text
    pdf = call(full, "GET", f"/vulnerabilities/{v['id']}/export")
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"
    assert "attachment" in pdf.headers["content-disposition"]
    docx = call(full, "GET", f"/vulnerabilities/{v['id']}/export", params={"format": "docx"})
    assert docx.status_code == 200 and docx.content[:2] == b"PK"
    assert call(full, "GET", f"/vulnerabilities/{v['id']}/export", params={"format": "xlsx"}).status_code == 422

    att = up.json()
    owner = att["vulnerability_id"]
    listed = call(full, "GET", f"/vulnerabilities/{owner}/attachments").json()
    assert [a["id"] for a in listed] == [att["id"]]
    content = call(full, "GET", f"/attachments/{att['id']}/content")
    assert content.status_code == 200 and content.content == png_bytes()
    reports_only = make_key(admin, ["reports:read"])                  # vulnerability evidence needs vulns:read
    assert call(reports_only, "GET", f"/attachments/{att['id']}/content").status_code == 404


# --- reports ---------------------------------------------------------------------

def test_read_and_export_a_report(full, writer):
    rep = new_report(writer, client_name=f"pytest-client-{tag()}")
    assert writer.post(f"/reports/{rep['id']}/lock").status_code == 200
    assert writer.patch(f"/reports/{rep['id']}", {"internal_notes": "não sai"}).status_code == 200
    assert writer.post(f"/reports/{rep['id']}/sections", {"title": "Metodologia", "content_markdown": "OWASP"}).status_code == 201
    rv = report_vuln(writer, rep["id"])

    got = call(full, "GET", f"/reports/{rep['id']}").json()
    assert got["id"] == rep["id"] and got["status"] == "draft" and got["vulnerability_count"] == 1
    assert [s["title"] for s in got["sections"]] == ["Metodologia"]
    assert [x["id"] for x in got["vulnerabilities"]] == [rv["id"]]
    assert "internal_notes" not in got and "não sai" not in str(got)

    listed = call(full, "GET", "/reports", params={"client": rep["client_name"]}).json()["items"]
    assert [x["id"] for x in listed] == [rep["id"]]
    in_report = call(full, "GET", "/vulnerabilities", params={"report": rep["id"]}).json()["items"]
    assert [x["id"] for x in in_report] == [rv["id"]] and in_report[0]["report"]["id"] == rep["id"]

    for fmt, magic in (("pdf", b"%PDF"), ("xlsx", b"PK"), ("docx", b"PK")):
        r = call(full, "GET", f"/reports/{rep['id']}/export", params={"format": fmt})
        assert r.status_code == 200 and r.content[:len(magic)] == magic, fmt


def test_create_through_v1(full):
    r = call(full, "POST", "/vulnerabilities", json={"identifier": f"pytest-{tag()}", "source": "v1"})
    assert r.status_code == 201 and r.json()["status"] == "draft"


# --- batches -----------------------------------------------------------------

def test_vulns_of_one_run_share_a_batch(full, admin):
    r = call(full, "POST", "/batches")
    assert r.status_code == 201, r.text
    batch = r.json()["batch_id"]
    assert batch.startswith("BATCH-")
    ids = []
    for ref in (batch, batch.lower()):           # any case is the same batch
        r = call(full, "POST", "/vulnerabilities", json={"identifier": f"pytest-{tag()}", "batch_id": ref})
        assert r.status_code == 201 and r.json()["batch_id"] == batch, r.text
        ids.append(r.json()["id"])
    loose = call(full, "POST", "/vulnerabilities", json={"identifier": f"pytest-{tag()}"}).json()
    assert loose["batch_id"] is None

    listed = call(full, "GET", "/vulnerabilities", params={"batch": batch}).json()["items"]
    assert sorted(v["id"] for v in listed) == sorted(ids)
    assert call(full, "GET", f"/vulnerabilities/{ids[0]}").json()["batch_id"] == batch
    assert admin.get(f"/vulnerabilities/{ids[0]}").json()["batch_id"] == batch   # the portal shows it
    # It is a field, not metadata.
    assert "batch_id" not in call(full, "GET", f"/vulnerabilities/{ids[0]}").json()["metadata"]


def test_an_unknown_batch_is_refused(full):
    r = call(full, "POST", "/vulnerabilities", json={"identifier": f"pytest-{tag()}", "batch_id": "BATCH-999999"})
    assert r.status_code == 422 and "batch" in r.json()["detail"].lower()


def test_creating_a_batch_needs_the_write_scope(admin):
    reader_key = make_key(admin, ["vulns:read"])
    assert call(reader_key, "POST", "/batches").status_code == 403


# --- editing (PATCH) -------------------------------------------------------------

def _api_vuln(key, **fields):
    r = call(key, "POST", "/vulnerabilities", json={"identifier": f"pytest-{tag()}", **fields})
    assert r.status_code == 201, r.text
    return r.json()


def test_a_tool_edits_its_vulns_and_moves_them_between_batches(full, admin, writer):
    first, second = (call(full, "POST", "/batches").json()["batch_id"] for _ in range(2))
    v = _api_vuln(full, batch_id=first, source="nuclei")
    r = call(full, "PATCH", f"/vulnerabilities/{v['id']}",
             json={"batch_id": second.lower(), "cvss_score": 7.5, "cwe": "79", "operators": [writer.user["username"]]})
    assert r.status_code == 200, r.text
    out = r.json()
    assert (out["batch_id"], out["cvss_score"], out["cwe"], out["operators"]) == (second, 7.5, "CWE-79", [writer.user["username"]])
    assert out["source"] == "nuclei"                                    # untouched fields stay
    r = call(full, "PATCH", f"/vulnerabilities/{v['id']}", json={"batch_id": None})
    assert r.status_code == 200 and r.json()["batch_id"] is None
    assert admin.get(f"/vulnerabilities/{v['id']}").json()["version"] == 3   # one per real change

    from sqlalchemy import text

    from app.db import SessionLocal
    with SessionLocal() as s:
        details = s.execute(text("SELECT detail FROM audit_logs WHERE entity_id = :i AND action = 'update'"),
                            {"i": v["id"]}).scalars().all()
    assert {"from": first, "to": second} in [d.get("batch") for d in details]
    assert {"from": second, "to": None} in [d.get("batch") for d in details]


def test_editing_a_ready_vuln_keeps_the_required_fields(full, writer):
    v = saved_vuln(writer)
    r = call(full, "PATCH", f"/vulnerabilities/{v['id']}", json={"mitigation": "patch it"})
    assert r.status_code == 200 and r.json()["mitigation"] == "patch it" and r.json()["status"] == "ready"
    r = call(full, "PATCH", f"/vulnerabilities/{v['id']}", json={"description": "  "})
    assert r.status_code == 422 and "description" in r.json()["detail"]


def test_only_draft_and_ready_standalone_vulns_can_be_edited(full, admin, writer):
    sent = sent_vuln(writer)
    r = call(full, "PATCH", f"/vulnerabilities/{sent['internal_id']}", json={"identifier": "x"})
    assert r.status_code == 409 and "sent" in r.json()["detail"]
    rep = new_report(writer)
    inside = report_vuln(writer, rep["id"])
    assert call(full, "PATCH", f"/vulnerabilities/{inside['id']}", json={"identifier": "x"}).status_code == 409


def test_edit_refusals(full, admin):
    v = _api_vuln(full)
    path = f"/vulnerabilities/{v['id']}"
    assert call(full, "PATCH", path, json={"batch_id": "BATCH-999999"}).status_code == 422
    assert call(full, "PATCH", path, json={"status": "ready"}).status_code == 422      # the lifecycle stays in the portal
    assert call(full, "PATCH", path, json={"identifier": None}).status_code == 422    # nothing would be left
    assert call(full, "PATCH", "/vulnerabilities/VULN-999999999", json={"identifier": "x"}).status_code == 404
    assert call(make_key(admin, ["vulns:read"]), "PATCH", path, json={"identifier": "x"}).status_code == 403


def test_if_updated_at_guards_against_overwriting(full, writer):
    v = _api_vuln(full)
    seen = call(full, "GET", f"/vulnerabilities/{v['id']}").json()["updated_at"]
    current = writer.get(f"/vulnerabilities/{v['id']}").json()
    writer.patch(f"/vulnerabilities/{v['id']}", {"version": current["version"], "source": "edited in the portal"})
    r = call(full, "PATCH", f"/vulnerabilities/{v['id']}", json={"source": "tool", "if_updated_at": seen})
    assert r.status_code == 409
    fresh = call(full, "GET", f"/vulnerabilities/{v['id']}").json()["updated_at"]
    r = call(full, "PATCH", f"/vulnerabilities/{v['id']}", json={"source": "tool", "if_updated_at": fresh})
    assert r.status_code == 200 and r.json()["source"] == "tool"


# --- imports: past vulnerabilities with their history (vulns:import) --------------

@pytest.fixture(scope="module")
def importer(admin):
    return make_key(admin, ["vulns:write", "vulns:import", "vulns:read"])


def past(**fields):
    body = {"identifier": f"pytest-{tag()}", "description": "d", "finding_detail": "f", "status": "sent",
            "created_at": "2025-02-03T10:00:00Z", "ready_at": "2025-02-04T10:00:00Z",
            "sent_at": "2025-02-05T10:00:00Z"}
    return {**body, **fields}


def free_number(admin):
    """A VULN number above any in use (the test DB is shared)."""
    import re
    nums = [int(m) for m in re.findall(r'"internal_id":"VULN-(\d+)"', admin.get("/vulnerabilities").text)]
    return f"VULN-{max(nums, default=0) + 1000:04d}"


def test_history_needs_the_import_scope(full):
    for extra in ({"status": "sent"}, {"created_at": "2025-01-01T00:00:00Z"}, {"internal_id": "VULN-0001"}):
        r = call(full, "POST", "/vulnerabilities", json={"identifier": f"pytest-{tag()}", **extra})
        assert r.status_code == 403 and "vulns:import" in r.json()["detail"], (extra, r.text)


def test_import_a_fixed_vuln_keeps_its_dates_number_and_rv(importer, admin):
    number, rv = free_number(admin), f"RV-PYTEST-{tag()}"
    r = call(importer, "POST", "/vulnerabilities", json=past(
        status="fixed", internal_id=number.lower(), rv_id=rv, internal_notes="from the old tracker",
        fixing_at="2025-02-10T10:00:00-03:00", retesting_at="2025-03-01T10:00:00Z",
        fixed_at="2025-03-02T10:00:00Z", accepted_by="admin"))
    assert r.status_code == 201, r.text
    assert r.json()["internal_id"] == number and r.json()["imported"] is True
    v = admin.get(f"/vulnerabilities/{r.json()['id']}").json()
    assert v["status"] == "fixed" and v["rv_id"] == rv and v["imported_at"]
    assert v["created_at"].startswith("2025-02-03T10:00") and v["fixing_at"].startswith("2025-02-10T13:00")
    assert v["accepted_at"] == v["fixing_at"]           # recording the RV ID accepted it
    assert v["updated_at"].startswith("2025-03-02T10:00")   # its last date, not now
    assert v["internal_notes"] == "from the old tracker"
    # The counter moved past it: the next number is after the imported one.
    nxt = call(importer, "POST", "/vulnerabilities", json={**past(status="ready"), "sent_at": None,
                                                           "identifier": f"pytest-{tag()}"}).json()
    assert int(nxt["internal_id"].split("-")[1]) > int(number.split("-")[1])
    # The same number or RV ID cannot come twice.
    assert call(importer, "POST", "/vulnerabilities", json=past(internal_id=number)).status_code == 409
    again = past(status="fixing", rv_id=rv.lower(), fixing_at="2025-02-10T10:00:00Z")
    assert call(importer, "POST", "/vulnerabilities", json=again).status_code == 409


def test_import_a_risk_accepted_vuln(importer, admin):
    r = call(importer, "POST", "/vulnerabilities", json=past(
        status="risk_accepted", risk_accepted_at="2025-02-20T10:00:00Z", risk_reason="legacy system"))
    assert r.status_code == 201, r.text
    v = admin.get(f"/vulnerabilities/{r.json()['id']}").json()
    assert v["status"] == "risk_accepted" and v["risk_reason"] == "legacy system" and v["rv_id"] is None


def test_an_imported_accepted_vuln_waits_in_a_lote_of_its_own(importer):
    from tests.conftest import blue_team_client

    r = call(importer, "POST", "/vulnerabilities", json=past(accepted_at="2025-02-06T10:00:00Z"))
    assert r.status_code == 201, r.text
    bt = blue_team_client()
    v = bt.get(f"/blue-team/vulnerabilities/{r.json()['id']}").json()
    assert v["rv_group"] and {g["id"]: g for g in bt.get("/blue-team/rv-groups").json()}[v["rv_group_id"]]["vuln_count"] == 1
    plain = call(importer, "POST", "/vulnerabilities", json=past())
    assert bt.get(f"/blue-team/vulnerabilities/{plain.json()['id']}").json()["rv_group_id"] is None


def test_import_checks_the_dates_against_the_status(importer):
    cases = [
        (past(status="fixing", rv_id="X-1"), "fixing_at"),                     # a step's date missing
        (past(status="sent", fixed_at="2025-03-01T00:00:00Z"), "not part"),      # a later step's date
        (past(status="sent", ready_at="2025-02-06T10:00:00Z"), "after"),         # out of order
        (past(status="fixing", fixing_at="2025-02-10T10:00:00Z"), "rv_id"),     # no RV ID
        (past(status="risk_accepted", risk_accepted_at="2025-02-20T10:00:00Z"), "risk_reason"),
        (past(created_at="2099-01-01T00:00:00Z"), "future"),
        (past(status="sent", updated_at="2025-01-01T00:00:00Z"), "updated_at"),
        (past(status="sent", accepted_at="2025-02-06T00:00:00Z", accepted_by="nobody-pytest"), "unknown user"),
        (past(status="ready", sent_at=None, internal_id="nope"), "VULN-"),
    ]
    for body, expected in cases:
        body = {k: v for k, v in body.items() if v is not None}
        r = call(importer, "POST", "/vulnerabilities", json=body)
        assert r.status_code == 422 and expected in r.text, (body, r.text)


def test_a_plain_create_with_the_import_scope_is_still_new(importer, admin):
    r = call(importer, "POST", "/vulnerabilities", json={"identifier": f"pytest-{tag()}"})
    assert r.status_code == 201 and r.json()["imported"] is False
    assert admin.get(f"/vulnerabilities/{r.json()['id']}").json()["imported_at"] is None
