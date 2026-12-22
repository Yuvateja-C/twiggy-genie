import hashlib
import json
import math
import secrets
import storage
import blob_state
import time
from contextlib import contextmanager
from typing import Literal

from fastapi import HTTPException
from pydantic import BaseModel, Field, field_validator

R = {
    r["id"]: {k: v for k, v in r.items() if k != "description"}
    for r in json.load(open("restaurants.json"))
}
D = {d["id"]: d for d in json.load(open("dishes.json"))}
centers = {
    "Bengaluru": (12.9716, 77.5946),
    "Mumbai": (19.076, 72.8777),
    "Delhi": (28.6139, 77.209),
    "Pune": (18.5204, 73.8567),
    "Chennai": (13.0827, 80.2707),
    "Hyderabad": (17.385, 78.4867),
}


BY_CITY = {
    city: [d for d in D.values() if R[d["restaurant_id"]]["city"] == city]
    for city in centers
}


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def normalize(a):
    a = a.lower().strip().replace(" ", "_")
    return {
        "peanuts": "peanut",
        "nuts": "nuts",
        "tree_nuts": "tree_nut",
        "milk": "dairy",
        "eggs": "egg",
        "soya": "soy",
        "groundnut": "peanut",
    }.get(a, a)


class Profile(BaseModel):
    city: str = "Bengaluru"
    address: str = Field("City centre", min_length=1, max_length=200)
    lat: float | None = Field(None, ge=-90, le=90)
    lng: float | None = Field(None, ge=-180, le=180)
    diet: Literal["veg", "jain", "eggetarian", "nonveg"] = "veg"
    allergens: list[str] = []
    budget: int = Field(500, gt=0)

    @field_validator("city")
    @classmethod
    def city_ok(cls, v):
        v = v.strip().title()
        check(v in centers, "Unsupported city")
        return v

    @field_validator("allergens")
    @classmethod
    def known(cls, v):
        s = {normalize(a) for a in v}
        if "nuts" in s:
            s.remove("nuts")
            s.update(["peanut", "tree_nut"])
        check(
            s
            <= set(
                ["peanut", "tree_nut", "shellfish", "egg", "soy", "gluten", "dairy"]
            ),
            "Unknown allergen",
        )
        return sorted(s)


