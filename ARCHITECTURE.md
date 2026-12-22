# Twiggy architecture

```mermaid
flowchart LR
 Browser -->|NDJSON chat| Genie
 Browser -->|cart, profile, order SSE| FastAPI
 Genie -->|FastMCP tool dispatch| MCP
 Assistant -->|Streamable HTTP + bearer| MCP
 MCP --> Commerce
 FastAPI --> Commerce
 Commerce --> Storage
 Storage -->|Vercel| PrivateBlob
 Storage -->|optional| Postgres
 Storage -->|local| SQLite
 Commerce --> Catalogue
```

## Data model and trade-offs

- The read-only catalogue maps each restaurant to its dishes by restaurant ID. Prices, dietary labels and allergens come from the catalogue.
- One account owns a profile, cart, conversation state, checkout confirmation state and order history. SQL stores this state in `users.state` and links expiring sessions through `sessions.uid → users.id`. The private Blob adapter stores account and session information together.
- A single account snapshot makes each cart and checkout update atomic. Concurrent edits can require a refresh, and large order histories increase write size. Separate order rows would improve reporting at the cost of a migration and multi-row transactions.

## Trust and consistency

The official Python SDK handles negotiation, JSON Schema and typed structured results. Genie calls FastMCP.call_tool with a request-scoped identity and consumes the SDK-validated structured output. The identity is reset in a finally block. This removes a per-turn protocol handshake. External assistants still use /mcp with authentication at initialization and tool execution. No tool accepts a user ID.

The deployed app runs in Mumbai on Vercel. Private Blob holds one object per account, addressed by a random guest ID or a digest of a normalized email. The bearer includes an account locator and a random secret. Authentication compares the full token digest and expiration against the private object. The server uses Vercel Blob API v13, private cache-bypassed reads with identity encoding and conditional writes with X-If-Match. Stale versions fail closed. The app never returns storage credentials. Chat runs the actual MCP tools against a private per-turn draft, then publishes the cart, memory and order history in a single conditional write before reporting success. A failed tool discards its draft. External MCP calls commit independently. Concurrent turns can conflict. Refresh and preview again before proceeding.

An optional pooled Postgres backend uses the schema in schema.sql. Local development uses SQLite with write-ahead logging. The SQL adapters release the connection after reading and commit with a conditional update against the original state and a still-valid session. They keep no database lock across model calls. The same per-turn draft handles SQL and Blob. Invalid changes roll back without affecting the live state. Switching adapters requires an explicit migration.

Restaurant descriptions are dropped before indexing. Only structured fields reach the tool output. Diet and allergen checks use the supplied labels. Jain requires both vegetarian and Jain-friendly. Eggetarian admits veg and egg. Accounts with an unsupported allergen are rejected. Real kitchens would need cross-contact information.

## Decisions and confirmation

Genie recognizes dish names, cuisine, quantities, budget, spice and ETA. It asks one question for missing context, applies filters to search, ranks by rating then speed, and uses add_to_cart for atomic swaps. A failed search leaves the cart untouched. A successful edit leads to a preview. A yes without an active dialogue preview cannot place an order. For totals above ₹2,000 Genie asks for a second yes.

A language model or a chat transcript cannot establish freshness, ownership or single use. The commerce service issues an opaque random ID for the current cart, replaces the old ID on every preview and invalidates it on every cart or profile edit. Place verifies the ID, time and high-value flag and revalidates the cart before consuming the ID in the same transaction. Third-party clients must collect consent themselves. Their explicit high-value flag is an attestation, not proof of a human click.

## Simulation and limits

ETA uses the longest dish prep plus rounded-up straight-line travel at 24 km/h from supplied coordinates or the city centre. Address text is a delivery label. No geocoding, traffic, taxes or fees. The dataset is_open snapshot governs availability. Status derives from elapsed server time at 15-second intervals. Cancellation is allowed until PREPARING. The demo starts an authenticated SSE stream for an active order. It checks every three seconds for up to 42 seconds, then reconnects if the order is still active.

The web client uses a 24-hour HTTP-only SameSite Strict session cookie with Secure on Vercel, same-origin checks and a required custom header. External MCP calls require Authorization and ignore browser cookies. Browser logout revokes the session and clears the cookie. Sign-in is burst limited per process. Use shared edge limits, automated cleanup and a retention policy before broader traffic. The evaluation token endpoint deliberately permits public test accounts. Orders and payments are simulated.


## Model authority and error recovery

The optional model emits one JSON field constrained to an existing label or unknown. It never sees a tool definition, secret, catalogue description, cart, profile or order. The typed parser rejects additional fields. A three-second timeout and a per-instance pause after authorization or quota failures limit latency. Alternative dishes and model proposals require a separate add instruction. Every mutation goes through the same tools. The browser renders only friendly step labels and the returned cart snapshot.

Transient storage failures trigger a version check. If the exact desired result is already present, the operation succeeded. If a competitor changed the record, the writer fails with a conflict. Otherwise it can retry the identical conditional bytes at most twice. A failed or disconnected chat response should be reconciled against the cart and order history. Never automatically repeat checkout.
