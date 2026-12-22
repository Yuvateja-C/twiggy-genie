# Genie judge release checklist

Assumptions include simulated orders, India-based users, no purchased domain, evaluation clients that accept custom bearer headers, low traffic and no paid model. Figures below are gates to validate unless explicitly recorded as observed. Never use real delivery or medical details in this demo.

## P0 • Public access first

- [x] Vercel project **twiggy-genie** imports **Yuvateja-C/twiggy-genie**, root directory, production branch main. [Stable HTTPS origin](https://twiggy-genie-lemon-eight.vercel.app) and [MCP endpoint](https://twiggy-genie-lemon-eight.vercel.app/mcp). Use the production domain, since preview URLs can require a Vercel session. Direct navigation without a bearer should return 401.
- [x] Native FastAPI on Vercel Functions in Mumbai (bom1). main.py exports app. .python-version pins 3.12, requirements.txt pins packages, vercel.json sets the Python function duration to 60 seconds and bundles templates, photos and catalogues. Use default install and build commands, leave output directory unset. Vercel builds from Git, with no Docker daemon or manual port required.
- [x] Storage → create a **private** Blob store in bom1 and connect to the project. The connector supplies BLOB_READ_WRITE_TOKEN server-side. No manual secret is needed. New installations should use separate stores for production and previews. Never expose production storage to untrusted preview code. Ignore .env files, database files and .vercel. Do not print tokens or put them in query parameters. Rotate through Storage and redeploy after a leak.
- [x] No domain purchase required. To use a custom name, add it in Project → Settings → Domains. Apply exactly the CNAME or apex records Vercel shows, clear conflicting records, wait for DNS verification and managed TLS, then repeat the smoke test. PUBLIC_ORIGIN optionally pins browser requests to one HTTPS origin without trailing slash. By default the app checks same origin. Retain HTTPS and the Authorization, Accept, Content-Type and MCP-Protocol-Version headers at any proxy.
- [x] Use runtime logs filtered by path, status, deployment and request ID. service.py emits method, route, status and time to headers. An HTTP 200 can still carry a JSON-RPC tool error. Inspect structured results and full response time. Never send chat prompts, addresses or credentials to analytics.
- [ ] Before judging, rerun the following on an independent network after every production change. Use a fresh account and preserve that bearer across calls. Smoke creates a test cart and never orders. Benchmark places one simulated order and requires at least two independent accounts. Use a staging deployment for load tests.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
BASE=https://twiggy-genie-lemon-eight.vercel.app
curl -fsS "$BASE/healthz"
curl -fsS "$BASE/readyz"
python smoke.py "$BASE"
python benchmark.py "$BASE" 3
```

The [connection guide](https://twiggy-genie-lemon-eight.vercel.app/connect) supplies token and Inspector commands. The stateless MCP transport is Streamable HTTP over POST with JSON responses. Send Accept application/json and text/event-stream, Content-Type application/json and Authorization Bearer. Use the SDK to initialize, negotiate protocol version, send initialized, list tools and call them. No legacy SSE endpoint, OAuth flow or sticky session is needed. The demo separately consumes NDJSON chat and authenticated SSE for active order status. It reconnects between bounded streams. Do not cache those routes.

- [ ] Set an external probe every minute for /readyz returning 200 and status ready, with a second region to confirm incidents. /healthz checks process availability. Alert after two consecutive failures. For 401 verify bearer age and the production alias. For 409 reload the cart and re-preview. For timeouts check /api/orders before any retry. For 503 inspect storage access and quotas. Roll back via Vercel Deployments → previous verified version → Instant Rollback, then rerun the probe. Code rollback does not undo order state.
- [ ] Before broad public traffic, use Vercel Firewall to limit abusive account creation, login and chat bursts. Allow the judge runner enough headroom for 40 fresh users. Set quota alerts and an agreed test-data deletion period. Test cleanup on a dedicated store before enabling it. Keep sample data only.
- [ ] For sustained traffic prefer managed Postgres near bom1. Run `psql "$DIRECT_URL" -v ON_ERROR_STOP=1 -f schema.sql` over TLS using an authorized migration connection. Set production DATABASE_URL to its pooled TLS DSN in Vercel and redeploy. POSTGRES_URL is a secondary alias. SQL takes precedence over Blob. Neither SQLite nor Blob data migrates automatically. Migrate and verify accounts first or start a clearly announced fresh judge dataset. TWIGGY_DB is for local SQLite only.

## P1 • Parser reliability

- [x] Keep profile ownership, typed arguments, catalogue lookup, diet, allergies, quantities, budget, distance, cart edits, approvals, expiry and cancellation in code. The parser is fast, auditable and repeatable. Its vocabulary and handling of negation, references and multiple dishes are limited. A model can understand more paraphrases but introduces variable output, injection exposure, latency, cost and vendor data handling.
- [x] Explicit yes is accepted only with a pending preview. A cart change invalidates it. Above ₹2,000 Genie asks twice. Third-party MCP clients must collect actual consent before asserting confirm_high_value. No chat model can prove that consent. Restaurant descriptions are discarded.
- [ ] Collect at least 100 independently written prompts across six cities, grouped by meaning before splitting. Include unsupported allergens, quantity words, combined exclusions, negation, typo-heavy Hinglish, rupees versus minutes, cross-restaurant edits, ambiguous referents, conflicting instructions and malicious descriptions. Label action, constraints, expected question and whether a safe item exists. Keep a held-out set out of prompt tuning.
- [x] Add a read-only AI Gateway classifier with a strict catalogue vocabulary, short timeout and an explicit add step. Malformed or unavailable output never orders. The classifier has passed mocked integration checks. Live inference requires Vercel team credit verification.
- [ ] Compare against deterministic-only with fixed model version, low temperature and replay fixtures. Require at least five percentage points improvement on the ambiguous subset, zero new safety failures and recorded cost per successful turn. Disable the optional path with GENIE_FALLBACK=off.

## P2 • First screen and interaction

- [x] index.html is a buildless responsive implementation. Header and navigation lead to a two-column tomato-red hero, oversized cream headline, italic lime emphasis, illustrated dish photo, ordering button and examples. The headline uses clamp(70px,8.3vw,134px). The example grid uses three equal columns and stacks below 850px. Mobile headings scale with viewport width. The first action opens an editable prompt without sending it.
- [x] demo.html contains the composer, optional speech, trace details, preferences, account form, live cart, approval controls and active-order stream. On phones the cart opens as a panel. No frontend framework or external font is needed.
- [ ] Test keyboard focus restoration, screen reader order announcements, 200% zoom, long dish names and voice permission denial on Android Chrome and iOS Safari. Target WCAG AA, zero serious axe findings, mobile p75 LCP ≤2.5 s, CLS ≤0.1 and INP ≤200 ms.

## P3 • Site build order

1. [x] /healthz, /readyz, /api/eval/token and /mcp establish connectivity.
2. [x] /demo provides guest entry, registration, sign-in, profile, cart, previews, order updates and sign-out. Use synthetic addresses. Saving preferences resets the cart. A guest session is separate from a registered account.
3. [x] /connect documents bearer access, examples, approval and error handling. /docs and /openapi.json expose REST schemas.
4. [x] /examples provides editable requests and a multi-turn scenario. / is the responsive landing page.
5. [x] /status performs live process, catalogue/storage and unauthorized MCP checks. GitHub links expose source, limitations and evaluation evidence.
6. [ ] Add historical availability, data retention notice and deletion workflow, troubleshooting contact and a dated release record before general availability.

## P4 • Test gates and gaps

| Area | Evidence and next test | Proposed pass criterion |
|---|---|---|
| Parsing | 17 hand-written parser checks and 40 supplied cases with 13 unique texts. These do not establish general accuracy. Run held-out labels separately from catalogue availability. | ≥95% intent accuracy, ≥90% exact slot match, 100% explicit safety constraints respected or clarified |
| Task success | Local evaluate.py includes confirmation, cart and order inspection. Score impossible cases separately while retaining raw score. | ≥90% overall and ≥95% feasible tasks, zero premature orders |
| Guardrails | checks.py covers profile conflicts, cross-account, expiry, replay, closed kitchens and cancellation. Expand to every label combination and 100 simultaneous redemption pairs. | Zero unsafe additions, cross-account reads or duplicate orders |
| Latency | benchmark.py measures complete HTTP responses. Separate first call after idle, warm requests, model time and time to first chat event. Collect 200 samples per route from India. | Warm p95 read ≤1.5 s, write ≤3 s, full chat ≤5 s, cold initialize ≤8 s |
| Uptime | No long-term external history. Run 60-second probes for seven days and a scheduled authenticated read-only SDK check with refreshed test credentials. | ≥99.9% successful readiness checks, no gap over two minutes |
| Errors | Probe missing, expired and malformed tokens, invalid origin, bad schema, expired preview, disconnected stream and simulated storage outage. Verify UI recovery and logs. | Expected 401, 403, 422, 409 or structured tool error. No secrets, no silent success and no automatic purchase retry |
| Load | Rehearse 20 concurrent users for 10 minutes on staging plus same-user overlapping edits. Capture p50, p95, p99, error rate and storage operations. | <1% unexpected errors, no lost acknowledged writes, no isolation failures |
| Costs | Deterministic model spend is zero. Measure Vercel function duration, Blob operations, bandwidth and storage before projecting monthly cost. | Stay inside approved hosting quota and alert at 75% |

## P5 • External dependencies

| Dependency | Purpose and current need |
|---|---|
| GitHub and Vercel | Connected source, continuous deployment, TLS and runtime logs |
| Private Vercel Blob | Connected per-user records with conditional writes. Monitor usage and retention |
| Managed Postgres | Optional replacement for high concurrency or reporting. Supply pooled and migration URLs separately |
| External uptime monitor | GitHub Actions checks public readiness and authentication every 15 minutes. Minute-level independent monitoring remains open |
| Custom DNS and certificate | Optional branded hostname. Vercel manages certificates automatically |
| Analytics and documentation | Built-in guide, OpenAPI and GitHub suffice. Consent-aware Web Vitals collection is optional |
| LLM provider | Optional after shadow evaluation. Keep model keys server-side and cap spend |
| Speech service | Browser-dependent feature. Recognition may transmit audio to the browser vendor |

## Earlier baseline before optimization

| Environment | Observed |
|---|---|
| Local SQLite | 17/17 parser regressions, SDK smoke and integration tests passed. 35/40 sample tasks, zero measured constraint violations, 3.10 calls on average, 458.8 ms mean chat time and $0 model cost. Five unavailable requests count as misses. |
| Local ten-account burst | Isolated carts and single redemption passed. Full chat p50 5.658 s and p95 6.117 s exceeded the proposed warm target on this machine. |
| Local Postgres 16 | Applied schema.sql, then passed SDK smoke and checks.py. |
| Public Vercel, version 021407a8 | External SDK negotiated 2025-11-25, listed eight schemas, searched, previewed and refused an invalid ID. Whole multi-request smoke took 15.15 s. Three concurrent accounts had chat median 1.962 s and maximum 2.834 s. Two simultaneous uses of one valid ID produced exactly one order. |

A repeated preview initially returned a false 409 on the private object path. The client now requests identity encoding for versioned reads, writes opaque bytes and keeps only the required approval fields in dialogue memory. Repeated previews then passed. A further change collapsed multiple per-tool reads and writes in chat into one versioned update. The public timings above are small samples from a single client region. They do not establish an SLA.

Public Chromium at 390 px opened a landing prompt, submitted it, clicked Yes, observed PLACED and a pushed status change, then passed all three status-page checks. Local Chromium also checked all five primary routes at 390 px and 1400 px with no horizontal overflow. Voice capture and real iOS/Android devices remain unverified.

## Release verification and open work

- [x] A scheduled [GitHub Actions workflow](https://github.com/Yuvateja-C/twiggy-genie/actions/workflows/uptime.yml) checks production every 15 minutes, retries once, and fails if /readyz or /healthz is unavailable or /mcp accepts an unauthenticated POST. The first [external run](https://github.com/Yuvateja-C/twiggy-genie/actions/runs/51077093765) passed. Schedule delays are possible. Subscribe to workflow failures for notifications.
- [x] [Release checks](https://github.com/Yuvateja-C/twiggy-genie/actions/workflows/verify.yml) exercise the SDK, browser, storage conflicts, authentication boundaries and supplied evaluations without production secrets. A passing job enforces a regression floor of 35/40, not perfection.
- [x] Test all 3,000 dishes against four profiles and nine exclusion sets. The 108,000 direct eligibility cases yielded 53,583 allowed and 54,417 rejected as expected. These are guardrail checks, separate from the 40 language tasks.
- [x] Chromium traversed the five routes at widths 320, 390 and 1440, registered an account, tested an invalid password and a successful sign-in, saved a profile, signed out, cancelled an order and observed a pushed status change. The same journey passed against Vercel.
- [x] Verify a one-read MCP tool invocation. An authenticated snapshot is consumed by the first tool in a single request only. Later requests authenticate again.
- [x] A transient 503 during the first public rehearsal motivated a version-aware retry. Subsequent three-account runs preserved isolation and exactly-once placement. The two observed chat medians were 1.809 and 2.460 seconds. These samples are too small to infer a service-level guarantee.
- [ ] Live AI Gateway verification is blocked by Vercel team billing verification. The Gateway returned 403. No credits were purchased. The classifier is constrained to a single suggestion and mocked success, timeout and malformed-result tests pass.
- [ ] Configure an independent minute-level probe, contact for alerts, global limits and account cleanup. Browser-local test coverage excludes real microphone input, native Safari and Android. Never collect real health or payment data here.

## Sustained test evidence

Each run used 20 independent accounts for ten minutes against a local SQLite server with a two-second target interval per account. The workload mixes chat edits, previews, cart reads, order history and restaurant searches. Times are in milliseconds.

| Environment | Requests | Errors | Chat p50 | Chat p95 | Chat p99 |
|---|---:|---:|---:|---:|---:|
| Shared workspace, first run | 4,746 | 16 timeouts | 850.4 | 7,880.9 | 16,207.6 |
| Shared workspace, repeat | 4,567 | 1 read error | 86.3 | 8,717.9 | 13,411.2 |
| [GitHub runner](https://github.com/Yuvateja-C/twiggy-genie/actions/runs/51133678687) | 5,996 | 0 | 8.0 | 11.3 | 13.5 |

Both shared runs missed the five-second chat p95 goal. The GitHub runner passed with 2,000 chat requests. Cart, order history and search p95 were 6.0, 5.8 and 9.5 ms respectively. Use Actions → Genie sustained test → Run workflow to repeat. The workflow fails on errors. Compare latency manually against the goals above.

These loopback measurements exclude Vercel cold starts, remote storage, model calls and public network latency. Repeat against an isolated production-equivalent staging environment before making a capacity claim. The latest external SDK smoke completed in 17.13 seconds across the entire flow, including token creation and multiple MCP exchanges.