class Dish(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    allergens: list[str]
    spice_level: int
    price: int
    rating: float
    prep_minutes: int
    eta_minutes: int


class Restaurant(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    is_open: bool
    dishes: list[Dish]


class Results(BaseModel):
    restaurants: list[Restaurant]


class Line(Dish):
    quantity: int


class Cart(BaseModel):
    items: list[Line]
    total: int
    eta_minutes: int
    address: str
    restaurant: str


class Preview(Cart):
    confirmation_id: str
    expires_at: float
    requires_second_confirmation: bool


class Order(Cart):
    order_id: str
    status: str
    created: float


def digest(t):
    return hashlib.sha256(t.encode()).hexdigest()


def account(p, email=None, password=None, login=False):
    if storage.blob:
        return blob_state.account(p, email, password, login)
    with storage.transaction() as c:
        if login:
            row = c.execute(
                "select id,pw from users where email=?", (email,)
            ).fetchone()
            salt, h = row[1].split(":") if row else ("dummy", "")
        else:
            salt = secrets.token_hex(16)
        if password:
            key = hashlib.scrypt(
                password.encode(), salt=salt.encode(), n=16384, r=8, p=1
            ).hex()
        if login:
            if not row or not secrets.compare_digest(h, key):
                raise HTTPException(401, "Invalid credentials")
            uid = row[0]
        else:
            try:
                uid = c.execute(
                    "insert into users(email,pw,state) values(?,?,?) returning id",
                    (
                        email,
                        salt + ":" + key if password else None,
                        json.dumps(
                            dict(
                                profile=p.model_dump(),
                                member=bool(email),
                                cart={},
                                orders={},
                                pending=None,
                            )
                        ),
                    ),
                ).fetchone()[0]
            except storage.integrity:
                raise HTTPException(409, "Email already registered")
        t = secrets.token_urlsafe(32)
        c.execute(
            "insert into sessions values(?,?,?)", (digest(t), uid, time.time() + 86400)
        )
        return {"token": t}


@contextmanager
def state(auth):
    if storage.blob:
        with blob_state.state(auth) as s:
            yield s
        return
    if not auth.startswith("Bearer "):
        raise HTTPException(401, "Bearer token required")
    sid = digest(auth[7:])
    # Never hold a SQL connection while the agent awaits another tool or model.
    with storage.transaction(False) as conn:
        row = conn.execute(
            "select id,state from users join sessions on users.id=sessions.uid where token=? and expiry>?",
            (sid, time.time()),
        ).fetchone()
    if not row:
        raise HTTPException(401, "Bearer token required")
    data = json.loads(row[1])
    yield data
    encoded = json.dumps(data)
    if encoded != row[1]:
        with storage.transaction() as conn:
            result = conn.execute(
                """update users set state=? where id=? and state=?
                and exists(select 1 from sessions where uid=users.id and token=? and expiry>?)""",
                (encoded, row[0], row[1], sid, time.time()),
            )
            if result.rowcount != 1:
                raise HTTPException(409, "Your cart changed. Please review it again.")


def allowed(d, p):
    return (
        p["diet"] == "nonveg"
        or d["veg_type"] == "veg"
        and (p["diet"] != "jain" or d["jain_friendly"])
        or p["diet"] == "eggetarian"
        and d["veg_type"] == "egg"
    ) and not set(d["allergens"]).intersection(p["allergens"])


def dish(d, p):
    r = R[d["restaurant_id"]]
    a, b = (
        (p["lat"], p["lng"]) if None not in (p["lat"], p["lng"]) else centers[p["city"]]
    )
    km = 111.2 * math.hypot(a - r["lat"], (b - r["lng"]) * math.cos(math.radians(a)))
    return dict(d, eta_minutes=d["prep_minutes"] + math.ceil(km * 2.5))


def search(
    s,
    query="",
    cuisine="",
    veg=False,
    max_price=None,
    min_rating=0,
    max_eta=None,
    restaurant_id="",
    min_spice=1,
    max_spice=5,
    exclude_allergens=None,
    jain=False,
):
    p = s["profile"]
    out = {}
    excluded = set(Profile.known(exclude_allergens or []))
    for d in BY_CITY[p["city"]]:
        r = R[d["restaurant_id"]]
        if restaurant_id and r["id"] != restaurant_id:
            continue
        if (
            r["city"] != p["city"]
            or not restaurant_id
            and not r["is_open"]
            or r["rating"] < min_rating
            or cuisine.lower() not in r["cuisine"].lower()
        ):
            continue
        if (
            not allowed(d, p)
            or veg
            and d["veg_type"] != "veg"
            or jain
            and not (d["jain_friendly"] and d["veg_type"] == "veg")
            or excluded.intersection(d["allergens"])
        ):
            continue
        if (
            max_price is not None
            and d["price"] > max_price
            or not min_spice <= d["spice_level"] <= max_spice
        ):
            continue
        if (
            query.lower()
            not in (r["name"] + " " + d["name"] + " " + r["cuisine"]).lower()
        ):
            continue
        x = dish(d, p)
        if max_eta is not None and x["eta_minutes"] > max_eta:
            continue
        out.setdefault(r["id"], dict(r, dishes=[]))["dishes"].append(x)
    return Results(restaurants=list(out.values()))


def cart(s):
    p = s["profile"]
    items = []
    name = ""
    for k, q in s["cart"].items():
        d = D[k]
        r = R[d["restaurant_id"]]
        check(
            r["is_open"] and r["city"] == p["city"], "Closed or outside delivery area"
        )
        check(allowed(d, p), "Diet or allergen conflict")
        check(
            not items or items[0]["restaurant_id"] == r["id"], "One restaurant per cart"
        )
        name = r["name"]
        items.append(dict(dish(d, p), quantity=q))
    total = sum(i["price"] * i["quantity"] for i in items)
    check(total <= p["budget"], "Exceeds profile budget")
    return Cart(
        items=items,
        total=total,
        eta_minutes=max((i["eta_minutes"] for i in items), default=0),
        address=p["address"] + ", " + p["city"],
        restaurant=name,
    )


def add(s, dish_id, quantity=1, mode="add", replace_id=None):
    check(dish_id in D and 0 <= quantity <= 100, "Invalid dish or quantity")
    if replace_id:
        check(replace_id in s["cart"], "Missing item")
        del s["cart"][replace_id]
    if quantity == 0:
        s["cart"].pop(dish_id, None)
    else:
        s["cart"][dish_id] = quantity + (
            s["cart"].get(dish_id, 0) if mode == "add" else 0
        )
    s["pending"] = None
    return cart(s)


def preview(s):
    c = cart(s)
    check(c.items, "Empty cart")
    s["pending"] = dict(
        confirmation_id=secrets.token_urlsafe(24),
        expires_at=time.time() + 300,
        requires_second_confirmation=c.total > 2000,
    )
    return Preview(**c.model_dump(), **s["pending"])


def place(s, confirmation_id, confirm_high_value=False):
    a = s["pending"]
    check(
        a and a["confirmation_id"] == confirmation_id and a["expires_at"] > time.time(),
        "Missing, stale or expired confirmation",
    )
    check(
        not a["requires_second_confirmation"] or confirm_high_value,
        "Ask again above ₹2000 and set confirm_high_value",
    )
    o = Order(
        **cart(s).model_dump(),
        order_id=secrets.token_hex(8),
        status="PLACED",
        created=time.time(),
    )
    s["orders"][o.order_id] = o.model_dump()
    s.update(cart={}, pending=None)
    return o


def track(s, order_id="", cancel=False):
    o = s["orders"].get(order_id or next(reversed(s["orders"]), ""))
    check(o, "Order not found")
    if not cancel:
        o = o.copy()
    if o["status"] != "CANCELLED":
        o["status"] = [
            "PLACED",
            "ACCEPTED",
            "PREPARING",
            "OUT_FOR_DELIVERY",
            "DELIVERED",
        ][max(0, min(4, int((time.time() - o["created"]) // 15)))]
    if cancel:
        check(o["status"] in ("PLACED", "ACCEPTED"), "Cancellation window closed")
        o["status"] = "CANCELLED"
    return Order(**o)
