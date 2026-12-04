"""Integração Blue Team: the admin sets the lote export's columns and the RV import's (D17)."""

import csv
import io

import pytest
from openpyxl import load_workbook

from app.db import SessionLocal
from app.devdata.content import BT_LAYOUT
from app.models.app_setting import AppSetting
from tests.conftest import blue_team_client
from tests.test_blue_team import sent_vuln

PATH = "/blue-team-layout"


@pytest.fixture
def restore(admin):
    """The layout is portal-wide: put the tests' one back after each test."""
    yield
    assert admin.put(PATH, BT_LAYOUT).status_code == 200


def test_only_admins(writer):
    bt = blue_team_client()
    for c in (writer, bt):
        assert c.get(PATH).status_code == 403
        assert c.put(PATH, {"export": [], "import": []}).status_code == 403


def test_there_is_no_default(admin, writer, restore):
    """Until an admin saves a layout there is none, and a lote can't be exported."""
    bt = blue_team_client()
    v = sent_vuln(writer)
    g = bt.post("/blue-team/rv-groups", {"vuln_ids": [v["id"]]}).json()["group"]
    with SessionLocal() as s:
        s.delete(s.get(AppSetting, "blue_team_layout"))
        s.commit()
    body = admin.get(PATH).json()
    assert body["layout"] is None and body["version"] == 0 and "default" not in body
    assert "fixed" in body["export_fields"] and body["import_fields"] == ["key", "rv_id", "ignore"]
    assert body["key_fields"] == ["uuid", "internal_id", "identifier"] and "uuid" in body["export_fields"]
    assert body["options"]["sent_at"] == {"date": ["datetime", "date", "iso"]}
    assert set(body["limited"]) == {"identifier", "description", "mitigation"}
    r = bt.get(f"/blue-team/rv-groups/{g['id']}/export")
    assert r.status_code == 409 and "not configured" in r.json()["detail"]
    assert next(x for x in bt.get("/blue-team/rv-groups").json() if x["id"] == g["id"])["export_count"] == 0


def test_options_shape_the_values(admin):
    layout = {"export": [
        {"header": "Chave", "field": "internal_id", "key": True},
        {"header": "Nota", "field": "cvss", "decimal": "comma"},
        {"header": "Sev", "field": "severity", "labels": "number"},
        {"header": "Alvos", "field": "targets", "sep": "semicolon"},
        {"header": "Dia", "field": "sent_at", "date": "date"},
        {"header": "ISO", "field": "accepted_at", "date": "iso"},
        {"header": "Desc", "field": "description", "limit": 10},
        {"header": "Mit", "field": "mitigation"},
    ], "import": [{"header": "Chave", "field": "key"}, {"header": "RV", "field": "rv_id"}]}
    r = admin.post(f"{PATH}/preview", layout)
    assert r.status_code == 200, r.text
    row = r.json()["rows"][0]
    assert row[1] == "9,8" and row[2] == 4 and row[3] == "10.0.0.5; portal.exemplo.com.br"
    assert len(row[4]) == 10 and row[4][2] == "/"
    assert "T" in row[5] and row[5][:4].isdigit()
    assert len(row[6]) == 10 and row[6].endswith("…")
    assert row[7] == "Usar consultas parametrizadas."
    # Missing options take the first choice; options of other data are dropped.
    saved = admin.post(f"{PATH}/preview", {**layout, "export": [
        {"header": "Chave", "field": "internal_id", "key": True, "sep": "comma"},
        {"header": "Alvos", "field": "targets"}]}).json()
    assert saved["rows"][0][1] == "10.0.0.5\nportal.exemplo.com.br"


@pytest.mark.parametrize("col, problem", [
    ({"header": "X", "field": "sent_at", "date": "unix"}, "unknown date 'unix'"),
    ({"header": "X", "field": "targets", "sep": "|"}, "unknown sep"),
    ({"header": "X", "field": "description", "limit": 0}, "the limit must be between"),
    ({"header": "X", "field": "description", "limit": 999999}, "the limit must be between"),
])
def test_a_bad_option_is_refused(admin, col, problem):
    r = admin.put(PATH, {"export": [{"header": "K", "field": "uuid", "key": True}, col],
                         "import": [{"header": "K", "field": "key"}, {"header": "R", "field": "rv_id"}]})
    assert r.status_code == 422 and problem in r.json()["detail"], r.text


