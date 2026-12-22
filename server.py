from typing import Literal
import asyncio
import json
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, Request, Response
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from contextvars import ContextVar
from mcp.server.fastmcp.exceptions import ToolError
from fastapi.exceptions import RequestValidationError
import os

from mcp.server.fastmcp import Context, FastMCP
from mcp.server.transport_security import TransportSecuritySettings

import commerce as c
import service
import fallback
from genie import respond

m = FastMCP(
    "Twiggy",
    stateless_http=True,
    json_response=True,
    streamable_http_path="/mcp",
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


local_identity = ContextVar("local_identity", default=None)


def user(ctx):
    identity = local_identity.get()
    if identity:
        a, turn = identity
        return turn.edit(a) if turn else c.state(a)
    request = ctx.request_context.request
    return c.state(request.headers.get("authorization", ""))


@m.tool()
def search_restaurants(
    ctx: Context,
    query: str = "",
    cuisine: str = "",
    veg: bool = False,
    max_price: int | None = None,
    min_rating: float = 0,
    max_eta: int | None = None,
    min_spice: int = 1,
    max_spice: int = 5,
    exclude_allergens: list[str] | None = None,
    jain: bool = False,
) -> c.Results:
    """Open local restaurants with profile-safe dishes. Prices per item in INR, ETA in minutes. Filter total budget separately."""
    with user(ctx) as s:
        return c.search(
            s,
            query,
            cuisine,
            veg,
            max_price,
            min_rating,
            max_eta,
            "",
            min_spice,
            max_spice,
            exclude_allergens,
            jain,
        )


@m.tool()
def get_menu(ctx: Context, restaurant_id: str) -> c.Results:
    """Local menu filtered by profile, including open status."""
    with user(ctx) as s:
        c.check(restaurant_id in c.R, "Unknown restaurant")
        return c.search(s, restaurant_id=restaurant_id)


@m.tool()
def add_to_cart(
    ctx: Context,
    dish_id: str,
    quantity: int = 1,
    mode: Literal["set", "add"] = "add",
    replace_id: str | None = None,
) -> c.Cart:
    """Add portions, set quantity, remove with zero, or atomically replace replace_id. Invalidates preview."""
    with user(ctx) as s:
        return c.add(s, dish_id, quantity, mode, replace_id)


@m.tool()
def view_cart(ctx: Context) -> c.Cart:
    """View current cart and delivery estimate."""
    with user(ctx) as s:
        return c.cart(s)


@m.tool()
def preview_order(ctx: Context) -> c.Preview:
    """Show exact cart to user and ask for yes. Above ₹2000 ask twice. Valid five minutes."""
    with user(ctx) as s:
        return c.preview(s)


@m.tool()
def place_order(
    ctx: Context, confirmation_id: str, confirm_high_value: bool = False
) -> c.Order:
    """Only after explicit yes. Set confirm_high_value only after second approval."""
    with user(ctx) as s:
        return c.place(s, confirmation_id, confirm_high_value)


@m.tool()
def track_order(ctx: Context, order_id: str = "") -> c.Order:
    """Track by ID or latest."""
    with user(ctx) as s:
        return c.track(s, order_id)


@m.tool()
def cancel_order(ctx: Context, order_id: str) -> c.Order:
    """Cancel while placed or accepted."""
    with user(ctx) as s:
        return c.track(s, order_id, True)


transport = m.streamable_http_app()


@asynccontextmanager
async def life(app):
    async with m.session_manager.run():
        yield


app = FastAPI(lifespan=life)


def auth(request: Request):
    bearer = request.headers.get("authorization")
    if bearer or request.url.path.rstrip("/") == "/mcp":
        return bearer or ""
    cookie = request.cookies.get("genie_session")
    if cookie and request.headers.get("x-genie-client") == "web":
        return "Bearer " + cookie
    return ""


def check_auth(a):
    with c.state(a):
        pass


@app.middleware("http")
async def protect(req, call_next):
    if req.url.path.rstrip("/") == "/mcp":
        try:
            await asyncio.to_thread(check_auth, auth(req))
        except c.HTTPException as exc:
            if exc.status_code != 401:
                return JSONResponse(
                    {"error": "Service temporarily unavailable"}, exc.status_code
                )
            return JSONResponse(
                {"error": "Unauthorized"}, 401, headers={"WWW-Authenticate": "Bearer"}
            )
    return await call_next(req)


@app.get("/connect")
@app.get("/status")
def guide():
    return FileResponse("judge.html")


@app.get("/examples")
@app.get("/")
def home():
    return FileResponse("index.html")


@app.get("/demo")
def demo():
    return FileResponse("demo.html")


@app.post("/api/eval/token")
def token(profile: c.Profile):
    return c.account(profile)


class Credentials(c.BaseModel):
    email: str = c.Field(min_length=4, max_length=160, pattern=r"^\S+@\S+\.\S+$")
    password: str = c.Field(min_length=8, max_length=128)
    profile: c.Profile = c.Profile()


@app.post("/api/signup")
def signup(a: Credentials):
    return c.account(a.profile, a.email.lower(), a.password)


@app.post("/api/login")
def login(a: Credentials):
    return c.account(None, a.email.lower(), a.password, True)


@app.exception_handler(RequestValidationError)
async def validation_error(req, exc):
    # Never echo passwords, addresses or raw validation objects to the client.
    error = exc.errors()[0]
    field = str(error["loc"][-1])
    labels = {
        "password": "Use a password between 8 and 128 characters.",
        "email": "Enter a valid email address.",
        "allergens": "Use peanut, tree nut, dairy, gluten, egg, soy or shellfish.",
        "budget": "Enter a positive whole-rupee budget.",
    }
    return JSONResponse(
        {"detail": labels.get(field, "Check the supplied fields and try again.")}, 422
    )


def snapshot(s):
    return {
        "profile": s["profile"],
        "cart": c.cart(s).model_dump(),
        "latest": c.track(s).model_dump() if s["orders"] else None,
    }


def session_cookie(req, t, payload):
    response = JSONResponse(payload)
    response.set_cookie(
        "genie_session",
        t,
        max_age=86400,
        httponly=True,
        secure=bool(os.getenv("VERCEL")) or req.url.scheme == "https",
        samesite="strict",
    )
    return response


def web_only(request):
    if request.headers.get("x-genie-client") != "web":
        raise c.HTTPException(403, "Web session required")


@app.post("/api/session")
def open_session(request: Request):
    web_only(request)
    if request.cookies.get("genie_session"):
        try:
            with c.state(auth(request)) as s:
                return dict(snapshot(s), member=s.get("member", False))
        except c.HTTPException as exc:
            if exc.status_code != 401:
                raise
    p = c.Profile()
    t = c.account(p)["token"]
    return session_cookie(
        request,
        t,
        {
            "profile": p.model_dump(),
            "cart": c.cart({"profile": p.model_dump(), "cart": {}}).model_dump(),
            "latest": None,
            "member": False,
        },
    )


@app.post("/api/session/{action}")
def web_login(
    action: Literal["login", "signup"], credentials: Credentials, request: Request
):
    web_only(request)
    result = login(credentials) if action == "login" else signup(credentials)
    return session_cookie(request, result["token"], {"member": True})


@app.get("/api/profile")
def profile(a: str = Depends(auth)):
    with c.state(a) as s:
        return s["profile"]


@app.put("/api/profile")
def update(p: c.Profile, a: str = Depends(auth)):
    with c.state(a) as s:
        s.update(profile=p.model_dump(), pending=None, cart={}, memory={})
    return p


@app.exception_handler(ValueError)
async def invalid(req, e):
    return JSONResponse({"detail": str(e)}, 400)


@app.get("/api/restaurants")
def restaurants(
    query: str = "",
    cuisine: str = "",
    veg: bool = False,
    max_price: int | None = None,
    min_rating: float = 0,
    max_eta: int | None = None,
    a: str = Depends(auth),
):
    with c.state(a) as s:
        return c.search(s, query, cuisine, veg, max_price, min_rating, max_eta)


@app.get("/api/menu/{rid}")
def menu(rid: str, a: str = Depends(auth)):
    with c.state(a) as s:
        return c.search(s, restaurant_id=rid)


@app.get("/api/cart")
def cart(a: str = Depends(auth)):
    with c.state(a) as s:
        return c.cart(s)


class Edit(c.BaseModel):
    dish_id: str
    quantity: int = 1


@app.post("/api/cart")
def edit(e: Edit, a: str = Depends(auth)):
    with c.state(a) as s:
        result = c.add(s, e.dish_id, e.quantity, "set")
        if result.total > s.get("memory", {}).get("limit", s["profile"]["budget"]):
            raise c.HTTPException(400, "That exceeds the budget you set in chat.")
        if not result.items:
            s["memory"] = {}
        return result


@app.post("/api/preview")
def preview(a: str = Depends(auth)):
    with c.state(a) as s:
        return c.preview(s)


class Approval(c.BaseModel):
    confirmation_id: str
    confirm_high_value: bool = False


@app.post("/api/orders")
def order(p: Approval, a: str = Depends(auth)):
    with c.state(a) as s:
        return c.place(s, p.confirmation_id, p.confirm_high_value)


@app.get("/api/orders")
def orders(a: str = Depends(auth)):
    with c.state(a) as s:
        return [c.track(s, k) for k in s["orders"]]


@app.post("/api/orders/{oid}/cancel")
def cancel(oid: str, a: str = Depends(auth)):
    with c.state(a) as s:
        return c.track(s, oid, True)


class Message(c.BaseModel):
    text: str = c.Field(min_length=1, max_length=500)


locks = [asyncio.Lock() for _ in range(64)]


@app.post("/api/chat")
async def chat(msg: Message, request: Request, a: str = Depends(auth)):
    gateway = (
        os.getenv("AI_GATEWAY_API_KEY")
        or (request.headers.get("x-vercel-oidc-token") if os.getenv("VERCEL") else None)
        or os.getenv("VERCEL_OIDC_TOKEN")
    )

    async def classify(text):
        return await fallback.classify(text, gateway)

    turn = await asyncio.to_thread(c.blob_state.Turn, a) if c.storage.blob else None
    if not turn:
        await asyncio.to_thread(check_auth, a)

    async def stream():
        async with locks[hash(a) % 64]:
            if turn:
                s = turn.data
                mem = json.loads(json.dumps(s.get("memory", {})))
            else:
                with c.state(a) as s:
                    mem = s.get("memory", {})
            events = asyncio.Queue()

            async def run():
                identity = local_identity.set((a, turn))
                try:

                    async def call(name, **kw):
                        await events.put({"tool": name})
                        try:
                            _, result = await m.call_tool(name, kw)
                            return result
                        except ToolError as exc:
                            reason = str(exc).split(": ")[-1]
                            friendly = {
                                "Order not found": "You don’t have an order to track yet.",
                                "Empty cart": "Your cart is empty. Which dish would you like?",
                                "Cancellation window closed": "The kitchen has started preparing this order. It can no longer be cancelled.",
                                "Missing, stale or expired confirmation": "Your cart changed or the preview expired. Please review the cart again.",
                                "Exceeds profile budget": "That would exceed your budget.",
                            }
                            raise ValueError(
                                friendly.get(
                                    reason,
                                    "I couldn't make that change. Please check your cart.",
                                )
                            ) from exc

                    try:
                        reply = await respond(
                            msg.text, s["profile"], mem, call, classify
                        )
                    except ValueError as exc:
                        reply = str(exc)
                    if turn:
                        await asyncio.to_thread(turn.commit, mem)
                        summary = snapshot(turn.data)
                    else:
                        with c.state(a) as current:
                            current["memory"] = mem
                            summary = snapshot(current)
                    await events.put(
                        {
                            "snapshot": summary,
                            "approval": bool(mem.get("pending")),
                            "suggestion": bool(mem.get("proposal")),
                        }
                    )
                    for word in reply.split(" "):
                        await events.put({"text": word + " "})
                except c.HTTPException as exc:
                    await events.put({"error": str(exc.detail)})
                except Exception:
                    import traceback

                    traceback.print_exc()
                    await events.put(
                        dict(
                            error="Unable to verify the result. Check your cart and orders."
                        )
                    )
                finally:
                    local_identity.reset(identity)
                    await events.put(None)

            job = asyncio.create_task(run())
            while (ev := await events.get()) is not None:
                yield json.dumps(ev) + "\n"
            await job

    return StreamingResponse(stream(), media_type="application/x-ndjson")


from fastapi.staticfiles import StaticFiles

app.mount("/photos", StaticFiles(directory="photos"))
app.router.routes.extend(transport.routes)


@app.post("/api/logout")
def logout(response: Response, a: str = Depends(auth)):
    response.delete_cookie("genie_session", httponly=True, samesite="strict")
    if c.storage.blob:
        with c.blob_state.state(a, logout=True):
            pass
        return {"signed_out": True}
    with c.state(a):
        pass
    with c.storage.transaction() as conn:
        conn.execute("delete from sessions where token=?", (c.digest(a[7:]),))
    return {"signed_out": True}


@app.get("/api/events")
async def events(a: str = Depends(auth)):
    def current_order():
        with c.state(a) as s:
            return c.track(s).model_dump() if s["orders"] else None

    initial = await asyncio.to_thread(current_order)

    async def changes():
        previous = None
        for i in range(14):
            current = await asyncio.to_thread(current_order) if i else initial
            if not current:
                return
            if current != previous:
                yield "data: " + json.dumps(current) + "\n\n"
                previous = current
                if current["status"] in ("DELIVERED", "CANCELLED"):
                    return
            else:
                yield ": ping\n\n"
            await asyncio.sleep(3)

    return StreamingResponse(
        changes(),
        media_type="text/event-stream",
        headers={"X-Accel-Buffering": "no", "Cache-Control": "no-cache"},
    )


service.install(app)
