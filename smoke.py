"""Non-destructive public probe. Uses a new test user and never places an order."""

import asyncio, sys, time
from urllib.parse import urlsplit
import httpx
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def probe(base):
    u = urlsplit(base)
    if u.scheme != "https" and u.hostname not in {"localhost", "127.0.0.1"}:
        raise ValueError("HTTPS required")
    start = time.perf_counter()
    async with httpx.AsyncClient(base_url=base, timeout=15) as client:
        for path, status in [("/healthz", "alive"), ("/readyz", "ready")]:
            assert (await client.get(path)).raise_for_status().json()[
                "status"
            ] == status
        assert (await client.post("/mcp")).status_code == 401
        assert (
            await client.post("/mcp", headers={"Origin": "https://invalid.example"})
        ).status_code == 403
        token = (
            (
                await client.post(
                    "/api/eval/token",
                    json={
                        "diet": "veg",
                        "allergens": ["peanut"],
                        "city": "Bengaluru",
                        "budget": 500,
                    },
                )
            )
            .raise_for_status()
            .json()["token"]
        )
        client.headers["Authorization"] = "Bearer " + token
        async with (
            streamable_http_client(base + "/mcp", http_client=client) as (r, w, _),
            ClientSession(r, w) as sdk,
        ):
            info = await sdk.initialize()
            tools = (await sdk.list_tools()).tools
            assert {t.name for t in tools} == set(
                "search_restaurants get_menu view_cart add_to_cart preview_order place_order track_order cancel_order".split()
            )
            assert all(t.inputSchema and t.outputSchema for t in tools)

            async def call(name, **args):
                result = await sdk.call_tool(name, args)
                assert not result.isError, name
                return result.structuredContent

            assert not (await call("view_cart"))["items"]
            found = await call(
                "search_restaurants", max_price=299, max_eta=30, min_spice=4
            )
            item = found["restaurants"][0]["dishes"][0]
            assert item["veg_type"] == "veg" and "peanut" not in item["allergens"]
            await call("add_to_cart", dish_id=item["id"])
            assert (await call("preview_order"))["confirmation_id"]
            assert (
                await sdk.call_tool("place_order", {"confirmation_id": "invalid"})
            ).isError
            assert (await client.get("/api/orders")).json() == []
            print(
                f"PASS {info.protocolVersion}, {len(tools)} tools, safe preview, invalid approval refused, {time.perf_counter() - start:.2f}s"
            )


if __name__ == "__main__":
    asyncio.run(probe(sys.argv[1].rstrip("/")))
