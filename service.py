import json, os, time, logging, secrets
from fastapi.responses import JSONResponse
import commerce as c
import storage
import httpx
from fastapi import HTTPException
from collections import OrderedDict, deque

# Coarse per-instance burst controls. A shared edge limit is still advisable.
windows = OrderedDict()


def login_limited(req):
    if req.url.path not in {
        "/api/login",
        "/api/signup",
        "/api/session/login",
        "/api/session/signup",
    }:
        return False
    peer = req.client.host if req.client else "anonymous"
    if os.getenv("VERCEL"):
        peer = req.headers.get("x-vercel-forwarded-for", peer).split(",")[0]
    now = time.monotonic()
    hits = windows.setdefault(peer, deque())
    windows.move_to_end(peer)
    if len(windows) > 2048:
        windows.popitem(last=False)
    while hits and hits[0] <= now - 60:
        hits.popleft()
    if len(hits) >= 15:
        return True
    hits.append(now)
    return False


log = logging.getLogger("uvicorn.error")


def install(app):
    @app.exception_handler(httpx.HTTPError)
    async def connection_error(req, exc):
        return JSONResponse(
            {"detail": "Temporary storage outage. Check your order before retrying."},
            503,
        )

    @app.get("/healthz")
    def live():
        return {"status": "alive"}

    @app.get("/readyz")
    def ready():
        try:
            if storage.blob:
                c.blob_state.read("health")
            else:
                with storage.transaction(False) as db:
                    db.execute("select id from users limit 1")
                    db.execute("select token from sessions limit 1")
            if len(c.D) == 3000 and len(c.R) == 120:
                return {
                    "status": "ready",
                    "restaurants": len(c.R),
                    "dishes": len(c.D),
                    "version": os.getenv("VERCEL_GIT_COMMIT_SHA", "local")[:8],
                }
        except (*storage.errors, HTTPException, httpx.HTTPError):
            log.error("readiness database failure")
        return JSONResponse({"status": "unavailable"}, 503)

    @app.middleware("http")
    async def requests(req, call_next):
        started = time.perf_counter()
        rid = secrets.token_hex(8)
        code = 500
        try:
            origin = req.headers.get("origin")
            allowed = os.getenv("PUBLIC_ORIGIN", "").rstrip("/")
            if origin and (
                origin != allowed
                if allowed
                else origin != str(req.base_url).rstrip("/")
            ):
                res = JSONResponse({"detail": "Origin rejected"}, 403)
            elif login_limited(req):
                res = JSONResponse(
                    {"detail": "Too many sign-in attempts. Try again in one minute."},
                    429,
                    headers={"Retry-After": "60"},
                )
            else:
                res = await call_next(req)
            code = res.status_code
            res.headers.update(
                {
                    "X-Request-ID": rid,
                    "Permissions-Policy": "camera=(), geolocation=(), microphone=(self)",
                    "Content-Security-Policy": "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'self'",
                    "X-Content-Type-Options": "nosniff",
                    "Referrer-Policy": "no-referrer",
                    "X-Frame-Options": "DENY",
                }
            )
            if req.url.path.startswith(("/api/", "/mcp", "/readyz")):
                res.headers["Cache-Control"] = "no-store"
            return res
        finally:
            log.info(
                json.dumps(
                    dict(
                        id=rid,
                        method=req.method,
                        route=getattr(req.scope.get("route"), "path", "unmatched"),
                        status=code,
                        headers_ms=round((time.perf_counter() - started) * 1000, 1),
                    )
                )
            )
