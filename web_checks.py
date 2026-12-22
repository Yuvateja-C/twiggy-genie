"""Auth boundary and session callback regression suite on a disposable store."""

import os, tempfile
from fastapi.testclient import TestClient
from contextlib import ExitStack

with ExitStack() as ctx:
    os.environ["TWIGGY_DB"] = (
        ctx.enter_context(tempfile.TemporaryDirectory()) + "/test.db"
    )
    for key in ("DATABASE_URL", "POSTGRES_URL", "BLOB_READ_WRITE_TOKEN", "VERCEL"):
        os.environ.pop(key, None)
    from server import app

    client = ctx.enter_context(TestClient(app, base_url="https://testserver"))
    headers = {"X-Genie-Client": "web"}

    def session():
        return client.post("/api/session", headers=headers, json={})

    assert client.post("/api/session").status_code == 403
    r = session()
    assert r.status_code == 200 and "token" not in r.json()
    cookie = r.headers["set-cookie"].lower()
    assert all(
        part in cookie
        for part in ("secure", "httponly", "samesite=strict", "max-age=86400")
    )
    assert client.get("/api/cart").status_code == 401
    assert client.post("/mcp", headers=headers).status_code == 401
    assert client.get("/api/cart", headers=headers).status_code == 200
    assert (
        client.post(
            "/api/chat",
            headers={**headers, "origin": "https://unrelated.example"},
            json={"text": "yes"},
        ).status_code
        == 403
    )
    credentials = {
        "email": "qa@example.com",
        "password": "test-password-000",
        "profile": {"diet": "jain", "budget": 440},
    }
    for path, status in [("signup", 200), ("signup", 409), ("login", 200)]:
        res = client.post("/api/session/" + path, headers=headers, json=credentials)
        assert res.status_code == status and "token" not in res.json()
    assert session().json()["member"]
    assert session().json()["profile"]["diet"] == "jain"
    original = client.cookies["genie_session"]
    assert client.post("/api/logout", headers=headers).status_code == 200
    assert (
        client.get(
            "/api/profile", headers={"Authorization": "Bearer " + original}
        ).status_code
        == 401
    )
    assert not session().json()["member"]
    wrong = client.post("/api/login", json={"email": "q", "password": "secret"})
    assert wrong.status_code == 422 and "secret" not in wrong.text
    assert (
        client.post("/api/eval/token", json={"allergens": ["unknown"]}).status_code
        == 422
    )
    for _ in range(16):
        r = client.post("/api/login", json={})
    assert r.status_code == 429 and r.headers["retry-after"] == "60"
    print("PASS cookies, session isolation, logout, validation, origin and burst limit")
