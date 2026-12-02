"""In-app notifications are to-dos (services/notifications.py): created when a status change
leaves an action to someone, resolved by themselves when that action is taken."""

import httpx
import pytest
from conftest import (
    BASE_URL,
    blue_team_client,
    make_user,
    new_report,
    record_rv,
    report_vuln,
    saved_vuln,
    send_report,
    send_vuln,
    tag,
)


def inbox(c) -> dict:
    r = c.get("/notifications", params={"limit": 100})
    assert r.status_code == 200, r.text
    return r.json()


def about(c, entity_id) -> list[dict]:
    """The user's notices about one record, pending first, then newest first."""
    return [n for n in inbox(c)["items"] if n["entity_id"] == entity_id]


def pending(c, entity_id) -> list[str]:
    return [n["kind"] for n in about(c, entity_id) if n["resolved_at"] is None]


def done(c, entity_id) -> list[str]:
    return [n["kind"] for n in about(c, entity_id) if n["resolved_at"] is not None]


def unread(c) -> int:
    return c.get("/notifications/unread-count").json()["unread"]


@pytest.fixture(scope="module")
def tool(admin):
    """An integration (API key) that creates findings, as a scanner would."""
    r = admin.post("/api-keys", {"label": f"pytest-{tag()}", "scopes": ["vulns:write"]})
    assert r.status_code == 201, r.text
    key = r.json()["plaintext"]

    def call(method, path, **kw):
        return httpx.request(method, f"{BASE_URL}/v1{path}", headers={"X-API-Key": key}, timeout=60, **kw)
    return call


def sent(c, **fields) -> dict:
    v = saved_vuln(c, **fields)
    assert send_vuln(v['id']).status_code == 200
    return v


def test_a_retest_is_asked_of_the_operators_and_done_when_someone_retests(writer, writer2):
    v = sent(writer, operator_ids=[writer.user["id"], writer2.user["id"]])
    record_rv(v["id"])
    assert pending(writer, v["id"]) == [] and pending(writer2, v["id"]) == []      # news is not a to-do
    team = blue_team_client()
    assert team.post(f"/blue-team/vulnerabilities/{v['id']}/transition", {"to": "retesting"}).status_code == 200
    assert pending(writer, v["id"]) == ["vuln.retest_requested"]
    assert pending(writer2, v["id"]) == ["vuln.retest_requested"]
    before = unread(writer2)

    assert writer.post(f"/vulnerabilities/{v['id']}/transition", {"to": "fixed"}).status_code == 200
    assert pending(writer2, v["id"]) == [] and done(writer2, v["id"]) == ["vuln.retest_requested"]
    assert unread(writer2) == before - 1                       # done counts no more, even unread
    assert about(writer2, v["id"])[0]["read_at"]


def test_nobody_gets_a_to_do_for_what_they_just_did(writer, writer2):
    v = sent(writer, operator_ids=[writer.user["id"], writer2.user["id"]])
    record_rv(v["id"])
    assert writer.post(f"/vulnerabilities/{v['id']}/transition", {"to": "retesting"}).status_code == 200
    assert pending(writer, v["id"]) == []                       # asked for it, and will do it
    assert pending(writer2, v["id"]) == ["vuln.retest_requested"]


def test_the_blue_team_team_must_decide_on_new_vulns_and_redo_failed_fixes(writer):
    team = blue_team_client()
    v = sent(writer)
    new = about(team, v["id"])
    assert [n["kind"] for n in new] == ["blue_team.new_vulns"] and new[0]["params"]["internal_id"] == v["internal_id"]
    assert "actor" not in new[0]["params"]                      # no red team names
    assert team.post(f"/blue-team/vulnerabilities/{v['id']}/accept").status_code == 200
    assert pending(team, v["id"]) == []                         # decided

    team.post(f"/blue-team/vulnerabilities/{v['id']}/rv", {"rv_id": f"RV-pytest-{tag()}"})
    team.post(f"/blue-team/vulnerabilities/{v['id']}/transition", {"to": "retesting"})
    assert writer.post(f"/vulnerabilities/{v['id']}/transition", {"to": "fixing"}).status_code == 200
    assert pending(team, v["id"]) == ["vuln.retest_failed"]     # it has to be fixed again
    team.post(f"/blue-team/vulnerabilities/{v['id']}/transition", {"to": "retesting"})
    assert pending(team, v["id"]) == []


