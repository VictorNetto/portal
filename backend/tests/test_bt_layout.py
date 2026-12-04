"""Integração Blue Team: the admin sets the lote export's columns and the RV import's (D17)."""

import csv
import io

import pytest
from openpyxl import load_workbook

from tests.conftest import blue_team_client
from tests.test_blue_team import sent_vuln

PATH = "/blue-team-layout"


@pytest.fixture
def restore(admin):
    """The layout is portal-wide: put the default back after each test."""
    yield
    default = admin.get(PATH).json()["default"]
    assert admin.put(PATH, default).status_code == 200


def test_only_admins(writer):
    bt = blue_team_client()
    for c in (writer, bt):
        assert c.get(PATH).status_code == 403
        assert c.put(PATH, {"export": [], "import": []}).status_code == 403


def test_default_layout_is_the_current_file(admin):
    body = admin.get(PATH).json()
    assert body["layout"]["export"][0] == {"header": "Lote", "field": "lote"}
    assert body["layout"]["export"][1] == {"header": "ID interno", "field": "internal_id", "key": True}
    assert body["layout"]["import"] == [{"header": "ID interno", "field": "key"}, {"header": "ID RV", "field": "rv_id"}]
    assert "fixed" in body["export_fields"] and body["import_fields"] == ["key", "rv_id", "ignore"]
    assert body["key_fields"] == ["uuid", "internal_id", "identifier"] and "uuid" in body["export_fields"]


def test_the_lote_export_follows_the_saved_layout(admin, writer, restore):
    layout = {
        "export": [
            {"header": "Chave", "field": "internal_id", "key": True},
            {"header": "Título", "field": "identifier"},
            {"header": "Área", "field": "fixed", "value": "Segurança"},
            {"header": "Criticidade", "field": "severity"},
            {"header": "UUID", "field": "uuid"},
            {"header": "RV", "field": "empty"},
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
