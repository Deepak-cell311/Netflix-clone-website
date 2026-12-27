"""StreamShelf educational catalog: same-origin HTTP + SQLite, no media streaming."""
import argparse
import hashlib
import json
import secrets
import sqlite3
from collections import Counter
from contextlib import contextmanager, closing
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

ROOT = Path(__file__).resolve().parent
CATALOG = json.loads((ROOT / "app/catalog.json").read_text())
BY_ID = {item["id"]: item for item in CATALOG}
STATIC = {"/": ("app/index.html", "text/html; charset=utf-8"),
          "/app.js": ("app/app.js", "text/javascript; charset=utf-8"),
          "/style.css": ("app/style.css", "text/css; charset=utf-8")}


def init_db(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE IF NOT EXISTS sessions (token TEXT PRIMARY KEY)")
        db.execute("CREATE TABLE IF NOT EXISTS watchlist (token TEXT NOT NULL, title_id TEXT NOT NULL, PRIMARY KEY(token,title_id), FOREIGN KEY(token) REFERENCES sessions(token))")


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


def recommend(ids):
    """Transparent content-based ranker: prefer genres in saved titles."""
    tastes = Counter(BY_ID[i]["genre"] for i in ids if i in BY_ID)
    ranked = sorted((m for m in CATALOG if m["id"] not in ids),
                    key=lambda m: (-tastes[m["genre"]], -m["year"], m["id"]))
    return [{"title": m, "reason": "Matches a saved genre" if tastes[m["genre"]] else "Discover another title"}
            for m in ranked[:4]]


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        # Do not log cookie tokens or arbitrary request paths.
        pass

    def headers_for(self, code, content_type, length, cookie=None):
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(length))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
        if cookie:
            self.send_header("Set-Cookie", cookie)
        self.end_headers()

    def reply(self, code, payload, cookie=None):
        data = json.dumps(payload).encode()
        self.headers_for(code, "application/json; charset=utf-8", len(data), cookie)
        self.wfile.write(data)

    @contextmanager
    def db(self):
        conn = sqlite3.connect(self.server.db_path, timeout=5)
        with closing(conn), conn:
            conn.execute("PRAGMA foreign_keys=ON")
            yield conn

    def session(self, db, create=False):
        cookie = SimpleCookie()
        try:
            cookie.load(self.headers.get("Cookie", ""))
        except Exception:
            pass
        token = cookie.get("streamshelf_session")
        if token and len(token.value) == 43 and token.value.isascii():
            hashed = digest(token.value)
            if db.execute("SELECT 1 FROM sessions WHERE token=?", (hashed,)).fetchone():
                return hashed, None
        if not create:
            return None, None
        token = secrets.token_urlsafe(32)
        hashed = digest(token)
        db.execute("INSERT INTO sessions VALUES (?)", (hashed,))
        return hashed, f"streamshelf_session={token}; Path=/; HttpOnly; SameSite=Strict; Max-Age=2592000"

    def saved(self, db, token):
        return {row[0] for row in db.execute("SELECT title_id FROM watchlist WHERE token=?", (token,))}

    def do_GET(self):
        parsed = urlsplit(self.path)
        if parsed.path in STATIC:
            name, MIME = STATIC[parsed.path]
            data = (ROOT / name).read_bytes()
            self.headers_for(200, MIME, len(data))
            self.wfile.write(data)
        elif parsed.path == "/api/catalog":
            q = parse_qs(parsed.query).get("q", [""])[0].strip().casefold()
            if len(q) > 100:
                self.reply(400, {"error": "Search must be 100 characters or fewer"})
                return
            self.reply(200, {"titles": [m for m in CATALOG if q in (m["title"]+" "+m["genre"]+" "+m["description"]).casefold()]})
        elif parsed.path == "/api/me":
            with self.db() as db:
                token, cookie = self.session(db, create=True)
                ids = self.saved(db, token)
            self.reply(200, {"saved": sorted(ids), "recommendations": recommend(ids)}, cookie)
        elif parsed.path == "/api/health":
            with self.db() as db:
                db.execute("SELECT 1 FROM sessions LIMIT 1")
            self.reply(200, {"status": "ok"})
        else:
            self.reply(404, {"error": "Not found"})

    def do_POST(self):
        if urlsplit(self.path).path != "/api/watchlist":
            self.reply(404, {"error": "Not found"})
            return
        # Browser mutations must be same-origin; require JSON, not HTML form.
        if self.headers.get("Origin") != self.server.origin or self.headers.get_content_type() != "application/json":
            self.reply(403, {"error": "Same-origin JSON request required"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 1 <= length <= 512:
                raise ValueError()
            body = json.loads(self.rfile.read(length))
            if not isinstance(body, dict) or set(body) != {"title_id", "saved"} or not isinstance(body["title_id"], str) or type(body["saved"]) is not bool or body["title_id"] not in BY_ID:
                raise ValueError()
        except (ValueError, KeyError, UnicodeError):
            self.reply(400, {"error": "Invalid watchlist request"})
            return
        with self.db() as db:
            token, _ = self.session(db)
            if token is None:
                self.reply(401, {"error": "Reload to start your guest session"})
                return
            if body["saved"]:
                db.execute("INSERT OR IGNORE INTO watchlist VALUES (?,?)", (token, body["title_id"]))
            else:
                db.execute("DELETE FROM watchlist WHERE token=? AND title_id=?", (token, body["title_id"]))
            ids = self.saved(db, token)
        self.reply(200, {"saved": sorted(ids), "recommendations": recommend(ids)})


def create_server(port=8000, db_path=ROOT / "streamshelf.sqlite3"):
    init_db(db_path)
    server = ThreadingHTTPServer(("127.0.0.1", port), Handler)
    server.db_path = db_path
    server.origin = f"http://127.0.0.1:{server.server_port}"
    return server


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--db", type=Path, default=ROOT / "streamshelf.sqlite3")
    args = parser.parse_args()
    server = create_server(args.port, args.db)
    print(f"Open {server.origin}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
