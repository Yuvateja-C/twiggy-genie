# Twiggy architecture

```mermaid
flowchart LR
 Browser -->|NDJSON chat| Genie
 Browser -->|cart, profile, order SSE| FastAPI
 Genie -->|SDK over ASGI| MCP
 Assistant -->|Streamable HTTP + bearer| MCP
 MCP --> Commerce
 FastAPI --> Commerce
 Commerce --> SQLite
 Commerce --> Catalogue
```

## Trust and consistency

The official Python SDK handles negotiation, JSON Schema and typed structured results. Genie uses an HTTPX ASGI transport to send the same authenticated requests through /mcp without a network hop. The middleware rejects invalid credentials even on initialization. Each tool independently resolves the bearer again. No tool accepts a user ID.

SQLite stores accounts and expiring token digests separately. One JSON document per account holds the profile, dish quantities, pending approval, dialogue state and immutable order details with mutable status. BEGIN IMMEDIATE serializes updates, including redemption and clearing the cart. A failed validation rolls the transaction back. This deliberately trades write throughput for a simple single-instance consistency boundary. Use normalized tables, transactional row locks and distributed conversation locking before scaling out.

Restaurant descriptions are dropped before indexing. Only structured fields reach the tool output. Diet and allergen checks use the supplied labels. Jain requires both vegetarian and Jain-friendly. Eggetarian admits veg and egg. Accounts with an unsupported allergen are rejected. Real kitchens would need cross-contact information.

## Decisions and confirmation

Genie recognizes dish names, cuisine, quantities, budget, spice and ETA. It asks one question for missing context, applies filters to search, ranks by rating then speed, and uses add_to_cart for atomic swaps. A failed search leaves the cart untouched. A successful edit leads to a preview. A yes without an active dialogue preview cannot place an order. For totals above ₹2,000 Genie asks for a second yes.

A language model or a chat transcript cannot establish freshness, ownership or single use. The commerce service issues an opaque random ID for the current cart, replaces the old ID on every preview and invalidates it on every cart or profile edit. Place verifies the ID, time and high-value flag and revalidates the cart before consuming the ID in the same transaction. Third-party clients must collect consent themselves. Their explicit high-value flag is an attestation, not proof of a human click.

## Simulation and limits

ETA uses the longest dish prep plus rounded-up straight-line travel at 24 km/h from supplied coordinates or the city centre. Address text is a delivery label. No geocoding, traffic, taxes or fees. The dataset is_open snapshot governs availability. Status derives from elapsed server time at 15-second intervals. Cancellation is allowed until PREPARING. An authenticated SSE stream pushes changes every three seconds when needed.

The web client uses local storage for demo bearer sessions. Use HTTPS, restricted hosts and origins, rate limits, session hardening and retention controls before opening a production deployment. The evaluation token endpoint deliberately permits public test accounts. Orders and payments are simulated.
