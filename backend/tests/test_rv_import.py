"""The RV import (D17): the RV tool's file for a lote, read with the admin's import columns,
records the RV ID of each vuln it names; every other row is reported and left alone."""

import csv
import io

import pytest
from openpyxl import Workbook, load_workbook

from tests.conftest import make_user, record_rv, tag
from tests.test_blue_team import sent_vuln
from tests.test_rv_groups import accept, vuln


@pytest.fixture(scope="module")
def blue_team(admin):
    return make_user(admin, "blue_team")


def export_csv(bt, g) -> list[list[str]]:
    r = bt.get(f"/blue-team/rv-groups/{g['id']}/export", params={"format": "csv"})
    assert r.status_code == 200, r.text
    return list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))


def as_csv(rows, delimiter=",") -> bytes:
    out = io.StringIO()
    csv.writer(out, delimiter=delimiter).writerows(rows)
    return out.getvalue().encode("utf-8-sig")


def upload(bt, g, data: bytes, name="retorno.csv"):
    return bt.post(f"/blue-team/rv-groups/{g['id']}/import", files={"file": (name, data)})


def outcomes(body) -> dict:
    return {r["key"]: r["outcome"] for r in body["rows"]}


def test_the_exported_file_comes_back_with_rv_ids(writer, blue_team):
    a, b, c = (sent_vuln(writer) for _ in range(3))
    g = accept(blue_team, a, b, c)["group"]
    rows = export_csv(blue_team, g)
    head = rows[0]
    key, rv = head.index("ID interno"), head.index("ID RV")
    rvs = {}
    for line in rows[1:]:
        if line[key] != c["internal_id"]:          # c's RV isn't open yet: blank
            line[rv] = rvs[line[key]] = f"RV-{tag()}"
    r = upload(blue_team, g, as_csv(rows, ";"))   # Excel in pt-BR saves with ";"
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["applied"] == 2 and body["waiting"] == 1
    assert outcomes(body) == {a["internal_id"]: "applied", b["internal_id"]: "applied", c["internal_id"]: "no_rv"}
    for v in (a, b):
        got = vuln(blue_team, v)
        assert got["status"] == "fixing" and got["rv_id"] == rvs[v["internal_id"]]
    assert vuln(blue_team, c)["status"] == "sent"

    # The same file again: nothing new, and nothing breaks.
    again = upload(blue_team, g, as_csv(rows)).json()
    assert again["applied"] == 0 and set(outcomes(again).values()) == {"same_rv", "no_rv"}


def test_an_xlsx_with_the_columns_anywhere(writer, blue_team):
    """Columns are found by header (case and spaces ignored), and other columns are not read."""
    a = sent_vuln(writer)
    g = accept(blue_team, a)["group"]
    wb = Workbook()
    ws = wb.active
    rv = f"RV-{tag()}"
    ws.append(["Observação", "  id rv ", "Status", "ID INTERNO"])
    ws.append(["aberto", rv, "novo", a["internal_id"].lower()])
    ws.append([None, None, None, None])
    out = io.BytesIO()
    wb.save(out)
    r = upload(blue_team, g, out.getvalue(), "retorno.xlsx")
    assert r.status_code == 200, r.text
    assert r.json()["applied"] == 1 and vuln(blue_team, a)["rv_id"] == rv


