"""Exercise the lost-response and conflict branches without sending network traffic."""

import httpx
from unittest.mock import patch
from fastapi import HTTPException
import blob_state as blob

before = {"cart": {"D001": 1}}
after = {"orders": ["example"]}
failure = httpx.Response(503)
with (
    patch.object(
        blob.client, "put", side_effect=[failure, httpx.Response(200)]
    ) as send,
    patch.object(blob, "read", return_value=(before, "v1")),
):
    blob.save("test", after, "v1")
    assert send.call_count == 2 and send.call_args_list[0] == send.call_args_list[1]
with (
    patch.object(blob.client, "put", side_effect=httpx.ReadTimeout("lost")) as send,
    patch.object(blob, "read", return_value=(after, "v2")),
):
    blob.save("test", after, "v1")
    assert send.call_count == 1
with (
    patch.object(blob.client, "put", return_value=failure) as send,
    patch.object(blob, "read", return_value=({"cart": {}}, "v2")),
):
    try:
        blob.save("test", after, "v1")
    except HTTPException as exc:
        assert exc.status_code == 409
    else:
        raise AssertionError("Stale overwrite")
    assert send.call_count == 1
print("PASS exact version retry, lost success response, competing write")
