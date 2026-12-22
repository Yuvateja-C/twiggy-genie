"""Verify per-turn CAS and rollback without using real credentials or network."""

import os

os.environ["BLOB_READ_WRITE_TOKEN"] = "vercel_blob_rw_local_test"
os.environ.pop("DATABASE_URL", None)
os.environ.pop("POSTGRES_URL", None)
import copy
from fastapi.testclient import TestClient
import blob_state as blob
from server import app
from fastapi import HTTPException
import json

store = {}


def read(k):
    return copy.deepcopy(store.get(k, (None, None)))


def save(k, d, e=None):
    if read(k)[1] != e:
        raise HTTPException(409)
    store[k] = (copy.deepcopy(d), str(int(e or 0) + 1))


blob.read = read
blob.save = save
with TestClient(app) as api:
    t = api.post("/api/eval/token", json={"budget": 5000}).json()["token"]
    api.headers["Authorization"] = "Bearer " + t

    def chat(text):
        lines = [
            json.loads(x)
            for x in api.post("/api/chat", json={"text": text}).text.splitlines()
        ]
        assert not any("error" in x for x in lines), lines
        return "".join(x.get("text", "") for x in lines)

    assert "yes" in chat("spicy paneer")
    assert read(t.split(".")[0])[1] == "2"
    assert "yes" in chat("make it two")
    stale = blob.Turn("Bearer " + t)
    assert "Placed" in chat("yes")
    try:
        stale.commit({})
    except HTTPException as e:
        assert e.status_code == 409
    else:
        raise AssertionError("Lost update")
    assert len(api.get("/api/orders").json()) == 1
    assert "first" in chat("yes")
    print("PASS chat commit, stale version rejection and replay protection")
    # A real JSON-RPC request must use exactly one authenticated record read.
    from unittest.mock import patch

    with patch.object(blob, "read", wraps=read) as reads:
        res = api.post(
            "/mcp",
            headers={"Accept": "application/json, text/event-stream"},
            json={
                "jsonrpc": "2.0",
                "id": 10,
                "method": "tools/call",
                "params": {"name": "view_cart", "arguments": {}},
            },
        )
        assert (
            res.status_code == 200
            and res.json()["result"]["structuredContent"]["items"] == []
        )
        assert reads.call_count == 1, reads.call_count
    print("PASS single MCP account read")
