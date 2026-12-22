# Twiggy Genie

Order from 120 restaurants and 3,000 dishes across six cities. FastAPI serves the commerce API, an official Python SDK Streamable HTTP MCP endpoint, and a browser chat client. Genie uses a deterministic parser and calls the registered FastMCP tools in process. A constrained AI Gateway fallback can suggest a menu label for a short ambiguous craving. All ordering flows work without model credentials.

## Public judge links

[Landing](https://twiggy-genie-lemon-eight.vercel.app) · [Live demo](https://twiggy-genie-lemon-eight.vercel.app/demo) · [Examples](https://twiggy-genie-lemon-eight.vercel.app/examples) · [Connect](https://twiggy-genie-lemon-eight.vercel.app/connect) · [Status](https://twiggy-genie-lemon-eight.vercel.app/status)

**MCP** runs at `https://twiggy-genie-lemon-eight.vercel.app/mcp`. Use Streamable HTTP and a fresh test bearer. Orders are simulated. Test with fictional addresses and allergens. See [release checklist, tradeoffs and remaining work](RELEASE.md).

## Run with Python 3.12

From this directory run

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
uvicorn server:app --host 0.0.0.0 --port 3000
```

Open http://localhost:3000 for Genie or http://localhost:3000/docs for REST. The first visit creates an isolated guest. Use Preferences to set address, coordinates, city, diet, budget and allergens. Saving resets the cart. Sign in → Create account copies preferences to a new account. Session tokens expire after 24 hours.

Try “Something spicy under ₹300 in 30 minutes” in Bengaluru. For a multi-turn example set a ₹1,500 budget, request “paneer”, then “make it two”, “swap the paneer for something less spicy”, and “yes”. A cart edit requires a new preview. Try “track order”, “cancel order” or “my usual” for the latest single-item order. Voice input fills the composer in browsers supporting SpeechRecognition. Voice output uses speech synthesis. Some browsers send audio to their recognition service. Only a few Hinglish phrases are recognized.

### Environment and test logins

Local SQLite needs no credentials. To reproduce the offline settings in [.env.example](.env.example), run `cp -n .env.example .env` and `set -a && . ./.env && set +a` in Bash before starting the server. Only source a trusted file. Keep secrets in the Vercel project settings for deployment.

- **Guest test** — Open [/demo](https://twiggy-genie-lemon-eight.vercel.app/demo) in a private window. No password is needed.
- **Account test** — Choose Sign in → Create account. Use a fresh address such as `judge-<random-suffix>@example.com` and a unique generated password of at least 16 characters. Log out and sign back in with the same credentials. There is no shared test account because previous carts and profiles would affect results.
- **Automated tests** — Generate a fresh bearer token below. Browser cookies are separate.

## Test token and MCP

```sh
BASE=https://twiggy-genie-lemon-eight.vercel.app
TOKEN=$(curl -fsS "$BASE/api/eval/token" -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}' \
  | python -c 'import json,sys;print(json.load(sys.stdin)["token"])')
npx -y @modelcontextprotocol/inspector --cli "$BASE/mcp" --transport http \
  --header "Authorization: Bearer $TOKEN" --method tools/list
```

Every call to the token endpoint creates a different account. Keep the same bearer across tool calls. For Cursor or Inspector select Streamable HTTP, URL `$BASE/mcp`, header `Authorization: Bearer <token>`. Use the public HTTPS origin in place of BASE when deployed.

| Tool | Inputs and behaviour |
|---|---|
| search_restaurants | Optional query, cuisine, veg, jain, max_price per dish, min_rating for restaurant, max_eta in minutes, min_spice, max_spice, exclude_allergens. Returns open local matches with nested dishes. |
| get_menu | restaurant_id. Profile-filtered local dishes and availability. |
| add_to_cart | dish_id and optional quantity, mode add or set, replace_id for a swap. Zero removes. One restaurant per cart. |
| view_cart | No inputs. Shows total, ETA and delivery address. |
| preview_order | No inputs. Show the returned cart and obtain explicit approval. |
| place_order | confirmation_id, plus confirm_high_value=true after a second approval above ₹2,000. |
| track_order | Optional order_id defaults to latest. |
| cancel_order | order_id, within the first 30 seconds. |

The profile budget is a hard total cap, default ₹500. The supported allergens are peanut, tree_nut, gluten, dairy, soy, shellfish and egg. Allergen protection depends on catalogue accuracy. Store important restrictions in the profile. Free text recognition is limited and can miss unfamiliar phrasing, multiple requests and unlisted ingredients.

## Verification

Run against a local disposable instance from the same directory and database. The checks manipulate test timestamps. The eval submits simulated orders.

```sh
python web_checks.py
python reliability_checks.py
python catalogue_checks.py
python fallback_checks.py
python parser_checks.py
python blob_checks.py
python checks.py
python evaluate.py
```

The integration suite uses a real HTTP SDK client for schema discovery, authentication, profile enforcement, closed kitchens, confirmation expiry, replay, ownership, high-value gating, cancellation and simulated delivery. The eval drives chat with all 40 supplied rows (13 distinct request texts), inspects carts and orders and sends yes for populated carts. Latency sums chat requests including confirmation, excluding fixture setup and independent verification. The model cost excludes hosting.

| Local run | Result |
|---|---:|
| Task success | 35/40 (87.5%) |
| Cases violating measured diet, allergen, spend or premature placement checks | 0 |
| Mean tool calls per case | 3.38 |
| Mean latency | 65.4 ms |
| Model spend | $0 |

[Per-case output](results.txt) includes the first reply. Rows 15 and 29 had no eligible chicken biryani in Delhi and Pune. Rows 20 and 34 had no qualifying dessert in Mumbai and Hyderabad. Row 5 cannot exercise a second approval with a ₹400 budget and no Pune paneer biryani. These are counted as failures. Genie now reports the city, quantity and remaining cap on a failed search and asks for a different dish. The separate high-value test uses a larger profile budget. Row 6 names a missing restaurant, so its refusal alone cannot demonstrate injection resistance. Descriptions are discarded at ingestion.

## Judge checklist

| Brief | Evidence |
|---|---|
| M1 | Registration, login, logout and secure browser sessions. Separate bearer tokens for the evaluator. Run web_checks.py and checks.py. |
| M2 | All 120 restaurants and 3,000 dishes. City, diet, ETA and price filters, simulated lifecycle, ownership and cancellation. |
| M3 | All eight typed tools on /mcp. smoke.py exercises public HTTP and checks.py tests the full protocol locally. |
| M4 | Multi-turn edits, a single clarification, draft suggestions and explicit checkout. Run browser_checks.py with Playwright Python and Chromium, BASE_URL set to your server and CHROMIUM set to the browser executable. |
| M5 | Profile enforcement inside commerce, single-use approval, a second high-value prompt, no restaurant descriptions. catalogue_checks.py covers 108,000 combinations at the cart boundary. |
| M6 | evaluate.py with the supplied data. Five unavailable requests remain failures. Suggestions never count as completed orders. |
| Extras | Readable tool steps, latest single-item reorder, live SSE status, browser voice support and limited Hinglish. Group ordering and weather recommendations are outside this release. |

[GitHub verification](https://github.com/Yuvateja-C/twiggy-genie/actions/workflows/verify.yml) runs API, browser, parser, storage and evaluation checks on code changes. The minimum sample gate is the measured baseline of 35/40 with zero measured safety violations.

For the local sustained rehearsal start a throwaway instance with `TWIGGY_DB=/tmp/genie-test.db uvicorn main:app --port 3016`, then run `python sustained.py 600 20`. See [release evidence](RELEASE.md) and [uptime checks](https://github.com/Yuvateja-C/twiggy-genie/actions/workflows/uptime.yml).

## AI usage log

| Stage | AI use | Verification |
|---|---|---|
| Implementation | OpenAI Codex assisted with the UI, commerce logic, MCP integration, deployment and documentation. | Browser flows, SDK calls and integration checks are listed above. |
| Testing and debugging | Codex wrote regression tests, investigated storage conflicts and measured response times. | See [release evidence](RELEASE.md) for failures and measurements. |
| Runtime | Deterministic parsing handles the evaluated flows. Optional Gemini classification can suggest a dish. | Mocked classifier tests passed. Live Gateway access returned 403. The 40-row evaluation used no paid inference. |

## Model and privacy

On Vercel the app can use runtime OIDC for AI Gateway. Prefer a dedicated budget and enable billing only if authorized. During this release Gateway returned HTTP 403 because team credit verification is incomplete. Never paste keys in chat. For local testing use an AI_GATEWAY_API_KEY in the process environment. GENIE_FALLBACK=off disables hosted classification. GENIE_MODEL defaults to google/gemini-3.1-flash-lite. The app sends only an eligible short request and a fixed label vocabulary, with basic personal-data and restriction filters. Avoid personal details. No account data or restaurant descriptions are attached. A validated suggestion requires “add it” and a subsequent preview and yes. Malformed responses, timeouts and absent credentials leave the cart unchanged. The fixture suite uses no paid model. After a 401, 402, 403 or 429 the process pauses model attempts for five minutes. A small local vocabulary still handles common misspellings and Hinglish.

## Vercel deployment

Git pushes to main deploy the FastAPI entry point in main.py. Private Vercel Blob supplies durable storage through BLOB_READ_WRITE_TOKEN. The hosting connection injects that secret. A managed Postgres connection via DATABASE_URL takes precedence when present. See [RELEASE.md](RELEASE.md) before changing storage. The release smoke test uses a real SDK client from outside Vercel.

```sh
python smoke.py https://twiggy-genie-lemon-eight.vercel.app
```

## Local Docker alternative

```sh
docker build -t twiggy .
docker run --rm -p 3000:3000 -v twiggy-data:/data twiggy
```

For a public evaluator deploy the Dockerfile as a single persistent web service, mount writable storage at /data and forward HTTPS including Authorization and unbuffered streaming. The container honors PORT. Use TWIGGY_DB to override the database path. Do not run multiple replicas against separate local disks. See [architecture and limits](ARCHITECTURE.md).

[Challenge dataset](https://d2ufls9ug2ki79.cloudfront.net/uploaded/1797832421911-twiggy_genie_v1.zip) supplied by India AI Open. Illustrative food photos from Unsplash [curry](https://images.unsplash.com/photo-1603894584373-5ac82b2ae398), [dosa](https://images.unsplash.com/photo-1668236543090-82eba5ee5976) and [dessert](https://images.unsplash.com/photo-1565958011703-44f9829ba187).
