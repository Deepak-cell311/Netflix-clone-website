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
