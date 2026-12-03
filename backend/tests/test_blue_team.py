"""The Blue Team role (D17): sees sent vulns only, accepts them, records the RV ID."""

import pytest

from tests.conftest import (
    make_user,
    new_report,
    new_vuln,
    png_bytes,
    report_vuln,
    saved_vuln,
    send_report,
    send_vuln,
    tag,
    upload,
)
from tests.test_dispatch import build_report


@pytest.fixture(scope="module")
def blue_team(admin):
    return make_user(admin, "blue_team")


def sent_vuln(c, **fields) -> dict:
    v = saved_vuln(c, **fields)
    r = send_vuln(v['id'])
    assert r.status_code == 200, r.text
    return r.json()


def test_sees_only_sent_vulns(writer, blue_team):
    draft, ready, sent = new_vuln(writer), saved_vuln(writer), sent_vuln(writer)
    ids = {v["id"] for v in blue_team.get("/blue-team/vulnerabilities").json()}
    assert sent["id"] in ids
    assert draft["id"] not in ids and ready["id"] not in ids
    for v in (draft, ready):
        assert blue_team.get(f"/blue-team/vulnerabilities/{v['id']}").status_code == 404


def test_vulns_of_a_draft_report_stay_hidden(writer, blue_team):
    rep = new_report(writer)
    v = report_vuln(writer, rep["id"])
    assert blue_team.get(f"/blue-team/vulnerabilities/{v['id']}").status_code == 404


def test_detail_leaves_out_red_team_internals(writer, blue_team):
    v = sent_vuln(writer, internal_notes="só para o red team")
    body = blue_team.get(f"/blue-team/vulnerabilities/{v['id']}").json()
    assert body["identifier"] == v["identifier"] and body["mitigation"] == "m"
    for hidden in ("internal_notes", "operators", "viewers", "created_by", "version"):
        assert hidden not in body


def test_reaches_nothing_of_the_red_team(writer, blue_team):
    v = sent_vuln(writer)
    for path in ("/vulnerabilities", f"/vulnerabilities/{v['id']}", "/reports",
                 "/report-templates", "/users", f"/vulnerabilities/{v['id']}/attachments"):
        assert blue_team.get(path).status_code == 403, path
    assert blue_team.post(f"/vulnerabilities/{v['id']}/transition", {"to": "retesting"}).status_code == 403
    assert blue_team.post("/vulnerabilities", {"identifier": "pytest-x"}).status_code == 403
    assert blue_team.get("/auth/me").status_code == 200


def test_red_team_cannot_use_blue_team_routes(writer):
    assert writer.get("/blue-team/vulnerabilities").status_code == 403


def test_accept_then_rv(writer, blue_team):
    v = sent_vuln(writer)
    path = f"/blue-team/vulnerabilities/{v['id']}"
    r = blue_team.post(f"{path}/rv", {"rv_id": "RV-early"})
    assert r.status_code == 409  # accept first

    r = blue_team.post(f"{path}/accept")
    assert r.status_code == 200, r.text
    assert r.json()["accepted_at"] and r.json()["accepter"]["username"] == blue_team.user["username"]
    assert blue_team.post(f"{path}/accept").status_code == 409

    rv = f"RV-pytest-{tag()}"
    r = blue_team.post(f"{path}/rv", {"rv_id": rv})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "fixing" and r.json()["rv_id"] == rv
    assert blue_team.post(f"{path}/rv", {"rv_id": "again"}).status_code == 409

    # The red team sees who accepted it.
    mine = writer.get(f"/vulnerabilities/{v['id']}").json()
    assert mine["accepted_at"] and mine["accepter"]["username"] == blue_team.user["username"]
    # Still on the Blue Team list as it moves on.
    assert blue_team.get(path).json()["status"] == "fixing"


def test_accept_and_rv_are_audited(admin, writer, blue_team):
    v = sent_vuln(writer)
    blue_team.post(f"/blue-team/vulnerabilities/{v['id']}/accept")
    blue_team.post(f"/blue-team/vulnerabilities/{v['id']}/rv", {"rv_id": f"RV-{tag()}"})
    rows = admin.get("/audit-logs", params={"entity_type": "vulnerability", "page_size": 200}).json()["items"]
    mine = [r for r in rows if r["entity_id"] == v["id"] and r["actor"] == blue_team.user["username"]]
    assert {r["action"] for r in mine} >= {"accept", "status_change"}