def test_the_lote_export_follows_the_saved_layout(admin, writer, restore):
    layout = {
        "export": [
            {"header": "Chave", "field": "internal_id", "key": True},
            {"header": "Título", "field": "identifier"},
            {"header": "Área", "field": "fixed", "value": "Segurança"},
            {"header": "Criticidade", "field": "severity"},
            {"header": "UUID", "field": "uuid"},
            {"header": "RV", "field": "fixed", "value": ""},
        ],
        "import": [{"header": "Obs", "field": "ignore"}, {"header": "Chave", "field": "key"}, {"header": "RV", "field": "rv_id"}],
    }
    r = admin.put(PATH, layout)
    assert r.status_code == 200, r.text
    assert r.json()["version"] >= 1 and r.json()["updated_by"]

    bt = blue_team_client()
    v = sent_vuln(writer, cvss_score=9.1)
    g = bt.post("/blue-team/rv-groups", {"vuln_ids": [v["id"]]}).json()["group"]
    rows = list(csv.reader(io.StringIO(
        bt.get(f"/blue-team/rv-groups/{g['id']}/export", params={"format": "csv"}).content.decode("utf-8-sig"))))
    assert rows[0] == ["Chave", "Título", "Área", "Criticidade", "UUID", "RV"]
    assert rows[1] == [v["internal_id"], v["identifier"], "Segurança", "Crítica", v["id"], ""]
    ws = load_workbook(io.BytesIO(bt.get(f"/blue-team/rv-groups/{g['id']}/export").content)).active
    assert [c.value for c in ws[1]] == ["Chave", "Título", "Área", "Criticidade", "UUID", "RV"]

    logs = admin.get("/audit-logs", params={"entity_type": "setting", "page_size": 20}).json()["items"]
    assert any(x["detail"].get("setting") == "blue_team_layout" for x in logs)


@pytest.mark.parametrize("layout, problem", [
    ({"export": [], "import": [{"header": "A", "field": "key"}, {"header": "B", "field": "rv_id"}]},
     "at least one column"),
    ({"export": [{"header": "A", "field": "identifier", "key": True}, {"header": " a ", "field": "cwe"}],
      "import": [{"header": "A", "field": "key"}, {"header": "B", "field": "rv_id"}]}, "repeated"),
    ({"export": [{"header": "A", "field": "internal_notes"}],
      "import": [{"header": "A", "field": "key"}, {"header": "B", "field": "rv_id"}]}, "unknown data"),
    ({"export": [{"header": "A", "field": "identifier", "key": True}], "import": [{"header": "A", "field": "key"}]},
     "exactly one column must hold 'rv_id'"),
    ({"export": [{"header": "A", "field": "identifier"}],
      "import": [{"header": "A", "field": "key"}, {"header": "B", "field": "rv_id"}]}, "exactly one column must be the key"),
    ({"export": [{"header": "A", "field": "cvss", "key": True}],
      "import": [{"header": "A", "field": "key"}, {"header": "B", "field": "rv_id"}]}, "'cvss' cannot be the key"),
    ({"export": [{"header": "A", "field": "identifier", "key": True}],
      "import": [{"header": "B", "field": "rv_id"}]}, "exactly one column must hold 'key'"),
    ({"export": [{"header": "", "field": "identifier"}],
      "import": [{"header": "A", "field": "key"}, {"header": "B", "field": "rv_id"}]}, "header is required"),
])
def test_a_bad_layout_is_refused(admin, layout, problem):
    r = admin.put(PATH, layout)
    assert r.status_code == 422 and problem in r.json()["detail"], r.text


def test_preview_and_sample_use_the_layout_being_edited(admin):
    layout = {"export": [{"header": "Chave", "field": "internal_id", "key": True}, {"header": "Nota", "field": "cvss"},
                         {"header": "Fixo", "field": "fixed", "value": "x"}],
              "import": [{"header": "Chave", "field": "key"}, {"header": "RV", "field": "rv_id"}]}
    r = admin.post(f"{PATH}/preview", layout)
    assert r.status_code == 200 and r.json()["headers"] == ["Chave", "Nota", "Fixo"]
    assert len(r.json()["rows"]) == 5 and r.json()["rows"][0] == ["VULN-0042", 9.8, "x"]
    r = admin.post(f"{PATH}/sample", layout, params={"format": "xlsx"})
    assert r.status_code == 200
    ws = load_workbook(io.BytesIO(r.content)).active
    assert ws.max_row == 6 and [c.value for c in ws[2]] == ["VULN-0042", 9.8, "x"]
    assert admin.get(PATH).json()["layout"]["export"][0]["header"] == "Lote"     # nothing was saved
