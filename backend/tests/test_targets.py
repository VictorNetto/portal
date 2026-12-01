"""Targets: the assets a vulnerability was found on (IPs, ranges, hostnames, URLs...), a list like
the references, but free text."""

import io

import openpyxl
from conftest import defense_client, new_vuln, saved_vuln, tag
from test_export_choices import docx_text, pdf_text
from test_integration import _api_vuln, call, make_key

TARGETS = ["10.20.30.40", "app.exemplo.com.br", "https://app.exemplo.com.br/login", "10.0.0.0/24"]


def test_targets_are_kept_in_order_trimmed_and_without_repeats(writer):
    v = new_vuln(writer, targets=["  10.20.30.40 ", "", "APP.exemplo.com.br", "app.exemplo.com.br", "10.20.30.40"])
    assert v["targets"] == ["10.20.30.40", "APP.exemplo.com.br"]
    r = writer.patch(f"/vulnerabilities/{v['id']}", {"version": v["version"], "targets": TARGETS})
    assert r.status_code == 200 and r.json()["targets"] == TARGETS
    rows = writer.get("/vulnerabilities").json()
    rows = rows["items"] if isinstance(rows, dict) else rows
    assert next(x for x in rows if x["id"] == v["id"])["targets"] == TARGETS     # in the list rows, for the filter


def test_targets_have_limits(writer):
    def refused(targets):
        return writer.post("/vulnerabilities", {"identifier": f"pytest-{tag()}", "targets": targets}).status_code == 422
    assert refused(["x" * 501])
    assert refused(["10.0.0.1\n10.0.0.2"])                       # one asset per item
    assert refused([f"10.0.{i // 256}.{i % 256}" for i in range(1001)])
    assert not refused([f"10.0.{i // 256}.{i % 256}" for i in range(1000)])


def test_targets_follow_the_content_rules_once_sent(writer):
    v = saved_vuln(writer, targets=["10.1.1.1"])
    assert writer.post(f"/vulnerabilities/{v['id']}/send").status_code == 200
    v = writer.get(f"/vulnerabilities/{v['id']}").json()
    r = writer.patch(f"/vulnerabilities/{v['id']}", {"version": v["version"], "targets": ["10.9.9.9"]})
    assert r.status_code in (403, 409, 422), r.text
    got = defense_client().get(f"/defense/vulnerabilities/{v['id']}").json()
    assert got["targets"] == ["10.1.1.1"]                         # the defense team sees where to fix
    assert any(x["id"] == v["id"] and x["targets"] == ["10.1.1.1"]
               for x in defense_client().get("/defense/vulnerabilities").json())


def test_targets_go_into_the_documents_unless_left_out(writer):
    v = new_vuln(writer, targets=["alvo-pdf.exemplo.com.br", "10.77.0.1"])
    for fmt, text in (("pdf", pdf_text), ("docx", docx_text)):
        body = text(writer.get(f"/vulnerabilities/{v['id']}/export", params={"format": fmt}).content)
        assert "Alvos" in body and "alvo-pdf.exemplo.com.br" in body and "10.77.0.1" in body, fmt
    assert writer.put(f"/vulnerabilities/{v['id']}/export-sections", {"hidden": ["targets"]}).status_code == 200
    for fmt, text in (("pdf", pdf_text), ("docx", docx_text)):
        assert "alvo-pdf" not in text(writer.get(f"/vulnerabilities/{v['id']}/export", params={"format": fmt}).content), fmt


def test_targets_are_a_column_of_the_spreadsheet(writer):
    from conftest import new_report, report_vuln
    rep = new_report(writer)
    report_vuln(writer, rep["id"], targets=["10.5.5.5", "db.exemplo.com.br"])
    ws = openpyxl.load_workbook(io.BytesIO(writer.get(f"/reports/{rep['id']}/export", params={"format": "xlsx"}).content)).active
    assert ws["C1"].value == "Alvos" and ws["C2"].value == "10.5.5.5\ndb.exemplo.com.br"


def test_a_tool_sends_edits_reads_and_searches_targets(admin):
    key = make_key(admin, ["vulns:read", "vulns:write"])
    host = f"h{tag()}.exemplo.com.br"
    v = _api_vuln(key, targets=[host, "10.8.8.8"])
    r = call(key, "PATCH", f"/vulnerabilities/{v['id']}", json={"targets": [host, "10.8.8.9"]})
    assert r.status_code == 200 and r.json()["targets"] == [host, "10.8.8.9"]
    assert call(key, "GET", f"/vulnerabilities/{v['id']}").json()["targets"] == [host, "10.8.8.9"]
    found = call(key, "GET", "/vulnerabilities", params={"target": host[:8].upper()}).json()["items"]
    assert [x["id"] for x in found] == [v["id"]]
    wild = call(key, "GET", "/vulnerabilities", params={"target": "%", "limit": 100}).json()["items"]
    assert v["id"] not in [x["id"] for x in wild]                # % is a character, not a wildcard
