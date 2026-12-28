"""ASGI hosting entry point. The original loopback server remains available."""
import json
import os
import re
import secrets
import sqlite3
import time
from contextlib import contextmanager, closing
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response
from server import ROOT, STATIC, CATALOG, BY_ID, digest, recommend

TTL = 30 * 24 * 60 * 60
TOKEN = re.compile(r"^[A-Za-z0-9_-]{43}$")
CSP = "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"


def create_app(database_url=None, local_path=None, origin=None, hosted=False):
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
    pg = bool(database_url)
    origin = (origin or "").rstrip("/")
    local_path = Path(local_path or ROOT / "streamshelf-asgi.sqlite3")

    @contextmanager
    def transaction():
        if hosted and (not pg or not origin.startswith("https://")):
            raise RuntimeError("Hosting configuration unavailable")
        if pg:
            import psycopg
            # Require TLS for external databases; localhost disposable integration
            # tests may explicitly opt out through their connection URL.
            conn = psycopg.connect(database_url, connect_timeout=5, **({"sslmode":"verify-full","sslrootcert":"system"} if hosted else {}))
        else:
            conn = sqlite3.connect(local_path, timeout=5)
            conn.execute("PRAGMA foreign_keys=ON")
        with closing(conn), conn:
            if not pg:
                conn.execute("CREATE TABLE IF NOT EXISTS ss_sessions (token TEXT PRIMARY KEY, expires_at INTEGER NOT NULL)")
                conn.execute("CREATE TABLE IF NOT EXISTS ss_watchlist (token TEXT REFERENCES ss_sessions(token) ON DELETE CASCADE, title_id TEXT NOT NULL, PRIMARY KEY(token,title_id))")
            yield lambda sql, params=(): conn.execute(sql if pg else sql.replace("%s", "?"), params)

    def reply(data, code=200):
        return JSONResponse(data, status_code=code)

    @app.middleware("http")
    async def headers(request, call_next):
        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = CSP
        return response

    def profile(db, token):
        ids = {row[0] for row in db("SELECT title_id FROM ss_watchlist WHERE token=%s", (token,))}
        return {"saved": sorted(ids), "recommendations": recommend(ids)}

    def session(request, db):
        raw = request.cookies.get("streamshelf_session", "")
        if TOKEN.fullmatch(raw):
            hashed = digest(raw)
            if db("SELECT 1 FROM ss_sessions WHERE token=%s AND expires_at>%s", (hashed, int(time.time()))).fetchone():
                return hashed
        return None

    def unavailable():
        return reply({"error": "Storage unavailable; check deployment configuration"}, 503)

    def origin_allowed(request):
        # The configured origin is authoritative, not a spoofable Host header.
        return bool(origin and request.headers.get("Origin") == origin)

    @app.get("/api/health")
    def health():
        try:
            with transaction() as db:
                db("SELECT token FROM ss_sessions LIMIT 1")
                db("SELECT token FROM ss_watchlist LIMIT 1")
            return reply({"status": "ok"})
        except Exception:
            return unavailable()

    @app.get("/api/catalog")
    def catalog(q: str = ""):
        q = q.strip().casefold()
        if len(q) > 100:
            return reply({"error": "Search must be 100 characters or fewer"}, 400)
        return reply({"titles": [m for m in CATALOG if q in (m["title"]+" "+m["genre"]+" "+m["description"]).casefold()]})

    @app.get("/api/me")
    def me(request: Request):
        if request.headers.get("Sec-Fetch-Site") == "cross-site" or ("Origin" in request.headers and not origin_allowed(request)):
            return reply({"error": "Same-origin request required"}, 403)
        try:
            with transaction() as db:
                token = session(request, db)
                raw = None
                if token is None:
                    raw = secrets.token_urlsafe(32)
                    token = digest(raw)
                    db("INSERT INTO ss_sessions VALUES (%s,%s)", (token, int(time.time())+TTL))
                data = profile(db, token)
            response = reply(data)
            if raw:
                response.set_cookie("streamshelf_session", raw, max_age=TTL, path="/", secure=hosted or origin.startswith("https://"), httponly=True, samesite="strict")
            return response
        except Exception:
            return unavailable()

    @app.post("/api/watchlist")
    async def watchlist(request: Request):
        if not origin_allowed(request) or request.headers.get("content-type","").split(";")[0].strip().lower() != "application/json":
            return reply({"error": "Same-origin JSON request required"},403)
        try:
            body = bytearray()
            async for chunk in request.stream():
                if len(body) + len(chunk) > 512:
                    return reply({"error": "Request too large"},413)
                body.extend(chunk)
            data = json.loads(body)
            if (not isinstance(data, dict) or set(data) != {"title_id","saved"} or
                    not isinstance(data["title_id"], str) or type(data["saved"]) is not bool or data["title_id"] not in BY_ID):
                raise ValueError
        except (ValueError, UnicodeError):
            return reply({"error":"Invalid watchlist request"},400)
        # Synchronous database work runs off the ASGI event loop.
        from starlette.concurrency import run_in_threadpool
        def mutate():
            try:
                with transaction() as db:
                    token=session(request, db)
                    if token is None:
                        return reply({"error":"Reload to start your guest session"},401)
                    if data["saved"]:
                        db("INSERT INTO ss_watchlist VALUES (%s,%s) ON CONFLICT DO NOTHING", (token,data["title_id"]))
                    else:
                        db("DELETE FROM ss_watchlist WHERE token=%s AND title_id=%s", (token,data["title_id"]))
                    result=profile(db,token)
                return reply(result)
            except Exception:
                return unavailable()
        return await run_in_threadpool(mutate)

    def asset(path):
        name, mime = STATIC[path]
        return Response((ROOT/name).read_bytes(), media_type=mime)
    @app.get("/")
    def home():
        return asset("/")
    @app.get("/app.js")
    def js():
        return asset("/app.js")
    @app.get("/style.css")
    def css():
        return asset("/style.css")
    return app


# On Vercel use a separate external database and a configured HTTPS origin.
# Never silently store hosted users in ephemeral SQLite.
app = create_app(os.getenv("STREAMSHELF_DATABASE_URL"), os.getenv("STREAMSHELF_LOCAL_DB"),
                 os.getenv("STREAMSHELF_ORIGIN","http://127.0.0.1:8000"),
                 hosted=os.getenv("VERCEL") == "1" or os.getenv("STREAMSHELF_HOSTED") == "1")
