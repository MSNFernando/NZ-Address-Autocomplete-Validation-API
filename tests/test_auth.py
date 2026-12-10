import psycopg

from conftest import ADMIN, ORIGIN, admin_headers, sha256


def test_keys_are_shown_once_and_stored_only_as_hashes(client, make_key, dsn):
    made = make_key(mode="test", email="Hash@Example.nz")
    assert made["key"].startswith("nza_test_") and len(made["key"]) > 40
    with psycopg.connect(dsn) as conn:
        cols = [r[0] for r in conn.execute("SELECT column_name FROM information_schema.columns WHERE table_name = 'api_keys'")]
        assert "key" not in cols
        h, prefix = conn.execute("SELECT key_hash, key_prefix FROM api_keys WHERE id = %s", (made["id"],)).fetchone()
    assert h == sha256(made["key"]) and made["key"].startswith(prefix) and len(prefix) < 20
    listed = client.get("/api/admin/keys", params={"email": "hash@example.nz"}, headers=admin_headers()).json()["data"]
    assert len(listed) == 1 and listed[0]["id"] == made["id"]
    assert made["key"] not in str(listed) and h not in str(listed)


def test_key_management_is_admin_only(client, make_key):
    user_key = make_key()["key"]
    for method, path, body in [("get", "/api/admin/keys", None), ("post", "/api/admin/keys", {"email": "x@example.nz"}),
                               ("delete", "/api/admin/keys/00000000-0000-0000-0000-000000000000", None),
                               ("put", "/api/admin/plan", {"email": "x@example.nz", "plan": "free"}), ("get", "/api/admin/usage", None)]:
        kwargs = {"json": body} if body else {}
        assert getattr(client, method)(path, **kwargs).status_code == 401
        assert getattr(client, method)(path, headers={"Authorization": "Bearer wrong"}, **kwargs).status_code == 403
        assert getattr(client, method)(path, headers={"Authorization": f"Bearer {user_key}"}, **kwargs).status_code == 403
    # The old unauthenticated key routes are gone.
    assert client.request("GET", "/api/keys", json={"email": "x@example.nz"}).status_code in (404, 405)
    assert client.request("DELETE", "/api/key", json={"key": user_key}).status_code in (404, 405)


def test_credentials_in_the_url_are_refused(client, make_key):
    r = client.get("/api/admin/usage", params={"admin_token": ADMIN})
    assert r.status_code == 400 and r.json()["error"]["code"] == "credentials_in_url"
    r = client.get("/api/autocomplete", params={"q": "kauri", "api_key": make_key()["key"]})
    assert r.status_code == 400


def test_api_keys_are_required_revocable_and_limited(client, make_key, dsn):
    assert client.get("/api/autocomplete", params={"q": "kauri"}).status_code == 401
    assert client.get("/api/autocomplete", params={"q": "kauri"}, headers={"Authorization": "Bearer nza_live_nope"}).status_code == 401
    with psycopg.connect(dsn, autocommit=True) as conn:
        conn.execute("INSERT INTO plans (name, daily_limit) VALUES ('tiny', 2) ON CONFLICT DO NOTHING")
    made = make_key(plan="tiny")
    h = {"Authorization": f"Bearer {made['key']}"}
    answers = [client.get("/api/autocomplete", params={"q": "kauri"}, headers=h) for _ in range(3)]
    assert [a.status_code for a in answers] == [200, 200, 429]
    assert answers[1].headers["X-RateLimit-Remaining"] == "0"
    assert answers[2].json()["error"]["code"] == "limited" and int(answers[2].headers["Retry-After"]) > 0
    assert answers[2].headers["X-RateLimit-Limit"] == "2"
    usage = client.get("/api/admin/usage", headers=admin_headers()).json()
    mine = next(k for k in usage["keys"] if k["id"] == made["id"])
    assert mine["requests"] == 3 and mine["daily_limit"] == 2 and "key" not in mine
    assert client.delete(f"/api/admin/keys/{made['id']}", headers=admin_headers()).status_code == 200
    assert client.get("/api/autocomplete", params={"q": "kauri"}, headers=h).status_code == 403


def test_plans_are_one_list(client, make_key):
    r = client.post("/api/admin/keys", headers=admin_headers(), json={"email": "p@example.nz", "plan": "av_api_pro_monthly"})
    assert r.status_code == 400 and "pro_monthly" in r.json()["error"]["message"]
    made = make_key()
    r = client.put(f"/api/admin/keys/{made['id']}/plan", headers=admin_headers(), json={"plan": "pro_monthly"})
    assert r.status_code == 200 and r.json()["plan"] == "pro_monthly"


def test_cors_allows_only_listed_sites(client):
    ok = client.options("/api/autocomplete", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "GET",
                                                     "Access-Control-Request-Headers": "authorization"})
    assert ok.headers.get("access-control-allow-origin") == ORIGIN
    assert ok.headers.get("access-control-allow-credentials") is None
    other = client.options("/api/autocomplete", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert other.headers.get("access-control-allow-origin") is None


def test_errors_have_one_shape(client, key):
    for r in (client.get("/api/autocomplete", params={"q": "x"}, headers=key), client.get("/api/admin/keys"),
              client.get("/api/address/NZ:999999", headers=key)):
        assert set(r.json()) == {"error"} and set(r.json()["error"]) == {"code", "message"}
