"""Lotes (D17): sent vulns the Blue Team accepts together wait for their RV IDs together and are
exported together, whole, for the tool that creates the RVs."""

import csv
import io

import pytest
from openpyxl import load_workbook

from tests.conftest import make_user, tag
from tests.test_blue_team import sent_vuln


@pytest.fixture(scope="module")
def blue_team(admin):
    return make_user(admin, "blue_team")


def accept(bt, *vulns):
    r = bt.post("/blue-team/rv-groups", {"vuln_ids": [v["id"] for v in vulns]})
    assert r.status_code == 201, r.text
    return r.json()


def groups(bt) -> dict:
    return {g["id"]: g for g in bt.get("/blue-team/rv-groups").json()}


def vuln(bt, v) -> dict:
    return bt.get(f"/blue-team/vulnerabilities/{v['id']}").json()


def test_accepting_several_makes_one_lote(writer, blue_team):
    a, b, c = (sent_vuln(writer) for _ in range(3))
    res = accept(blue_team, a, b)
    g = res["group"]
    assert res["accepted"] == 2 and res["skipped"] == 0 and g["vuln_count"] == 2 and g["number"] > 0
    assert g["creator"]["username"] == blue_team.user["username"] and g["exported_at"] is None
    for v in (a, b):
        body = vuln(blue_team, v)
        assert body["accepted_at"] and body["rv_group_id"] == g["id"]
    assert vuln(blue_team, c)["rv_group_id"] is None
    assert groups(blue_team)[g["id"]]["vuln_count"] == 2

    # Accepting again skips what is no longer new; a second lote holds only the new one.
    res = accept(blue_team, a, c)
    assert (res["accepted"], res["skipped"]) == (1, 1) and res["group"]["number"] > g["number"]
    r = blue_team.post("/blue-team/rv-groups", {"vuln_ids": [a["id"]]})
    assert r.status_code == 409


def test_accepting_one_from_its_page_is_a_lote_of_one(writer, blue_team):
    v = sent_vuln(writer)
    body = blue_team.post(f"/blue-team/vulnerabilities/{v['id']}/accept").json()
    assert body["rv_group_id"] and groups(blue_team)[body["rv_group_id"]]["vuln_count"] == 1


def test_export_is_the_whole_lote(writer, blue_team):
    a, b = sent_vuln(writer, identifier=f"=cmd-{tag()}"), sent_vuln(writer)
    g = accept(blue_team, a, b)["group"]
    r = blue_team.get(f"/blue-team/rv-groups/{g['id']}/export", params={"format": "csv"})
    assert r.status_code == 200 and r.headers["content-type"].startswith("text/csv")
    assert f"lote-{g['number']:04d}.csv" in r.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(r.content.decode("utf-8-sig"))))
    assert rows[0][0] == "Lote" and rows[0][-1] == "ID RV" and len(rows) == 3
    assert {row[1] for row in rows[1:]} == {a["internal_id"], b["internal_id"]}
    assert all(row[-1] == "" for row in rows[1:])               # left for the RV tool
    assert "'=cmd-" in r.content.decode("utf-8-sig")            # never a formula

    r = blue_team.get(f"/blue-team/rv-groups/{g['id']}/export", params={"format": "xlsx"})
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    assert ws.max_row == 3 and ws["A1"].value == "Lote"
    again = groups(blue_team)[g["id"]]
    assert again["export_count"] == 2 and again["exported_at"] and again["exporter"]["username"] == blue_team.user["username"]
    assert blue_team.get(f"/blue-team/rv-groups/{g['id']}/export", params={"format": "pdf"}).status_code == 422


def test_take_one_out_and_cancel_the_rest(writer, blue_team):
    a, b, c = (sent_vuln(writer) for _ in range(3))
    g = accept(blue_team, a, b, c)["group"]
    r = blue_team.delete(f"/blue-team/rv-groups/{g['id']}/vulnerabilities/{a['id']}")
    assert r.status_code == 200 and r.json()["accepted_at"] is None and r.json()["rv_group_id"] is None
    assert groups(blue_team)[g["id"]]["vuln_count"] == 2
    assert blue_team.delete(f"/blue-team/rv-groups/{g['id']}/vulnerabilities/{a['id']}").status_code == 404

    assert blue_team.delete(f"/blue-team/rv-groups/{g['id']}").status_code == 204
    assert g["id"] not in groups(blue_team)
    for v in (b, c):
        body = vuln(blue_team, v)
        assert body["status"] == "sent" and body["accepted_at"] is None and body["rv_group_id"] is None
    assert blue_team.get(f"/blue-team/rv-groups/{g['id']}/export").status_code == 404


def test_rv_and_risk_take_a_vuln_out_of_the_wait(writer, blue_team):
    a, b, c = (sent_vuln(writer) for _ in range(3))
    g = accept(blue_team, a, b, c)["group"]
    assert blue_team.post(f"/blue-team/vulnerabilities/{a['id']}/rv", {"rv_id": f"RV-{tag()}"}).status_code == 200
    assert vuln(blue_team, a)["rv_group_id"] == g["id"]        # where it came from stays
    r = blue_team.post(f"/blue-team/vulnerabilities/{b['id']}/risk-accept", {"reason": "Sistema legado"})
    assert r.json()["rv_group_id"] is None
    assert groups(blue_team)[g["id"]]["vuln_count"] == 1
    rows = blue_team.get(f"/blue-team/rv-groups/{g['id']}/export", params={"format": "csv"}).content
    assert len(list(csv.reader(io.StringIO(rows.decode("utf-8-sig"))))) == 2
    blue_team.post(f"/blue-team/vulnerabilities/{c['id']}/rv", {"rv_id": f"RV-{tag()}"})
    assert g["id"] not in groups(blue_team)                    # nothing left waiting


def test_a_correction_back_to_sent_returns_the_vuln_to_novas(admin, writer, blue_team):
    v = sent_vuln(writer)
    accept(blue_team, v)
    blue_team.post(f"/blue-team/vulnerabilities/{v['id']}/rv", {"rv_id": f"RV-{tag()}"})
    r = admin.post(f"/vulnerabilities/{v['id']}/correction", {"to": "sent", "reason": "RV errado"})
    assert r.status_code == 200, r.text
    body = vuln(blue_team, v)
    assert body["accepted_at"] is None and body["rv_group_id"] is None and body["rv_id"] is None


def test_lotes_are_audited_and_blue_team_only(admin, writer, blue_team):
    v = sent_vuln(writer)
    g = accept(blue_team, v)["group"]
    blue_team.get(f"/blue-team/rv-groups/{g['id']}/export")
    rows = admin.get("/audit-logs", params={"page_size": 200}).json()["items"]
    mine = [(x["action"], x["entity_type"]) for x in rows if x["entity_id"] == g["id"]]
    assert ("create", "rv_group") in mine and ("export", "rv_group") in mine
    assert writer.get("/blue-team/rv-groups").status_code == 403
    assert writer.post("/blue-team/rv-groups", {"vuln_ids": [v["id"]]}).status_code == 403