def test_a_report_brings_one_to_do_that_ends_when_all_its_vulns_are_decided(writer):
    team = blue_team_client()
    rep = new_report(writer)
    a = report_vuln(writer, rep["id"], identifier=f"pytest-{tag()}")
    b = report_vuln(writer, rep["id"], identifier=f"pytest-{tag()}")
    assert send_report(writer, rep['id']).status_code == 200
    note = about(team, rep["id"])
    assert [n["kind"] for n in note] == ["blue_team.new_vulns"] and note[0]["params"]["count"] == 2
    assert pending(team, a["id"]) == []                         # one notice for the report, not one per vuln
    team.post(f"/blue-team/vulnerabilities/{a['id']}/accept")
    assert pending(team, rep["id"]) == ["blue_team.new_vulns"]    # b is still undecided
    team.post(f"/blue-team/vulnerabilities/{b['id']}/risk-accept", {"reason": "aceito pelo negócio"})
    assert pending(team, rep["id"]) == []


def test_undoing_an_accepted_risk_asks_the_rest_of_the_team_to_decide_again(admin, writer):
    one, other = blue_team_client(), make_user(admin, "blue_team")
    v = sent(writer)
    one.post(f"/blue-team/vulnerabilities/{v['id']}/risk-accept", {"reason": "sistema será desativado"})
    assert one.post(f"/blue-team/vulnerabilities/{v['id']}/risk-undo").status_code == 200
    assert pending(other, v["id"]) == ["vuln.risk_undone"]
    assert "vuln.risk_undone" not in pending(one, v["id"])       # the one who undid it knows
    other.post(f"/blue-team/vulnerabilities/{v['id']}/accept")
    assert pending(other, v["id"]) == []


def test_what_a_tool_creates_must_be_reviewed_and_sent(tool, admin, writer2):
    ops = [writer2.user["username"]]
    draft = tool("POST", "/vulnerabilities", json={"identifier": f"pytest-{tag()}", "operators": ops}).json()
    note = about(writer2, draft["id"])
    assert [n["kind"] for n in note] == ["vuln.to_complete"] and note[0]["params"]["actor"].startswith("api:")
    full = {"description": "d", "finding_detail": "f"}
    writer2.patch(f"/vulnerabilities/{draft['id']}", {"version": 1, **full})
    assert writer2.post(f"/vulnerabilities/{draft['id']}/complete").status_code == 200
    assert pending(writer2, draft["id"]) == []
    assert pending(admin, draft["id"]) == ["vuln.to_send"]           # completed: an admin sends it

    ready = tool("POST", "/vulnerabilities", json={"identifier": f"pytest-{tag()}", "operators": ops,
                                                   "status": "ready", **full}).json()
    assert pending(writer2, ready["id"]) == []                       # sending is not theirs
    assert pending(admin, ready["id"]) == ["vuln.to_send"]
    assert send_vuln(ready["id"]).status_code == 200
    assert pending(admin, ready["id"]) == []


def test_a_tool_run_is_one_to_do_that_ends_when_the_batch_is_dealt_with(tool, writer2):
    batch = tool("POST", "/batches").json()["batch_id"]
    full = {"description": "d", "finding_detail": "f", "status": "ready", "operators": [writer2.user["username"]]}
    ids = [tool("POST", "/vulnerabilities", json={"identifier": f"pytest-{tag()}", "batch_id": batch, **full}).json()["id"]
           for _ in range(3)]
    notes = [n for n in inbox(writer2)["items"] if n["kind"] == "batch.review" and n["params"]["batch"] == batch]
    assert len(notes) == 1 and notes[0]["params"]["count"] == 3 and notes[0]["entity_type"] == "batch"
    for vid in ids:
        assert send_vuln(vid).status_code == 200
    notes = [n for n in inbox(writer2)["items"] if n["kind"] == "batch.review" and n["params"]["batch"] == batch]
    assert notes[0]["resolved_at"]


def test_a_correction_goes_to_whoever_has_to_act_next(admin, writer, writer2):
    team = blue_team_client()
    v = sent(writer, operator_ids=[writer2.user["id"]])
    record_rv(v["id"])
    r = admin.post(f"/vulnerabilities/{v['id']}/correction", {"to": "sent", "reason": "RV na vulnerabilidade errada"})
    assert r.status_code == 200, r.text
    assert pending(team, v["id"]) == ["vuln.corrected"]          # record the right RV ID
    assert pending(writer2, v["id"]) == []
    other_admin = make_user(admin, "admin")
    r = admin.post(f"/vulnerabilities/{v['id']}/correction", {"to": "ready", "reason": "enviada por engano"})
    assert r.status_code == 200, r.text
    note = about(other_admin, v["id"])[0]                        # what is left is sending: an admin's
    assert note["kind"] == "vuln.corrected" and note["params"]["to"] == "ready" and note["resolved_at"] is None
    assert pending(team, v["id"]) == []                          # no longer the team's
    assert pending(writer2, v["id"]) == []
    assert pending(admin, v["id"]) == []                         # not for what they just did


