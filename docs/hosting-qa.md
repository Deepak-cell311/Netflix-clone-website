# StreamShelf ASGI candidate: measured local QA, 28 December 2026

Base main: 2d1763275d040859c30cb48c5fdcd3c5f6ef4186. No remote commit or deployment was made. All fixtures fictional. The hosted candidate preserves the original UI and ranker. The new FastAPI routes use a dedicated schema and expiring hashed guest token. No trained AI is claimed.

Final command: `python -m unittest discover -s tests -v` using supplied disposable localhost PostgreSQL URL, Python 3.12, FastAPI 0.141.1, psycopg 3.3.4 / libpq 18, uvicorn 0.52.1 and embedded PostgreSQL 19 beta executable. Real database TCP loopback, not a mock. Result: **17/17 passed in 5.049 seconds**. Future CI PostgreSQL 17 is configured, not executed remotely.

| Exact unittest | Expected behavior | Actual |
|---|---|---|
| test_api.ApiTests.test_catalog_search | Eight titles, genre filters and empty unmatched query | PASS |
| test_api.ApiTests.test_cookie_hashed_and_static_allowlist | HttpOnly/SameSite hash and deny file reads | PASS |
| test_api.ApiTests.test_guest_isolation_idempotency_and_recommendation | Two guests independent, save idempotent, similar item first | PASS |
| test_api.ApiTests.test_health | Original SQLite health 200 | PASS |
| test_api.ApiTests.test_invalid_requests | Reject malformed fields/types/title | PASS |
| test_api.ApiTests.test_long_query_rejected | Overlength query rejected | PASS |
| test_api.ApiTests.test_persistence_after_restart | Saved item persists original server restart | PASS |
| test_api.ApiTests.test_uninitialized_guest_and_foreign_origin_denied | No guest mutation or cross-origin write | PASS |
| test_asgi.HostingConfig.test_hosted_no_database_fails_closed | 503 health/me; no cookie when hosted DB missing | PASS |
| test_asgi.PostgreSQLContract.test_health_static_search | Real DB schema health, CSS/JS app root, exact path exclusions and search | PASS |
| test_asgi.PostgreSQLContract.test_origin_and_payload | Missing or cross-origin guest, invalid body/type and oversized body denied | PASS |
| test_asgi.PostgreSQLContract.test_persistence_and_expiry | Hashed cookie row, persistence across app recreation, expired token rejects mutation and rotates | PASS |
| test_asgi.PostgreSQLContract.test_session_and_ranking | Secure cookie, no-store, isolated lists, idempotent saves, ranking and remove | PASS |
| test_asgi.SQLiteContract.test_health_static_search | Same read contract with local SQLite | PASS |
| test_asgi.SQLiteContract.test_origin_and_payload | Same validation/authorization contract with SQLite | PASS |
| test_asgi.SQLiteContract.test_persistence_and_expiry | Same hash, persistence/expiry/rotation contract with SQLite | PASS |
| test_asgi.SQLiteContract.test_session_and_ranking | Same guest and ranking contract on SQLite | PASS |

Real browser command: `python tests/browser_asgi.py` with disposable PostgreSQL + headless Chromium. Actual 390px browser through Uvicorn: 8 cards, sci-fi search 2, save Orbit Nine, Signal Falls ranked first, reload retained item, second guest empty, remove item, no horizontal overflow. All passed. Health 200 and actual GET assets / POST watchlist HTTP 200. JS syntax `node --check app/app.js` passed.

Harness findings: first PG startup socket failed due to sandbox restriction; reran PostgreSQL using TCP loopback with Unix sockets disabled. First Chromium executable path was a shell wrapper without its underlying executable. Temporary headless Chromium package used for final passing real browser run. One FastAPI/Starlette TestClient httpx deprecation warning. No live Vercel build, HTTPS/CA handshake, Neon connection, real cloud DNS, free quotas, actual PostgreSQL 17 workflow or external deployment verified. Local PostgreSQL test exercised plain TCP only; hosted application explicitly forces verify-full certificate/hostname validation. Prior Vercel URL had returned DEPLOYMENT_NOT_FOUND; must not describe this candidate as hosted. No real customer data, payment or streaming.
