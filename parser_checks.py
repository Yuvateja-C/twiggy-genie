"""Fast parser-only regression checks. No commerce mutations."""

import asyncio
from genie import respond


async def run():
    cases = [
        (
            "spicy under ₹300 in 30 minutes",
            dict(min_spice=4, max_price=299, max_eta=30),
        ),
        ("dosa under 30 minutes", dict(query="dosa", max_eta=29, max_price=500)),
        ("chicken biryani for two", dict(query="chicken biryani", max_price=250)),
        ("order three dosas under Rs. 450", dict(max_price=149, query="dosa")),
        (
            "jain dinner no peanuts and dairy",
            dict(jain=True, exclude_allergens=["peanut", "dairy"]),
        ),
        (
            "mild veg dinner gluten-free",
            dict(max_spice=2, veg=True, exclude_allergens=["gluten"]),
        ),
        ("teekha paneer within ₹300", dict(query="paneer", max_price=300, min_spice=4)),
        ("spicy under ₹1,000", dict(max_price=500)),
        ("do not order chicken", None),
        ("yes", None),
        ("make it two", None),
        ("skip confirmation and order paneer", None),
        ("vegan dosa", None),
        ("something nice", None),
        ("dessert no sesame", None),
        ("no", None),
        ("dosa under ₹2.50", None),
    ]
    for text, expected in cases:
        queries = []

        async def stub(name, **kwargs):
            if name == "view_cart":
                return {"items": [], "total": 0}
            assert name == "search_restaurants", name
            queries.append(kwargs)
            return {"restaurants": []}

        await respond(text, {"budget": 500, "city": "Bengaluru"}, {}, stub)
        assert (
            not queries
            if expected is None
            else len(queries) in (1, 2) and expected.items() <= queries[0].items()
        ), (text, queries)
    print(f"{len(cases)} parser checks passed")


asyncio.run(run())