def test_attachments_of_a_sent_vuln(writer, blue_team):
    v = saved_vuln(writer)
    att = upload(writer, f"/vulnerabilities/{v['id']}/attachments", "e.png", png_bytes()).json()
    assert blue_team.get(f"/blue-team/attachments/{att['id']}/content").status_code == 404  # not sent yet
    send_vuln(v['id'])
    listed = blue_team.get(f"/blue-team/vulnerabilities/{v['id']}/attachments").json()
    assert [a["id"] for a in listed] == [att["id"]]
    r = blue_team.get(f"/blue-team/attachments/{att['id']}/content")
    assert r.status_code == 200 and r.content == png_bytes()


def test_cannot_be_operator_or_viewer(writer, blue_team):
    r = writer.post("/vulnerabilities", {"identifier": f"pytest-{tag()}", "operator_ids": [blue_team.user["id"]]})
    assert r.status_code == 422
    r = writer.post("/vulnerabilities", {"identifier": f"pytest-{tag()}", "viewer_ids": [blue_team.user["id"]]})
    assert r.status_code == 422


def test_correction_before_sent_clears_acceptance(admin, writer, blue_team):
    v = sent_vuln(writer)
    blue_team.post(f"/blue-team/vulnerabilities/{v['id']}/accept")
    r = admin.post(f"/vulnerabilities/{v['id']}/correction", {"to": "ready", "reason": "sent too early"})
    assert r.status_code == 200, r.text
    assert r.json()["accepted_at"] is None
    assert blue_team.get(f"/blue-team/vulnerabilities/{v['id']}").status_code == 404


def test_admin_sees_blue_team_scope(admin, blue_team):
    assert admin.get(f"/users/{blue_team.user['id']}/access").json()["scope"] == "sent"


