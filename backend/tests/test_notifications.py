"""In-app notifications of important status changes (services/notifications.py)."""

from conftest import defense_client, make_user, new_report, record_rvs, report_vuln, saved_vuln, tag


def inbox(c) -> dict:
    r = c.get("/notifications", params={"limit": 100})
    assert r.status_code == 200, r.text
    return r.json()


def about(c, entity_id) -> list[dict]:
    """The user's notifications about one record, newest first."""
    return [n for n in inbox(c)["items"] if n["entity_id"] == entity_id]


def kinds(c, entity_id) -> list[str]:
    return [n["kind"] for n in about(c, entity_id)]


def test_the_red_team_hears_what_happens_to_its_vulns_and_never_about_its_own_actions(writer, writer2):
    v = saved_vuln(writer, operator_ids=[writer.user["id"], writer2.user["id"]])
    assert writer.post(f"/vulnerabilities/{v['id']}/send").status_code == 200
    assert kinds(writer2, v["id"]) == ["vuln.sent"]              # a colleague sent it
    assert kinds(writer, v["id"]) == []                          # not told about its own action

    rvs = f"RVS-pytest-{tag()}"
    assert record_rvs(v["id"], rvs).status_code == 200            # the defense team accepts, then records the RVS ID
    mine = about(writer, v["id"])
    assert [n["kind"] for n in mine] == ["vuln.rvs_recorded", "vuln.accepted"]
    assert mine[0]["params"]["rvs_id"] == rvs and mine[0]["params"]["internal_id"] == v["internal_id"]
    assert mine[0]["read_at"] is None

    team = defense_client()
    assert team.post(f"/defense/vulnerabilities/{v['id']}/transition", {"to": "retesting"}).status_code == 200
    assert kinds(writer, v["id"])[0] == "vuln.retest_requested"
    assert kinds(writer2, v["id"])[0] == "vuln.retest_requested"

    assert writer.post(f"/vulnerabilities/{v['id']}/transition", {"to": "fixing"}).status_code == 200   # retest failed
    assert kinds(writer2, v["id"])[0] == "vuln.retest_failed"
    assert kinds(team, v["id"])[0] == "vuln.retest_failed"            # the team that asked hears the outcome
    assert "actor" not in about(team, v["id"])[0]["params"]          # but no red team names


def test_the_defense_team_hears_about_new_vulns_and_the_red_team_about_risk(writer, writer2):
    v = saved_vuln(writer, operator_ids=[writer2.user["id"]])
    writer.post(f"/vulnerabilities/{v['id']}/send")
    team = defense_client()
    new = about(team, v["id"])
    assert [n["kind"] for n in new] == ["defense.new_vulns"] and new[0]["params"]["count"] == 1

    r = team.post(f"/defense/vulnerabilities/{v['id']}/risk-accept", {"reason": "sistema será desativado"})
    assert r.status_code == 200, r.text
    note = about(writer2, v["id"])[0]
    assert note["kind"] == "vuln.risk_accepted" and note["params"]["reason"] == "sistema será desativado"
    assert team.post(f"/defense/vulnerabilities/{v['id']}/risk-undo").status_code == 200
    assert kinds(writer, v["id"])[0] == "vuln.risk_undone"


def test_a_report_tells_its_people_it_was_sent_and_when_it_is_completed(writer, writer2):
    rep = new_report(writer, operator_ids=[writer2.user["id"]])
    one = report_vuln(writer, rep["id"], identifier=f"pytest-{tag()}")
    assert writer.post(f"/reports/{rep['id']}/send").status_code == 200
    sent = about(writer2, rep["id"])
    assert [n["kind"] for n in sent] == ["report.sent"] and sent[0]["params"]["count"] == 1
    assert kinds(writer2, one["id"]) == []                             # one notice for the report, not one per vuln
    assert "defense.new_vulns" in kinds(defense_client(), rep["id"])

    team = defense_client()
    assert team.post(f"/defense/vulnerabilities/{one['id']}/risk-accept", {"reason": "aceito pelo negócio"}).status_code == 200
    assert kinds(writer2, rep["id"])[0] == "report.completed"          # its last open vuln was closed


def test_an_admin_correction_is_announced(admin, writer, writer2):
    v = saved_vuln(writer, operator_ids=[writer2.user["id"]])
    writer.post(f"/vulnerabilities/{v['id']}/send")
    record_rvs(v["id"])
    r = admin.post(f"/vulnerabilities/{v['id']}/correction", {"to": "sent", "reason": "RVS na vulnerabilidade errada"})
    assert r.status_code == 200, r.text
    note = about(writer2, v["id"])[0]
    assert note["kind"] == "vuln.corrected" and note["params"]["from"] == "fixing" and note["params"]["to"] == "sent"
    assert kinds(defense_client(), v["id"])[0] == "vuln.corrected"     # it is back in the team's hands


def test_reading_marks_and_counts_and_only_ones_own(writer, writer2):
    v = saved_vuln(writer, operator_ids=[writer2.user["id"]])
    writer.post(f"/vulnerabilities/{v['id']}/send")
    before = writer2.get("/notifications/unread-count").json()["unread"]
    assert before >= 1
    note = about(writer2, v["id"])[0]
    assert writer.post("/notifications/read", {"ids": [note["id"]]}).json()["unread"] >= 0   # someone else's: no effect
    assert about(writer2, v["id"])[0]["read_at"] is None
    left = writer2.post("/notifications/read", {"ids": [note["id"]]}).json()["unread"]
    assert left == before - 1 and about(writer2, v["id"])[0]["read_at"]
    assert writer2.post("/notifications/read", {"all": True}).json()["unread"] == 0


def test_every_role_has_a_notifications_list(reader):
    assert defense_client().get("/notifications").status_code == 200
    assert reader.get("/notifications/unread-count").status_code == 200


def test_a_notice_about_a_deleted_record_is_dropped(writer, writer2):
    from sqlalchemy import text

    from app.db import SessionLocal

    v = saved_vuln(writer, operator_ids=[writer2.user["id"]])
    writer.post(f"/vulnerabilities/{v['id']}/send")
    before = writer2.get("/notifications/unread-count").json()["unread"]
    assert kinds(writer2, v["id"]) == ["vuln.sent"]
    with SessionLocal() as s:                      # gone, as the dev reset or a cleanup leaves it
        s.execute(text("UPDATE vulnerabilities SET deleted_at = now() WHERE id = :i"), {"i": v["id"]})
        s.commit()
    assert writer2.get("/notifications/unread-count").json()["unread"] == before - 1
    assert kinds(writer2, v["id"]) == []           # never a link to a page that says "not found"


def test_a_notice_the_reader_can_no_longer_open_is_dropped(admin, writer):
    follower = make_user(admin, "read_restricted")
    v = saved_vuln(writer, viewer_ids=[follower.user["id"]])
    writer.post(f"/vulnerabilities/{v['id']}/send")
    assert kinds(follower, v["id"]) == ["vuln.sent"]
    current = writer.get(f"/vulnerabilities/{v['id']}").json()
    r = writer.patch(f"/vulnerabilities/{v['id']}", {"version": current["version"], "viewer_ids": []})
    assert r.status_code == 200, r.text
    assert kinds(follower, v["id"]) == []          # no longer shared with them: the link would be a 404
