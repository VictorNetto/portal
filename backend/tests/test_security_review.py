"""Rules found in a security review."""

import httpx

from tests.conftest import BASE_URL, make_user, tag


def test_a_deactivated_admins_api_keys_stop_working(admin):
    other = make_user(admin, "admin")
    r = other.post("/api-keys", {"label": f"pytest-{tag()}", "scopes": ["vulns:read"]})
    assert r.status_code == 201, r.text
    key = r.json()["plaintext"]
    call = lambda: httpx.get(f"{BASE_URL}/v1/vulnerabilities", headers={"X-API-Key": key}, timeout=30)  # noqa: E731
    assert call().status_code == 200
    assert admin.patch(f"/users/{other.user['id']}", {"is_active": False}).status_code == 200
    assert call().status_code == 401
    assert admin.patch(f"/users/{other.user['id']}", {"is_active": True}).status_code == 200
    assert call().status_code == 200