def test_rows_that_cannot_apply_are_reported(writer, blue_team):
    a, b, c, d, e = (sent_vuln(writer) for _ in range(5))
    other = sent_vuln(writer)
    g = accept(blue_team, a, b, c, d, e)["group"]
    accept(blue_team, other)
    taken = f"RV-{tag()}"
    assert record_rv(sent_vuln(writer)["id"], taken).status_code == 200
    dup = f"RV-{tag()}"
    ok = f"RV-{tag()}"
    rows = [
        ["ID interno", "ID RV"],
        [a["internal_id"], taken],                       # used by another vuln of the portal
        [b["internal_id"], dup], [c["internal_id"], dup],  # one RV ID, two vulns
        [d["internal_id"], f"RV-{tag()}"], [d["internal_id"], f"RV-{tag()}"],   # one vuln, two RV IDs
        [other["internal_id"], f"RV-{tag()}"],           # another lote's
        ["VULN-NOPE", f"RV-{tag()}"],
        ["", f"RV-{tag()}"],
        [e["internal_id"], "x" * 201],
        ["", ""],                                        # blank: skipped, not reported
    ]
    r = upload(blue_team, g, as_csv(rows))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["applied"] == 0 and body["waiting"] == 5 and len(body["rows"]) == 9
    got = [(x["row"], x["outcome"]) for x in body["rows"]]
    assert got == [(2, "rv_taken"), (3, "rv_repeated"), (4, "rv_repeated"), (5, "key_repeated"),
                   (6, "key_repeated"), (7, "unknown"), (8, "unknown"), (9, "no_key"), (10, "rv_too_long")]
    # One good row still applies next to the bad ones.
    rows.append([e["internal_id"], ok])
    body = upload(blue_team, g, as_csv(rows)).json()
    assert body["applied"] == 1 and vuln(blue_team, e)["rv_id"] == ok


def test_a_vuln_that_left_the_wait_is_not_touched(writer, blue_team):
    a = sent_vuln(writer)
    g = accept(blue_team, a)["group"]
    b = sent_vuln(writer)
    g2 = accept(blue_team, b)["group"]
    assert blue_team.post(f"/blue-team/vulnerabilities/{b['id']}/risk-accept", {"reason": "pytest"}).status_code == 200
    body = upload(blue_team, g, as_csv([["ID interno", "ID RV"], [a["internal_id"], f"RV-{tag()}"]])).json()
    assert body["applied"] == 1
    # g2 has nothing waiting any more: the lote is gone.
    assert upload(blue_team, g2, as_csv([["ID interno", "ID RV"], [b["internal_id"], "X"]])).status_code == 404


@pytest.mark.parametrize("data, problem", [
    (b"", "empty"),
    (b"Chave;Outro\nVULN-1;x\n", "no 'ID interno' column"),
    (b"ID interno,ID RV,ID RV\nVULN-1,a,b\n", "more than one 'ID RV' column"),
    (b"ID interno,ID RV\n", "no rows"),
    (b"PK\x03\x04 not really a zip", "not a readable"),
])
def test_a_bad_file_is_refused_whole(writer, blue_team, data, problem):
    a = sent_vuln(writer)
    g = accept(blue_team, a)["group"]
    r = upload(blue_team, g, data)
    assert r.status_code == 422 and problem in r.json()["detail"], r.text
    assert vuln(blue_team, a)["status"] == "sent"


def test_only_the_blue_team_imports(writer, blue_team):
    a = sent_vuln(writer)
    g = accept(blue_team, a)["group"]
    assert upload(writer, g, as_csv([["ID interno", "ID RV"], [a["internal_id"], "X"]])).status_code == 403


def test_the_import_is_audited(admin, writer, blue_team):
    a = sent_vuln(writer)
    g = accept(blue_team, a)["group"]
    upload(blue_team, g, as_csv([["ID interno", "ID RV"], [a["internal_id"], f"RV-{tag()}"]]), "volta.csv")
    logs = admin.get("/audit-logs", params={"entity_type": "rv_group", "page_size": 50}).json()["items"]
    entry = next(x for x in logs if x["detail"].get("rv_import") == "volta.csv" and x["entity_id"] == g["id"])
    assert entry["detail"]["applied"] == 1 and entry["detail"]["rows"] == 1


def test_the_xlsx_export_round_trips(writer, blue_team):
    a = sent_vuln(writer)
    g = accept(blue_team, a)["group"]
    wb = load_workbook(io.BytesIO(blue_team.get(f"/blue-team/rv-groups/{g['id']}/export").content))
    ws = wb.active
    rv_col = [c.value for c in ws[1]].index("ID RV") + 1
    number = int(tag(), 16)
    ws.cell(row=2, column=rv_col, value=number)          # a number: read as "123", not "123.0"
    out = io.BytesIO()
    wb.save(out)
    body = upload(blue_team, g, out.getvalue(), "lote.xlsx").json()
    assert body["applied"] == 1 and vuln(blue_team, a)["rv_id"] == str(number)
