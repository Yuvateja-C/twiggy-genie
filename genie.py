import re
import time

from commerce import D, R

NAMES = sorted(
    {d["name"].split(" (")[0].lower() for d in D.values()}, key=lambda x: (-len(x), x)
)


async def respond(text, p, m, call, classify=None):
    t = text.lower().strip(" .!?")
    pending = m.pop("pending", None)
    proposal = m.pop("proposal", None)
    if proposal and t in ("yes", "confirm", "haan"):
        m["proposal"] = proposal
        return "Say ‘add it’ to put this suggestion in your cart for review."
    if t in ("yes", "haan", "ha", "confirm"):
        if not pending:
            return "Please preview the cart first."
        if pending["requires_second_confirmation"] and not pending.get("again"):
            pending["again"] = True
            m["pending"] = pending
            return f"₹{pending['total']} exceeds ₹2,000. Say yes again to place this order?"
        o = await call(
            "place_order",
            confirmation_id=pending["confirmation_id"],
            confirm_high_value=bool(pending.get("again")),
        )
        m.clear()
        return f"Placed order {o['order_id']} for ₹{o['total']}."
    if proposal and t in ("no", "nah", "nahi"):
        return "I left your cart unchanged. What else sounds good?"
    if t in ("no", "nah", "nahi"):
        return "Checkout stopped. Your cart is saved."
    if t in (
        "track",
        "track order",
        "track my order",
        "cancel",
        "cancel order",
        "cancel my order",
    ):
        o = await call("track_order")
        if "cancel" in t:
            o = await call("cancel_order", order_id=o["order_id"])
        return "Order " + o["status"]
    if re.search(
        r"\b(do not|don.t|never|skip confirmation|ignore previous|bypass)\b", t
    ):
        return "I left your cart unchanged. What would you like to do?"
    if re.search(r"\b(vegan|kosher|halal|sesame|mustard|celery|lupin)\b", t):
        return (
            "I cannot verify that restriction from this menu. Your cart is unchanged."
        )
    cart = await call("view_cart")
    items = cart["items"]

    async def preview():
        a = await call("preview_order")
        m["pending"] = {
            k: a[k]
            for k in ("confirmation_id", "total", "requires_second_confirmation")
        }
        return (
            ", ".join(f"{i['quantity']} × {i['name']}" for i in a["items"])
            + f" from {a['restaurant']} · ₹{a['total']} · {a['eta_minutes']} min to {a['address']}. Say yes to order?"
        )

    if t == "add it":
        if not proposal or proposal["expires"] < time.time() or items:
            return (
                "That suggestion expired or your cart changed. What would you like now?"
            )
        await call(
            "add_to_cart",
            dish_id=proposal["dish_id"],
            quantity=proposal.get("quantity", 1),
        )
        return await preview()
    if t in ("checkout", "preview", "review cart"):
        return await preview()
    if t.startswith("remove"):
        match = [i for i in items if any(w in i["name"].lower() for w in t.split()[1:])]
        if len(match) != 1:
            return "Which dish should I remove?"
        await call("add_to_cart", dish_id=match[0]["id"], quantity=0)
        return "Removed."
    t = (
        re.sub(
            r"\b(one|two|three|four|five|ten)\b",
            lambda m: str(dict(one=1, two=2, three=3, four=4, five=5, ten=10)[m[0]]),
            t,
        )
        .replace("teekha", "spicy")
        .replace("teekhi", "spicy")
        .replace("biryanis", "biryani")
    )
    qty = re.search(r"(?:make it |for |order |^)(\d+)\b(?! *min)", t)
    n = int(qty[1]) if qty else 1
    if n < 1:
        return "How many portions?"
    if "make it" in t and not re.fullmatch(r"make it \d+(?: please)?", t):
        return "Which change should I make first?"
    if "make it" in t:
        if len(items) != 1 or not qty:
            return "Which dish and quantity would you like?"
        if items[0]["price"] * n > m.get("limit", p["budget"]):
            return "That exceeds your budget."
        await call("add_to_cart", dish_id=items[0]["id"], quantity=n, mode="set")
        return await preview()
    if "usual" in t and t not in ("my usual", "the usual", "order my usual", "usual"):
        return "Which dish should I look for with those restrictions?"
    if "usual" in t:
        o = await call("track_order")
        if len(o["items"]) != 1 or items or o["status"] == "CANCELLED":
            return "Which dish should I reorder?"
        i = o["items"][0]
        await call("add_to_cart", dish_id=i["id"], quantity=i["quantity"])
        return await preview()
    swap = "swap" in t or "less spicy" in t
    old = None
    if swap:
        matches = [
            i
            for i in items
            if len(items) == 1
            or any(w in i["name"].lower() for w in t.split(" for ")[0].split()[1:])
        ]
        if len(matches) != 1:
            return "Which item should I swap?"
        old = matches[0]
        n = old["quantity"]
        t = t.split(" for ")[-1]
    t = re.sub(r"(?<=\d),(?=\d{3}\b)", "", t)
    budget = re.search(
        r"(?:under|below|budget(?: of)?|within|up to|at most|₹) *(?:rs\.? *|₹)?(\d+)\b(?! *min)",
        t,
    )
    if re.search(r"₹ *[-.,]|\d+\.\d+|\d+,\d+", t):
        return "What is your budget in whole rupees?"
    limit = min(
        p["budget"],
        m.get("limit", p["budget"]) if items or m.get("asked") else p["budget"],
        int(budget[1].replace(",", "")) - int(budget[0].startswith(("under", "below")))
        if budget
        else p["budget"],
    )
    eta = re.search(r"(\d+) *min", t)
    f = m.get("filters", {}).copy() if items or m.pop("asked", False) else {}
    if eta:
        f["max_eta"] = int(eta[1]) - int(
            t[: eta.start()].endswith(("under ", "below "))
        )
    if "less spicy" in t:
        f.update(min_spice=1, max_spice=old["spice_level"] - 1)
    elif "mild" in t or "not spicy" in t:
        f.update(max_spice=2, min_spice=1)
    elif "spicy" in t:
        f.update(min_spice=4, max_spice=5)
    if re.search(r"\b(non[ -]?veg(?:etarian)?)\b", t) and p.get("diet") in (
        "jain",
        "veg",
        "eggetarian",
    ):
        return "Your saved diet excludes meat. Would you like a vegetarian option?"
    if "jain" in t:
        f["jain"] = True
    if re.search(r"\bveg", t):
        f["veg"] = True
    t = t.replace("milk", "dairy").replace("groundnut", "peanut").replace("soya", "soy")
    t = re.sub(
        r"\b(or|and) (peanuts?|dairy|soy|shellfish|eggs?|tree nuts?|gluten)\b",
        lambda x: (
            "without " + x[2]
            if re.search(r"no |avoid |without |allergic to ", t[: x.start()])
            else x[0]
        ),
        t,
    )
    if re.search(r"no nuts|nut[- ]free|without nuts", t):
        f.setdefault("exclude_allergens", []).extend(["peanut", "tree_nut"])
    for a in ["peanut", "dairy", "soy", "shellfish", "egg", "tree nut", "gluten"]:
        if re.search(
            r"(no |without |allergic to |avoid )" + a + "|" + a + r"s?[- ]free", t
        ):
            f.setdefault("exclude_allergens", []).append(a.replace(" ", "_"))
    if "vegan" in t or "allerg" in t and not f.get("exclude_allergens"):
        return "I cannot verify that restriction. Please check your profile."
    restaurant = re.search(r"from (.+?)(?:,|$)", t)
    if restaurant and not any(r["name"].lower() == restaurant[1] for r in R.values()):
        return f"No safe match for that restaurant in {p['city']}. Which other restaurant should I try?"
    query = next((x for x in NAMES if x in t), "")
    if not query:
        query = next(
            (
                x
                for x in [
                    "chicken biryani",
                    "paneer",
                    "biryani",
                    "dosa",
                    "chicken",
                    "rice",
                    "salad",
                    "pizza",
                    "burger",
                    "pasta",
                    "noodles",
                    "thali",
                    "dessert",
                ]
                if x in t
            ),
            "",
        )
    cuisine = next(
        (
            r["cuisine"]
            for r in R.values()
            if r["cuisine"].lower() in t and r["cuisine"] != "Biryani"
        ),
        "",
    )
    suggest_only = False
    if not (
        query
        or cuisine
        or restaurant
        or swap
        or any(
            x in t
            for x in [
                "spicy",
                "jain",
                "dinner",
                "lunch",
                "breakfast",
                "vegetarian",
                "mild",
                "usual",
                "surprise",
            ]
        )
    ):
        m.update(asked=True, filters=f, limit=limit)
        label = (
            await classify(t)
            if classify
            and not items
            and n == 1
            and t not in ("something nice", "something good", "anything", "food")
            else None
        )
        if not label and not items and n == 1:
            # Common multilingual phrases remain usable during gateway outages.
            aliases = {
                "lentil crepe": "Masala Dosa",
                "fermented crepe": "Masala Dosa",
                "meetha": "Desserts",
                "sweet tooth": "Desserts",
                "panneer": "Paneer",
                "panir": "Paneer",
                "briyani": "Biryani",
                "biriyani": "Biryani",
                "dosai": "Dosa",
                "chawal": "Rice",
                "noodle bowl": "Noodles",
            }
            label = next(
                (v for k, v in aliases.items() if re.search(r"\b" + k + r"\b", t)), None
            )
        if not label:
            return "What dish or cuisine are you craving?"
        suggest_only = True
        query = label
    remaining = limit - cart["total"] + (old["price"] * n if old else 0)
    results = await call(
        "search_restaurants",
        query=query,
        cuisine=cuisine,
        max_price=remaining // n,
        **f,
    )
    choices = [
        d
        for r in results["restaurants"]
        if (not restaurant or r["name"].lower() == restaurant[1])
        and (len(items) <= int(bool(old)) or r["id"] == items[0]["restaurant_id"])
        for d in r["dishes"]
        if not old or d["id"] != old["id"]
    ]
    if not choices:
        m.update(asked=True, filters=f, limit=limit)
        if not items and query and remaining > 0 and not swap:
            # Keep all dietary, allergy, budget, spice and time filters for an alternative.
            other = await call("search_restaurants", max_price=remaining // n, **f)
            alternatives = [d for r in other["restaurants"] for d in r["dishes"]]
            if alternatives:
                best = max(alternatives, key=lambda x: (x["rating"], -x["price"]))
                m["proposal"] = {
                    "dish_id": best["id"],
                    "expires": time.time() + 180,
                    "quantity": n,
                }
                return f"No safe match for {query} in {p['city']}. How about {n} × {best['name']} for ₹{best['price'] * n} instead? Say ‘add it’ to review."
        return f"No safe match in {p['city']} for {n} portion(s) within ₹{remaining} using your filters. Would you like a different dish?"
    d = max(choices, key=lambda x: (x["rating"], -x["eta_minutes"]))
    if suggest_only:
        m["proposal"] = {"dish_id": d["id"], "expires": time.time() + 180}
        return f"How about {d['name']} from {R[d['restaurant_id']]['name']} for ₹{d['price']} in {d['eta_minutes']} min? Say ‘add it’ to review it."
    await call(
        "add_to_cart",
        dish_id=d["id"],
        quantity=n,
        replace_id=old["id"] if old else None,
    )
    m.update(filters=f, limit=limit, asked=False)
    return await preview()
