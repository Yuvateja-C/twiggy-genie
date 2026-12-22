"""Paced local rehearsal. Uses only throwaway test accounts."""

import asyncio, httpx, json, math, time, sys, collections


async def run(duration=600, users=20):
    samples = collections.defaultdict(list)
    errors = collections.Counter()
    async with httpx.AsyncClient(
        base_url="http://127.0.0.1:3016", timeout=15
    ) as client:

        async def actor(i):
            address = f"Seat {i}"
            token = (
                (
                    await client.post(
                        "/api/eval/token",
                        json=dict(
                            city="Bengaluru",
                            diet="veg",
                            allergens=["peanut"],
                            address=address,
                        ),
                    )
                )
                .raise_for_status()
                .json()["token"]
            )
            headers = {"Authorization": "Bearer " + token}
            paths = ["chat", "cart", "chat", "orders", "restaurants", "cart"]
            turn = 0
            await asyncio.sleep(i / 10)
            while time.monotonic() < end:
                path = paths[turn % len(paths)]
                begin = time.monotonic()
                try:
                    if path == "chat":
                        t = (
                            "spicy under ₹300 in 30 minutes"
                            if not turn
                            else ("preview" if turn % 6 else "make it one")
                        )
                        r = await client.post(
                            "/api/chat", headers=headers, json={"text": t}
                        )
                        events = [
                            json.loads(line)
                            for line in r.raise_for_status().text.splitlines()
                        ]
                        assert not any("error" in e for e in events)
                        cart = next(
                            e["snapshot"]["cart"] for e in events if "snapshot" in e
                        )
                    else:
                        r = await client.get(
                            "/api/" + path,
                            headers=headers,
                            params={"max_price": 299, "max_eta": 30},
                        )
                        data = r.raise_for_status().json()
                        if path == "cart":
                            cart = data
                        elif path == "orders":
                            assert data == []
                        else:
                            assert data["restaurants"]
                    if path in ("chat", "cart"):
                        assert (
                            cart["address"].startswith(address + ",")
                            and 0 < cart["total"] < 300
                            and cart["eta_minutes"] <= 30
                        )
                        assert all(
                            d["veg_type"] == "veg" and "peanut" not in d["allergens"]
                            for d in cart["items"]
                        )
                except Exception as exc:
                    errors[path + " " + type(exc).__name__] += 1
                samples[path].append(1000 * (time.monotonic() - begin))
                turn += 1
                await asyncio.sleep(max(0, 2 - (time.monotonic() - begin)))

        start = time.monotonic()
        end = start + duration
        await asyncio.gather(*(actor(i) for i in range(users)))
        print(
            "seconds",
            round(time.monotonic() - start, 2),
            "users",
            users,
            "requests",
            sum(map(len, samples.values())),
            "errors",
            dict(errors),
        )
        for name, times in samples.items():
            print(
                name,
                len(times),
                "p50 p95 p99 ms",
                *[
                    round(sorted(times)[math.ceil(len(times) * p) - 1], 1)
                    for p in (0.5, 0.95, 0.99)
                ],
            )
        assert not errors


if __name__ == "__main__":
    asyncio.run(run(*map(int, sys.argv[1:])))
