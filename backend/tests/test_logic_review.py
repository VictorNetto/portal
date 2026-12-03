"""Rules found in a logic review: a vuln of a sent report stands alone, corrections never invent a
Blue Team decision, and to-dos follow a vuln in and out of a report."""

from tests.conftest import (
    admin_client,
    blue_team_client,
    new_report,
    report_vuln,
    saved_vuln,
    send_report,
    tag,
)


def open_notices(c, vuln_id, kind):
    items = c.get("/notifications", params={"limit": 100}).json()["items"]
    return [n for n in items if n["entity_id"] == vuln_id and n["kind"] == kind and not n["resolved_at"]]


def test_a_vuln_of_a_sent_report_corrected_to_ready_can_be_sent_alone(writer):
    admin, bt = admin_client(), blue_team_client()   # the team exists before the send
    rid = new_report(writer)["id"]
    v = report_vuln(writer, rid)
    assert send_report(writer, rid).status_code == 200
    r = admin.post(f"/vulnerabilities/{v['id']}/correction", {"to": "ready", "reason": "enviada cedo demais"})
    assert r.status_code == 200, r.text
    # Not "inside a report" any more: it can be edited, corrected and sent on its own.
    assert writer.patch(f"/vulnerabilities/{v['id']}", {"version": r.json()["version"], "mitigation": "nova"}).status_code == 200
    r = admin.post(f"/vulnerabilities/{v['id']}/send")
    assert r.status_code == 200 and r.json()["status"] == "sent", r.text
    # The Blue Team is told, as for any vuln sent alone.
    assert open_notices(bt, v["id"], "blue_team.new_vulns")


def test_a_correction_never_lands_in_risk_accepted(writer):
    from tests.conftest import fixing_vuln

    v = fixing_vuln(writer)
    r = admin_client().post(f"/vulnerabilities/{v['id']}/correction", {"to": "risk_accepted", "reason": "teste de regra"})
    assert r.status_code == 422


def test_to_dos_follow_a_ready_vuln_into_and_out_of_a_report(writer):
    admin = admin_client()
    v = saved_vuln(writer, identifier=f"pytest-link-{tag()}")
    assert open_notices(admin, v["id"], "vuln.to_send")              # ready: an admin sends it
    rid = new_report(writer)["id"]
    assert writer.post(f"/reports/{rid}/vulnerabilities/link", {"ids": [v["id"]]}).status_code == 200
    assert not open_notices(admin, v["id"], "vuln.to_send")          # now it goes with the report
    assert writer.post(f"/reports/{rid}/vulnerabilities/{v['id']}/unlink").status_code == 200
    assert open_notices(admin, v["id"], "vuln.to_send")              # standalone and ready again


def test_deleting_a_vuln_closes_its_to_dos(writer):
    admin = admin_client()
    v = saved_vuln(writer)
    assert open_notices(admin, v["id"], "vuln.to_send")
    assert admin.delete(f"/vulnerabilities/{v['id']}").status_code == 204
    assert not open_notices(admin, v["id"], "vuln.to_send")


def test_a_sent_vuln_is_never_deleted(writer):
    from tests.conftest import fixing_vuln, send_vuln

    admin = admin_client()
    sent = saved_vuln(writer)
    assert send_vuln(sent["id"]).status_code == 200
    for v in (sent, fixing_vuln(writer)):
        r = admin.delete(f"/vulnerabilities/{v['id']}")
        assert r.status_code == 409 and "already sent" in r.json()["detail"]
    assert admin.delete(f"/vulnerabilities/{saved_vuln(writer)['id']}").status_code == 204   # ready: still fine


def test_becoming_blue_team_or_dashboard_leaves_every_record(admin, writer):
    from tests.conftest import make_user, new_vuln

    for role in ("blue_team", "dashboard"):
        person = make_user(admin, "write_all")
        uid = person.user["id"]
        v = new_vuln(writer, operator_ids=[uid], viewer_ids=[uid])
        rep = new_report(writer, operator_ids=[uid])
        assert admin.patch(f"/users/{uid}", {"role": role}).status_code == 200
        assert uid not in [o["id"] for o in writer.get(f"/vulnerabilities/{v['id']}").json()["operators"]]
        assert uid not in [o["id"] for o in writer.get(f"/vulnerabilities/{v['id']}").json()["viewers"]]
        assert uid not in [o["id"] for o in writer.get(f"/reports/{rep['id']}").json()["operators"]]
        # And they can't be put back.
        r = writer.post("/vulnerabilities", {"identifier": f"pytest-{tag()}", "operator_ids": [uid]})
        assert r.status_code == 422
