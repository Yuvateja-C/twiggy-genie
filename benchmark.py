"""Small judge rehearsal with isolated accounts and a duplicate checkout race."""

import asyncio, httpx, time, sys, statistics, math, json
from collections import defaultdict


async def run(base, n):
    stats = defaultdict(list)
    async with httpx.AsyncClient(base_url=base, timeout=60) as client:

        async def request(path, token="", data=None, expected=(200,)):
            start = time.perf_counter()
            res = await client.request(
                "POST" if data is not None else "GET",
                "/api/" + path,
                json=data,
                headers={"Authorization": "Bearer " + token} if token else {},
            )
            stats[path].append((time.perf_counter() - start) * 1000)
            assert res.status_code in expected, (
                path,
                res.status_code,
                res.headers.get("x-request-id"),
            )
            return res

        async def account(i):
            profile = dict(
                city="Bengaluru",
                diet="veg",
                allergens=["peanut"],
                budget=500,
                address=f"Test {i}",
            )
            t = (await request("eval/token", data=profile)).json()["token"]
            msg = await request(
                "chat", t, {"text": "Something spicy under ₹300 in 30 minutes"}
            )
            events = [json.loads(x) for x in msg.text.splitlines()]
            assert "preview_order" in [e.get("tool") for e in events] and not any(
                "error" in x for x in events
            ), i
            cart = (await request("cart", t)).json()
            assert (
                cart["address"].startswith(f"Test {i},")
                and cart["items"]
                and cart["total"] < 300
                and cart["eta_minutes"] <= 30
            )
            return t

        tokens = await asyncio.gather(*(account(i) for i in range(n)))
        t = tokens[0]
        key = (await request("preview", t, {})).json()["confirmation_id"]
        res = await asyncio.gather(
            *(
                request("orders", t, {"confirmation_id": key}, (200, 400, 409))
                for _ in range(2)
            )
        )
        assert sum(x.status_code == 200 for x in res) == 1, [x.status_code for x in res]
        assert len((await request("orders", t)).json()) == 1
        assert (await request("orders", tokens[1])).json() == []
        for path, ms in stats.items():
            print(
                path,
                len(ms),
                "p50",
                round(statistics.median(ms)),
                "p95",
                round(sorted(ms)[math.ceil(len(ms) * 0.95) - 1]),
                "ms",
            )
        print("PASS isolation and single-use race")


if __name__ == "__main__":
    asyncio.run(run(sys.argv[1], int(sys.argv[2])))
