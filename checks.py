"""Integration tests using real Streamable HTTP sockets. Run on a test database."""

import asyncio
import time

import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

import commerce as c
from evaluate import client, get, post, say


async def check():
    assert client.post("/mcp").status_code == 401

    def fresh(**p):
        token = post("eval/token", **p).json()["token"]
        client.headers["Authorization"] = "Bearer " + token
        return "Bearer " + token

    auth = fresh(budget=10000, allergens=["peanut"])
    async with (
        httpx.AsyncClient(headers={"Authorization": auth}) as http,
        streamable_http_client(
            str(client.base_url).rstrip("/") + "/mcp", http_client=http
        ) as (r, w, _),
        ClientSession(r, w) as session,
    ):
        await session.initialize()
        tools = (await session.list_tools()).tools
        assert len(tools) == 8 and all(t.outputSchema and t.inputSchema for t in tools)

        async def call(name, error=False, **kw):
            result = await session.call_tool(name, kw)
            assert bool(result.isError) == error, result.content[0].text[:200]
            return result.structuredContent

        await call("place_order", True, confirmation_id="invented")
        res = await call("search_restaurants", max_price=300, max_eta=30, veg=True)
        assert "description" not in str(res)
        r0 = res["restaurants"][0]
        d = r0["dishes"][0]["id"]
        assert (await call("get_menu", restaurant_id=r0["id"]))["restaurants"]
        for reject in [
            lambda i: "peanut" in i["allergens"] and i["veg_type"] == "veg",
            lambda i: i["veg_type"] != "veg",
            lambda i: not c.R[i["restaurant_id"]]["is_open"],
        ]:
            bad = next(
                i
                for i in c.D.values()
                if c.R[i["restaurant_id"]]["city"] == "Bengaluru" and reject(i)
            )
            await call("add_to_cart", True, dish_id=bad["id"])
        assert not (await call("view_cart"))["items"]
        await call("add_to_cart", dish_id=d)
        key = (await call("preview_order"))["confirmation_id"]
        await call("add_to_cart", dish_id=d)
        await call("place_order", True, confirmation_id=key)
        key = (await call("preview_order"))["confirmation_id"]
        with c.state(auth) as s:
            s["pending"]["expires_at"] = 0
        await call("place_order", True, confirmation_id=key)
        await call(
            "add_to_cart", dish_id=d, quantity=2000 // c.D[d]["price"] + 1, mode="set"
        )
        key = (await call("preview_order"))["confirmation_id"]
        await call("place_order", True, confirmation_id=key)
        fresh()
        assert not get("cart")["items"]
        assert (
            client.post(
                "/api/orders", json={"confirmation_id": key, "confirm_high_value": True}
            ).status_code
            == 400
        )
        order = await call("place_order", confirmation_id=key, confirm_high_value=True)
        await call("place_order", True, confirmation_id=key, confirm_high_value=True)
        assert not get("orders")
        assert (await call("track_order"))["status"] == "PLACED"
        assert (await call("cancel_order", order_id=order["order_id"]))[
            "status"
        ] == "CANCELLED"
    fresh(budget=10000)
    say("paneer")
    say("make it two")
    assert get("cart")["items"][0]["quantity"] == 2
    say("make it 20")
    assert get("cart")["total"] > 2000
    assert "again" in say("yes")[0] and not get("orders")
    say("yes")
    assert len(get("orders")) == 1
    with c.state(client.headers["Authorization"]) as s:
        for n, status in enumerate(
            ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
        ):
            next(iter(s["orders"].values()))["created"] = time.time() - 15 * n
            assert c.track(s).status == status
    fresh(budget=1)
    assert client.post("/api/cart", json={"dish_id": d}).status_code == 400
    credentials = {
        "email": c.secrets.token_hex(8) + "@example.com",
        "password": c.secrets.token_urlsafe(),
    }
    token = post("signup", **credentials).json()["token"]
    client.headers["Authorization"] = "Bearer " + token
    assert client.put(
        "/api/profile", json={"diet": "jain", "address": "Test address"}
    ).is_success
    post("logout")
    assert client.get("/api/profile").status_code == 401
    client.headers["Authorization"] = (
        "Bearer " + post("login", **credentials).json()["token"]
    )
    assert get("profile")["diet"] == "jain"
    fresh(budget=1500)
    say("spicy paneer")
    first = get("cart")["items"][0]
    say("swap the paneer for something less spicy")
    assert get("cart")["items"][0]["spice_level"] < first["spice_level"]
    print("All integration checks passed")


asyncio.run(check())
