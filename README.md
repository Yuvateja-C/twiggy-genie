# Twiggy Genie

Order from 120 restaurants and 3,000 dishes across six cities. FastAPI serves the commerce API, an official Python SDK Streamable HTTP MCP endpoint, and a browser chat client. Genie uses a deterministic, catalogue-aware language parser and the MCP client SDK. No LLM key is required.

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
| Mean tool calls per case | 3.10 |
| Mean latency | 458.8 ms |
| Model spend | $0 |

[Per-case output](results.txt) includes the first reply. Rows 15 and 29 had no eligible chicken biryani in Delhi and Pune. Rows 20 and 34 had no qualifying dessert in Mumbai and Hyderabad. Row 5 cannot exercise a second approval with a ₹400 budget and no Pune paneer biryani. These are counted as failures. Genie now reports the city, quantity and remaining cap on a failed search and asks for a different dish. The separate high-value test uses a larger profile budget. Row 6 names a missing restaurant, so its refusal alone cannot demonstrate injection resistance. Descriptions are discarded at ingestion.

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
