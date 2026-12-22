"""Private Vercel Blob API v13. One conditional object write per state change."""

import hashlib, json, os, re, secrets, time
from contextlib import contextmanager
import httpx
from fastapi import HTTPException

token = os.getenv("BLOB_READ_WRITE_TOKEN")
client = httpx.Client(
    timeout=7,
    headers={"Authorization": f"Bearer {token}", "Accept-Encoding": "identity"},
)


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


def read(key):
    store = token.split("_")[3].lower()
    r = client.get(
        f"https://{store}.private.blob.vercel-storage.com/genie/v1/{key}.json?cache=0"
    )
    if r.status_code == 404:
        return None, None
    if r.status_code != 200 or not r.headers.get("etag"):
        raise HTTPException(503, "Storage read unavailable")
    return r.json(), r.headers["etag"]


def save(key, data, etag=None):
    headers = {
        "x-api-version": "13",
        "x-vercel-blob-access": "private",
        "x-add-random-suffix": "0",
        "x-allow-overwrite": "1" if etag else "0",
        "x-content-type": "application/octet-stream",
    }
    if etag:
        headers["x-if-match"] = etag
    # Never repeat a checkout. Only resend the exact same bytes if the
    # observed version is still current. A lost success response is recoverable.
    body = json.dumps(data).encode()
    for attempt in range(3):
        try:
            r = client.put(
                "https://vercel.com/api/blob/",
                params={"pathname": f"genie/v1/{key}.json"},
                headers=headers,
                content=body,
            )
            if r.status_code not in (502, 503, 504) or attempt == 2:
                break
        except httpx.TransportError:
            if attempt == 2:
                raise HTTPException(
                    503, "Storage unavailable. Please check your orders."
                )
        time.sleep(0.12 * (2**attempt))
        observed, version = read(key)
        if observed == data:
            return
        if version != etag:
            raise HTTPException(409, "Your cart changed. Please review it again.")
    if r.is_error:
        import logging

        logging.getLogger("uvicorn.error").warning(
            "blob write failed status=%s weak_validator=%s size=%s",
            r.status_code,
            bool(etag and etag.startswith("W/")),
            len(json.dumps(data)),
        )
    if r.status_code in (409, 412) or (
        r.is_error
        and any(x in r.text.lower() for x in ["precondition", "already exists"])
    ):
        raise HTTPException(
            409, "Account already exists or cart changed. Refresh before retrying."
        )
    if r.is_error:
        raise HTTPException(503, "Storage write unavailable")


def account(p, email, password, login):
    key = digest("email:" + email) if email else secrets.token_hex(32)
    data, etag = read(key) if email else (None, None)
    salt = data["salt"] if data else secrets.token_hex(16)
    pw = (
        hashlib.scrypt(password.encode(), salt=salt.encode(), n=16384, r=8, p=1).hex()
        if password
        else ""
    )
    if login:
        if not data or not secrets.compare_digest(pw, data["pw"]):
            raise HTTPException(401, "Invalid credentials")
    elif data:
        raise HTTPException(409, "Email already registered")
    else:
        data = dict(
            salt=salt,
            pw=pw,
            sessions={},
            state=dict(
                profile=p.model_dump(),
                member=bool(email),
                cart={},
                orders={},
                pending=None,
            ),
        )
    data["state"]["member"] = bool(email)
    bearer = key + "." + secrets.token_urlsafe(32)
    data["sessions"] = {k: v for k, v in data["sessions"].items() if v > time.time()}
    data["sessions"][digest(bearer)] = time.time() + 86400
    save(key, data, etag)
    return {"token": bearer}


@contextmanager
def state(auth, logout=False):
    match = re.fullmatch(r"Bearer ([a-f0-9]{64})\.[A-Za-z0-9_-]{43}", auth)
    if not match:
        raise HTTPException(401, "Bearer token required")
    key = match[1]
    data, etag = read(key)
    sid = digest(auth[7:])
    if not data or data["sessions"].get(sid, 0) <= time.time():
        raise HTTPException(401, "Invalid session")
    before = json.dumps(data)
    yield data["state"]
    if logout:
        del data["sessions"][sid]
    if json.dumps(data) != before:
        save(key, data, etag)


class Turn:
    """A chat turn edits one private snapshot. Publish once after all tools finish."""

    def __init__(self, auth, transaction=state):
        self.auth = auth
        self.transaction = transaction(auth)
        self.data = self.transaction.__enter__()

    @contextmanager
    def edit(self, auth):
        if not secrets.compare_digest(auth, self.auth):
            raise HTTPException(401)
        draft = json.loads(json.dumps(self.data))
        yield draft
        self.data.update(draft)

    @contextmanager
    def single(self, auth):
        """Commit one external tool before its result is returned to the SDK."""
        with self.edit(auth) as draft:
            yield draft
        self.transaction.__exit__(None, None, None)

    def commit(self, memory):
        self.data["memory"] = memory
        self.transaction.__exit__(None, None, None)
