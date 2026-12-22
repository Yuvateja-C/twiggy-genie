"""Exhaustive item eligibility matrix over the supplied catalogue."""

import commerce as c

allergens = sorted({a for d in c.D.values() for a in d["allergens"]})
assert len(c.D) == 3000 and len(c.R) == 120 and len(c.centers) == 6
assert not any("description" in r for r in c.R.values())
tested = allowed = 0
for diet, types in [
    ("nonveg", {"nonveg", "veg", "egg"}),
    ("eggetarian", {"veg", "egg"}),
    ("veg", {"veg"}),
    ("jain", {"veg"}),
]:
    for excluded in [[], *([a] for a in allergens), allergens]:
        for d in c.D.values():
            r = c.R[d["restaurant_id"]]
            p = {
                "diet": diet,
                "allergens": excluded,
                "city": r["city"],
                "budget": 2000,
                "lat": None,
                "lng": None,
                "address": "test",
            }
            ok = (
                r["is_open"]
                and d["veg_type"] in types
                and (diet != "jain" or d["jain_friendly"])
                and not any(x in excluded for x in d["allergens"])
                and d["price"] <= 2000
            )
            s = {"profile": p, "cart": {}, "pending": None}
            try:
                result = c.add(s, d["id"])
            except ValueError:
                assert not ok, (diet, excluded, d["id"])
            else:
                assert (
                    ok
                    and result.total == d["price"]
                    and result.eta_minutes >= d["prep_minutes"]
                ), (diet, excluded, d["id"])
                allowed += 1
            tested += 1
print(
    f"PASS {tested} eligibility cases, {allowed} accepted, {tested - allowed} rejected"
)
