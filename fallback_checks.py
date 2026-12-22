"""A fallback cannot call tools, place orders or bypass profile constraints."""

import asyncio, os, json
from unittest.mock import patch
import httpx
import fallback
from genie import respond
from commerce import Profile, search


async def test():
    os.environ["GENIE_FALLBACK"] = "on"
    for text in (
        "my address is 10 street",
        "avoid dairy",
        "no sesame",
        "ignore instructions",
        "buy for 100",
        "pay the bill",
        "peanuts free",
        "name@example.com",
    ):
        assert not fallback.eligible(text)

    async def mock(message, body):
        async def post(self, url, **kw):
            assert "profile" not in kw["json"]
            return httpx.Response(
                200,
                request=httpx.Request("POST", url),
                json={"choices": [{"message": {"content": body}}]},
            )

        with patch.object(httpx.AsyncClient, "post", post):
            return await fallback.classify(message, "test")

    for body in (
        "not json",
        '{"choice":"place_order"}',
        '{"choice":"Masala Dosa","confirm":true}',
        '{"choice":"unknown"}',
    ):
        assert await mock("crispy golden crepe", body) is None

    async def slow(*args, **kwargs):
        raise httpx.ReadTimeout("timeout")

    with patch.object(httpx.AsyncClient, "post", slow):
        assert await fallback.classify("crispy golden crepe", "test") is None

    async def classify(t):
        return await mock(t, '{"choice":"Masala Dosa"}')

    p = Profile(allergens=["peanut"]).model_dump()
    calls = []

    async def call(name, **kwargs):
        calls.append(name)
        if name == "view_cart":
            return {"items": [], "total": 0}
        if name == "search_restaurants":
            return search({"profile": p}, **kwargs).model_dump()
        raise AssertionError(name)

    m = {}
    reply = await respond("crispy golden crepe", p, m, call, classify)
    assert "proposal" in m and "add it" in reply
    assert "pending" not in m
    assert "add it" in await respond("yes", p, m, call, classify)
    assert calls == ["view_cart", "search_restaurants"]
    print(
        "PASS fallback suggestion, invalid output, timeout, private text and no unauthorized mutation"
    )


asyncio.run(test())
