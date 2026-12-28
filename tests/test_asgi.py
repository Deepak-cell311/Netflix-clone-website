"""ASGI contract tests; opt-in real PostgreSQL only against a disposable loopback DB."""
import os
import tempfile
import time
import unittest
from pathlib import Path
from urllib.parse import urlsplit

from fastapi.testclient import TestClient
from main import create_app, digest

ORIGIN = "https://streamshelf.example.invalid"
PAYLOAD={"title_id":"orbit-nine","saved":True}

class Contract:
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.path=Path(self.tmp.name)/"test.sqlite3"
        self.url=None
        self.setup_storage()
        self.app=create_app(self.url,self.path,ORIGIN)
        self.a=TestClient(self.app,base_url=ORIGIN)
        self.b=TestClient(self.app,base_url=ORIGIN)

    def setup_storage(self): pass
    def tearDown(self):
        self.a.close();self.b.close();self.tmp.cleanup()
    def save(self, client, payload=PAYLOAD, origin=ORIGIN):
        return client.post("/api/watchlist",json=payload,headers={"Origin":origin})
    def test_health_static_search(self):
        self.assertEqual(self.a.get("/api/health").json(),{"status":"ok"})
        self.assertIn("STREAMSHELF",self.a.get("/").text)
        for path in ["/server.py","/main.py","/schema.sql","/index.html","/logo.svg","/catalog.json","/docs"]:
            self.assertEqual(self.a.get(path).status_code,404,path)
        self.assertEqual(len(self.a.get("/api/catalog").json()["titles"]),8)
        self.assertEqual(len(self.a.get("/api/catalog?q=sci-fi").json()["titles"]),2)
        self.assertEqual(self.a.get("/api/catalog?q="+"x"*101).status_code,400)
    def test_session_and_ranking(self):
        r=self.a.get("/api/me")
        for flag in ["HttpOnly","Secure","SameSite=strict","Max-Age=2592000"]:
            self.assertIn(flag,r.headers["set-cookie"])
        self.assertEqual(r.headers["cache-control"],"no-store")
        self.assertEqual(self.b.get("/api/me").json()["saved"],[])
        r=self.save(self.a).json()
        self.assertEqual(r["saved"],["orbit-nine"])
        self.assertEqual(r["recommendations"][0]["title"]["id"],"signal-falls")
        self.assertEqual(self.save(self.a).json()["saved"],["orbit-nine"])
        self.assertEqual(self.b.get("/api/me").json()["saved"],[])
        self.assertEqual(self.save(self.a,{"title_id":"orbit-nine","saved":False}).json()["saved"],[])
    def test_origin_and_payload(self):
        self.assertEqual(self.save(self.a).status_code,401)
        self.assertEqual(self.a.get("/api/me",headers={"Sec-Fetch-Site":"cross-site"}).status_code,403)
        self.a.get("/api/me")
        self.assertEqual(self.save(self.a,origin="https://evil.example").status_code,403)
        self.assertEqual(self.a.post("/api/watchlist",json=PAYLOAD).status_code,403)
        for p in [{"title_id":"unknown","saved":True},{"title_id":"orbit-nine","saved":1},{"title_id":[],"saved":True},[]]:
            self.assertEqual(self.save(self.a,p).status_code,400)
        self.assertEqual(self.a.post("/api/watchlist",content=b"x"*513,headers={"Origin":ORIGIN,"Content-Type":"application/json"}).status_code,413)
        self.assertEqual(self.a.get("/api/me").json()["saved"],[])
    def test_persistence_and_expiry(self):
        self.a.get("/api/me")
        self.save(self.a)
        token=self.a.cookies.get("streamshelf_session")
        with TestClient(create_app(self.url,self.path,ORIGIN),base_url=ORIGIN) as restart:
            restart.cookies.set("streamshelf_session",token)
            self.assertEqual(restart.get("/api/me").json()["saved"],["orbit-nine"])
        self.expire_and_check_digest(token)
        self.assertEqual(self.save(self.a).status_code,401)
        self.assertEqual(self.a.get("/api/me").json()["saved"],[])
        self.assertNotEqual(self.a.cookies.get("streamshelf_session"),token)

class SQLiteContract(Contract,unittest.TestCase):
    def expire_and_check_digest(self, token):
        import sqlite3
        with sqlite3.connect(self.path) as db:
            self.assertEqual(db.execute("SELECT token FROM ss_sessions").fetchone()[0],digest(token))
            db.execute("UPDATE ss_sessions SET expires_at=?", (int(time.time())-1,))

@unittest.skipUnless(os.getenv("STREAMSHELF_TEST_PG"),"Disposable PostgreSQL URL not provided")
class PostgreSQLContract(Contract,unittest.TestCase):
    def setup_storage(self):
        import psycopg
        self.url=os.environ["STREAMSHELF_TEST_PG"]
        u=urlsplit(self.url)
        if u.hostname not in ("127.0.0.1","localhost") or not u.path.startswith("/streamshelf_test"):
            raise RuntimeError("Test database must be disposable localhost streamshelf_test*")
        with psycopg.connect(self.url) as db:
            db.execute(Path("schema.sql").read_text())
            # No drop/truncate: tests use distinct cookies and immutable guest identities.
    def expire_and_check_digest(self,token):
        import psycopg
        with psycopg.connect(self.url) as db:
            row=db.execute("SELECT token FROM ss_sessions WHERE token=%s",(digest(token),)).fetchone()
            self.assertEqual(row[0],digest(token))
            db.execute("UPDATE ss_sessions SET expires_at=%s WHERE token=%s",(int(time.time())-1,digest(token)))

class HostingConfig(unittest.TestCase):
    def test_hosted_no_database_fails_closed(self):
        with TestClient(create_app(origin=ORIGIN,hosted=True),base_url=ORIGIN) as c:
            self.assertEqual(c.get("/api/health").status_code,503)
            self.assertEqual(c.get("/api/me").status_code,503)
            self.assertNotIn("set-cookie",c.get("/api/me").headers)