def test_a_failed_email_is_one_counting_notice_for_the_admins_until_email_works_again(admin):
    """Not about a report or a vuln: any email the dispatcher fails to deliver. The report's
    own failed-send notice is gone; the report page shows that it is frozen."""
    from fastapi import HTTPException
    from sqlalchemy import select, text
    from test_dispatch import FlakyTransport

    from app import dispatcher
    from app.db import SessionLocal
    from app.models.notification import Notification
    from app.models.user import User
    from app.schemas.report import ReportCreate
    from app.schemas.vulnerability import VulnCreate
    from app.services import report as report_svc
    from app.services import report_dispatch

    flaky = FlakyTransport()
    original, dispatcher.transport = dispatcher.transport, flaky
    try:
        with SessionLocal() as s:
            me = s.scalar(select(User).where(User.username == "admin"))
            rid = report_svc.create(s, ReportCreate(name=f"pytest-fail-{tag()}"), me, None).id
            report_svc.create_vuln(s, rid, VulnCreate(identifier=f"pytest-{tag()}", description="d"), me, None)
            s.execute(text("UPDATE vulnerabilities SET status = 'ready' WHERE report_id = :r"), {"r": rid})   # completed
            s.commit()
            for _ in range(2):
                with pytest.raises(HTTPException):
                    report_dispatch.send(s, rid, me, None)
            assert s.scalar(select(Notification).where(Notification.entity_id == rid)) is None
    finally:
        dispatcher.transport = original

    def email_notices():
        return [n for n in inbox(admin)["items"] if n["kind"] == "email.failed"]
    open_ = [n for n in email_notices() if n["resolved_at"] is None]
    assert len(open_) == 1 and open_[0]["entity_type"] == "email"           # one line,
    assert open_[0]["params"]["count"] >= 2 and "SMTP" in open_[0]["params"]["reason"]   # counting

    flaky.fail = False
    original, dispatcher.transport = dispatcher.transport, flaky
    try:
        with SessionLocal() as s:
            me = s.scalar(select(User).where(User.username == "admin"))
            report_dispatch.send(s, rid, me, None)                            # email works again
    finally:
        dispatcher.transport = original
    assert all(n["resolved_at"] for n in email_notices())


def test_a_notice_about_a_deleted_or_unreachable_record_is_dropped(admin, writer):
    from sqlalchemy import text

    from app.db import SessionLocal

    restricted = make_user(admin, "write_restricted")
    v = sent(writer, operator_ids=[restricted.user["id"]])
    record_rv(v["id"])
    blue_team_client().post(f"/blue-team/vulnerabilities/{v['id']}/transition", {"to": "retesting"})
    assert pending(restricted, v["id"]) == ["vuln.retest_requested"]
    current = writer.get(f"/vulnerabilities/{v['id']}").json()
    assert writer.patch(f"/vulnerabilities/{v['id']}", {"version": current["version"], "operator_ids": []}).status_code == 200
    assert about(restricted, v["id"]) == []                      # no longer theirs: the link would be a 404

    w = sent(writer)
    assert pending(blue_team_client(), w["id"]) == ["blue_team.new_vulns"]
    with SessionLocal() as s:                                    # gone, as a cleanup leaves it
        s.execute(text("UPDATE vulnerabilities SET deleted_at = now() WHERE id = :i"), {"i": w["id"]})
        s.commit()
    assert about(blue_team_client(), w["id"]) == []


def test_reading_marks_only_ones_own(tool, writer, writer2):
    draft = tool("POST", "/vulnerabilities", json={"identifier": f"pytest-{tag()}", "operators": [writer2.user["username"]]}).json()
    note = about(writer2, draft["id"])[0]
    before = unread(writer2)
    writer.post("/notifications/read", {"ids": [note["id"]]})          # someone else's: no effect
    assert about(writer2, draft["id"])[0]["read_at"] is None
    assert writer2.post("/notifications/read", {"ids": [note["id"]]}).json()["unread"] == before - 1
    assert about(writer2, draft["id"])[0]["resolved_at"] is None       # read, but still to do
    assert writer2.post("/notifications/read", {"all": True}).json()["unread"] == 0


def test_every_role_has_a_notifications_list(reader):
    assert blue_team_client().get("/notifications").status_code == 200
    assert reader.get("/notifications/unread-count").status_code == 200
