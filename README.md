# Screenshot capturing the appearance of a website.

![image](https://github.com/Deepak-cell311/Netflix-clone-website/assets/133989782/b95e67fb-8387-4874-ad6d-222ca51d3aa0)

## StreamShelf — full-stack catalog prototype (local)

A fictional, independently branded catalog application built from the previous static-clone project. The new local entry point serves only the synthetic demo UI and its API; historical landing-page files remain in the repository for reference. No actual video streaming, protected media, external API or payment feature is provided.

### Run

Python 3.10+ (standard library only).
```bash
python server.py
```
Open **http://127.0.0.1:8000**. On Windows PowerShell use `py server.py` if python is unavailable.

- Search titles / genres / summaries using the real HTTP API.
- Save/remove titles using an isolated, persistent guest session. Watchlists are stored in SQLite; separate browsers have independent guest lists.
- Content-based recommendations rank by saved genre frequency, then year/title ID. This is an explainable heuristic, not a trained ML model or a generative AI API.
- All posters are CSS-generated. All title descriptions are original fictional examples.
- Stop the server with Ctrl+C. Test using `python -m unittest discover -s tests -v`.
- Default database: `streamshelf.sqlite3` (ignored by Git); override with `python server.py --db path.sqlite3 --port 8080`.

### Architecture and limits

Same-origin browser JavaScript → Python threaded HTTP server → SQLite watchlist database. Random 256-bit guest token is stored as a hash server-side, cookie is HttpOnly and SameSite Strict. Write endpoint requires same-origin JSON. Exact asset allowlist prevents direct serving of source/database files and the historical landing page.

This is local loopback HTTP only (`127.0.0.1`), not an internet-facing production hosting stack. Guest identity is tied to the browser cookie and not an account login. Account auth, credential recovery, expiry/cleanup, HTTPS, rate limits and streaming licenses are outside this first slice. Do not expose the demo server directly to the internet.

### Verification and example flow

| Action | Example | Observed behavior |
|---|---|---|
| Discover | Search `sci-fi` | Orbit Nine and Signal Falls |
| Save | Save Orbit Nine | Appears in the guest's watchlist |
| Recommend | Saved Orbit Nine | Signal Falls ranks first, same genre |
| Reload | Refresh page | Saved title remains |
| Isolate | Open another browser/private session | Guest watchlist starts empty |
| Remove | Remove Orbit Nine | Watchlist updates; recommendations recalculate |

HTTP routes:

- `GET /api/health`: confirms database query.
- `GET /api/catalog?q=sci-fi`: returns matching synthetic titles.
- `GET /api/me`: establishes or resumes the guest session; returns saved IDs and recommendations.
- `POST /api/watchlist`: expects same-origin JSON `{"title_id":"orbit-nine","saved":true}`; repeated save is idempotent.

Request flow: browser calls `/api/me` to obtain a secure random guest cookie → API hashes the token and checks SQLite session → changes a (session,title) association → counts the genres of saved titles → returns revised ranked list → browser renders text safely without HTML injection.

Test evidence for the local candidate: eight real HTTP tests passed (catalog search, guest isolation, persistence across server restart, ranking, invalid requests, cookie storage, same-origin and static file controls). Optional browser QA requires `pip install playwright` and `python -m playwright install chromium`; from the repo root run `PYTHONPATH=. python tests/browser_smoke.py` (PowerShell: `$env:PYTHONPATH="."; python tests/browser_smoke.py`). An actual 390px Chromium smoke covered search, saving, recommendation, reload persistence, guest isolation, removal and overflow. JavaScript syntax checked with `node --check app/app.js`. No hosting was performed; a production rebuild should use a maintained WSGI/ASGI server, secure HTTPS cookies, session expiry and cleanup, persistent storage, account auth and CI. The local prototype has no trained model; introducing a real trained recommender requires user-event data and offline evaluation.

In plain language: instead of only showing a landing page, StreamShelf now actually remembers each browser's saved fictional films and suggests other titles with similar genres. Nothing is downloaded or streamed.

## Hosting candidate — FastAPI with PostgreSQL

This separate entry point is **not deployed yet**. It keeps the original local server and UI intact and preserves the fictional catalog and explainable ranking. ASGI replaces the development-only HTTP server for the hosted profile. Dedicated persistent PostgreSQL replaces the ephemeral serverless filesystem.

### Local setup (ASGI)

Python 3.12 recommended. From the repository root:

```bash
python -m venv .venv
# Linux/macOS
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
pip install -r requirements-dev.txt
python -m uvicorn main:app --host 127.0.0.1 --port 8000
```

Open http://127.0.0.1:8000. A separate local `streamshelf-asgi.sqlite3` stores the new expiring session records; the original `python server.py` and original database are unaffected. If you use a different port, set `STREAMSHELF_ORIGIN` to the exact loopback URL before launching. No existing watchlist migration or identity portability is promised.

### Prepare a free hosting environment (after approval)

1. Create a **separate** PostgreSQL database on an eligible free plan, for this demo only (never reuse the PharmaChange or another project's data). Execute `schema.sql` once in the provider's SQL console as a schema owner. Keep the database URL private. Prefer a dedicated application role with SELECT/INSERT/DELETE on these two tables and no schema ownership. Do not send a database URL in chat or commit it.
2. Import this repository into a Vercel project; use the FastAPI framework preset and the repository root with no custom static output or build command. Explicit `main:app` entrypoint and Python 3.12 are defined in source. See [official FastAPI deployment instructions](https://vercel.com/docs/frameworks/backend/fastapi). Verify old project overrides do not serve the historical landing page. The legacy image/video/logo are excluded by `.vercelignore`; test that their URLs return 404 on preview.
3. Set secret environment variable `STREAMSHELF_DATABASE_URL` to that database's PostgreSQL/pooled URL and `STREAMSHELF_ORIGIN` to the exact HTTPS origin (scheme + host, no path). Give preview and production separate databases; set the exact preview origin for the particular deployment before testing writes. Vercel exposes the `VERCEL` environment indicator; alternatively explicitly set `STREAMSHELF_HOSTED=1` on a hosted runtime. Hosted DB connections require TLS certificate and hostname validation with system trusted CAs. A missing DB or non-HTTPS origin fails closed (503). No local SQLite fallback is allowed on hosted mode.
4. Deploy preview only; check `/api/health`, `/`, `/app.js`, `/style.css`, then a fictional search/save/reload/remove, isolated second browser and invalid-origin request. Verify the Secure, HttpOnly and SameSite Strict guest cookie, no-store headers and unavailable legacy assets. Confirm no unexpected billing, actual runtime build and logs. Only promote after successful preview and owner authorization.
5. Guest sessions expire after 30 days without renewal; the browser cookie follows that lifetime. To control retention, periodically run `DELETE FROM ss_sessions WHERE expires_at <= EXTRACT(EPOCH FROM CURRENT_TIMESTAMP)::bigint;` as the database owner against the correct demo database. The foreign key removes associated expired watchlists. No automatic cleanup scheduler, rate limit, account recovery or commercial usage promise is included. If free-tier quotas change, pause rather than upgrade.

Rollback: leave existing local workflow unchanged. For a hosted regression, revert the deployment to the last independently verified working preview/production revision or disable the public app; the previous static/loopback revision does not support hosted PostgreSQL. Do not delete or downgrade the PostgreSQL schema during rollback. Keep a copy of the exact approved source and preserve the database until recovery is verified. No real streaming, protected media, purchased service, actual cloud database or hosted CI result is claimed.

### Tests

`python -m unittest discover -s tests -v` runs eight original HTTP tests, four SQLite ASGI contracts and the hosted-missing-config test. Four additional real PostgreSQL contracts run only if `STREAMSHELF_TEST_PG` points to an isolated local database named `streamshelf_test...`. The GitHub Actions workflow prepares PostgreSQL 17 for the same tests; it has not run remotely yet. Optional browser smoke: install Playwright and Chromium, then run `python tests/browser_asgi.py` with the same disposable PG variable (or omit it for SQLite). See [individual execution evidence](docs/hosting-qa.md).
