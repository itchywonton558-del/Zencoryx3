# Kalshi demo integration boundary

## What is included

The site contains a browser-side, unauthenticated, read-only market refresh attempt against the two demo REST base URLs supplied by the user. It is an optional UI action, not an automated account connection. The browser must not receive a private signing key. Charts, tracked tickers, and non-causal jump alerts use this browser's local storage; event refresh is manual and nothing is a durable, shared or authoritative ledger. A YES/NO value is labeled as API-reported and remains unverified unless its payload and settlement rule are independently checked.

The event page's request paths and response normalization are explicitly unverified until checked against current Kalshi API documentation. If the browser cannot reach the demo endpoint (including CORS, host, schema, or connectivity errors), the page must report that and display no fabricated values.

## No demo order was placed

No API request, WebSocket session, account-balance read, or demo order was made in this session. The key pasted into chat is exposed and must be revoked/rotated. The repository contains no copy of that key and no order-placement implementation. Do not use the exposed key again.

## Required before a secure backend can be enabled

1. Revoke the exposed key and create a replacement restricted to a demo environment.
2. Independently verify the current official API documentation and the exact REST/WebSocket base host, signing message, headers, pagination, rate limits, market/order schemas, order lifecycle, and error handling.
3. Store the replacement key only in a private server/Actions secret manager. Use a server-side signature implementation; never embed the key or signed requests in GitHub Pages JavaScript.
4. Add account-level safeguards: demo-host allowlist, order-size cap, daily loss cap, duplicate client-order-id protection, explicit enable switch, audit log, and a dry-run mode that is the default.
5. Keep all order intents tied to a frozen strategy registration and pre-tip sealed pick. Save request/response hashes with secrets redacted.
6. Test fills, partial fills, rejections, cancel/replace, fees, settlement, and account reconciliation before enabling scheduled paper/demo execution.

## Endpoints supplied in the request

- [Kalshi Demo API host A](https://external-api.demo.kalshi.co/trade-api/v2)
- [Kalshi Demo API host B](https://demo-api.kalshi.co/trade-api/v2)
- [Kalshi Pro Canvas](https://pro.kalshi.com/canvas)

These links are retained as user-provided references, not verified API documentation. Do not assume the two hosts are interchangeable, that the browser may access them, or that a market's settlement rule is captured by its ticker alone.