def test_risk_accepted_instead_of_fixing(writer, blue_team):
    v = sent_vuln(writer)
    path = f"/blue-team/vulnerabilities/{v['id']}"
    assert blue_team.post(f"{path}/risk-accept", {"reason": "no"}).status_code == 422  # a real reason
    r = blue_team.post(f"{path}/risk-accept", {"reason": "Sistema será desativado em dezembro"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["status"] == "risk_accepted" and body["risk_accepted_at"]
    assert body["risk_accepter"]["username"] == blue_team.user["username"]
    # A closed decision: no accepting, no RV, no second decision.
    assert blue_team.post(f"{path}/accept").status_code == 409
    assert blue_team.post(f"{path}/rv", {"rv_id": "X"}).status_code == 409
    assert blue_team.post(f"{path}/risk-accept", {"reason": "outra vez"}).status_code == 409
    # The red team sees the decision and its reason; nothing to retest.
    mine = writer.get(f"/vulnerabilities/{v['id']}").json()
    assert mine["status"] == "risk_accepted" and mine["risk_reason"].startswith("Sistema")
    assert writer.post(f"/vulnerabilities/{v['id']}/transition", {"to": "retesting"}).status_code == 409


def test_risk_on_an_accepted_vuln(writer, blue_team):
    v = sent_vuln(writer)
    blue_team.post(f"/blue-team/vulnerabilities/{v['id']}/accept")
    r = blue_team.post(f"/blue-team/vulnerabilities/{v['id']}/risk-accept", {"reason": "Custo maior que o risco"})
    assert r.status_code == 200 and r.json()["status"] == "risk_accepted"


def test_correction_undoes_the_risk_decision(admin, writer, blue_team):
    v = sent_vuln(writer)
    blue_team.post(f"/blue-team/vulnerabilities/{v['id']}/risk-accept", {"reason": "Decisão revista depois"})
    r = admin.post(f"/vulnerabilities/{v['id']}/correction", {"to": "sent", "reason": "decisão revista"})
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "sent"
    assert r.json()["risk_accepted_at"] is None and r.json()["risk_reason"] is None


def test_a_report_with_fixed_and_risk_accepted_vulns_is_closed(writer, blue_team):
    rid, a, b, _ = build_report(writer)
    assert send_report(writer, rid).status_code == 200
    blue_team.post(f"/blue-team/vulnerabilities/{a['id']}/risk-accept", {"reason": "Ambiente descontinuado"})
    blue_team.post(f"/blue-team/vulnerabilities/{b['id']}/accept")
    blue_team.post(f"/blue-team/vulnerabilities/{b['id']}/rv", {"rv_id": f"RV-{tag()}"})
    writer.post(f"/vulnerabilities/{b['id']}/transition", {"to": "retesting"})
    writer.post(f"/vulnerabilities/{b['id']}/transition", {"to": "fixed"})
    r = writer.get(f"/reports/{rid}").json()
    assert (r["vuln_count"], r["fixed_count"], r["closed_count"]) == (2, 1, 2)


def test_undo_risk_returns_the_vuln_to_its_queue(writer, blue_team):
    fresh, taken = sent_vuln(writer), sent_vuln(writer)
    blue_team.post(f"/blue-team/vulnerabilities/{taken['id']}/accept")
    for v in (fresh, taken):
        blue_team.post(f"/blue-team/vulnerabilities/{v['id']}/risk-accept", {"reason": "Revisão posterior"})
    assert blue_team.post(f"/blue-team/vulnerabilities/{fresh['id']}/accept").status_code == 409

    r = blue_team.post(f"/blue-team/vulnerabilities/{fresh['id']}/risk-undo")
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "sent" and r.json()["accepted_at"] is None   # back in Novas
    assert r.json()["risk_reason"] is None and r.json()["risk_accepted_at"] is None
    r = blue_team.post(f"/blue-team/vulnerabilities/{taken['id']}/risk-undo")
    # Accepted before: still back to Novas, out of its lote, to be accepted again.
    assert r.json()["status"] == "sent" and r.json()["accepted_at"] is None and r.json()["rv_group_id"] is None
    assert blue_team.post(f"/blue-team/vulnerabilities/{taken['id']}/risk-undo").status_code == 409
    assert blue_team.post(f"/blue-team/vulnerabilities/{taken['id']}/accept").status_code == 200


def test_each_rv_id_belongs_to_one_vuln(writer, blue_team):
    first, second = sent_vuln(writer), sent_vuln(writer)
    rv = f"RV-{tag()}"
    for v in (first, second):
        blue_team.post(f"/blue-team/vulnerabilities/{v['id']}/accept")
    assert blue_team.post(f"/blue-team/vulnerabilities/{first['id']}/rv", {"rv_id": rv}).status_code == 200
    for taken in (rv, f"  {rv.lower()} "):                          # case and spaces don't make it new
        r = blue_team.post(f"/blue-team/vulnerabilities/{second['id']}/rv", {"rv_id": taken})
        assert r.status_code == 409 and "already used" in r.json()["detail"], r.text
    assert blue_team.get(f"/blue-team/vulnerabilities/{second['id']}").json()["status"] == "sent"


def test_a_removed_rv_id_can_be_used_again(admin, writer, blue_team):
    v, other = sent_vuln(writer), sent_vuln(writer)
    rv = f"RV-{tag()}"
    for x in (v, other):
        blue_team.post(f"/blue-team/vulnerabilities/{x['id']}/accept")
    blue_team.post(f"/blue-team/vulnerabilities/{v['id']}/rv", {"rv_id": rv})
    admin.post(f"/vulnerabilities/{v['id']}/correction", {"to": "sent", "reason": "RV errado"})
    assert blue_team.post(f"/blue-team/vulnerabilities/{other['id']}/rv", {"rv_id": rv}).status_code == 200


def test_the_team_asks_for_the_retest_or_closes_without_one(admin, writer, blue_team):
    from tests.conftest import fixing_vuln

    retest, direct = fixing_vuln(writer), fixing_vuln(writer)
    move = lambda v, to: blue_team.post(f"/blue-team/vulnerabilities/{v['id']}/transition", {"to": to})  # noqa: E731

    r = move(retest, "retesting")
    assert r.status_code == 200 and r.json()["status"] == "retesting" and r.json()["retesting_at"]
    # The retest's outcome is the red team's.
    assert move(retest, "fixed").status_code == 409
    assert move(retest, "fixing").status_code == 422
    assert writer.post(f"/vulnerabilities/{retest['id']}/transition", {"to": "fixed"}).status_code == 200

    r = move(direct, "fixed")
    assert r.status_code == 200 and r.json()["status"] == "fixed"
    assert r.json()["fixed_at"] and r.json()["retesting_at"] is None
    rows = admin.get("/audit-logs", params={"action": "status_change", "page_size": 200}).json()["items"]
    mine = [x for x in rows if x["entity_id"] == direct["id"] and x["actor"] == blue_team.user["username"]]
    assert mine and mine[0]["detail"]["retest"] == "skipped"


def test_only_a_vuln_being_fixed_can_move_on(writer, blue_team):
    v = sent_vuln(writer)
    assert blue_team.post(f"/blue-team/vulnerabilities/{v['id']}/transition", {"to": "retesting"}).status_code == 409
