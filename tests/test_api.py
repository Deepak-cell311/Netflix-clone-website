import json
import tempfile
import threading
import unittest
from http.cookiejar import CookieJar
from urllib.error import HTTPError
from urllib.request import Request, build_opener, HTTPCookieProcessor
from pathlib import Path
import sqlite3
from server import create_server


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.path = Path(self.directory.name) / "test.sqlite3"
        self.start()
        self.a = build_opener(HTTPCookieProcessor(CookieJar()))
        self.b = build_opener(HTTPCookieProcessor(CookieJar()))

    def start(self):
        self.server = create_server(0, self.path)
        self.origin = self.server.origin
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def tearDown(self):
        self.stop()
        self.directory.cleanup()

    def call(self, client, path, data=None, origin=None):
        headers = {"Content-Type":"application/json","Origin":origin or self.origin} if data is not None else {}
        req = Request(self.origin + path, headers=headers, data=json.dumps(data).encode() if data is not None else None)
        try:
            result = client.open(req)
        except HTTPError as err:
            result = err
        with result:
            return result.status, json.loads(result.read())

    def test_health(self):
        self.assertEqual(self.call(self.a, "/api/health"), (200, {"status":"ok"}))

    def test_catalog_search(self):
        self.assertEqual(len(self.call(self.a, "/api/catalog")[1]["titles"]), 8)
        titles = self.call(self.a, "/api/catalog?q=mystery")[1]["titles"]
        self.assertEqual({m["id"] for m in titles}, {"tidal-archive","the-last-map"})
        self.assertEqual(self.call(self.a, "/api/catalog?q=no-match")[1]["titles"], [])

    def test_long_query_rejected(self):
        self.assertEqual(self.call(self.a, "/api/catalog?q="+"x"*101)[0],400)

    def test_guest_isolation_idempotency_and_recommendation(self):
        self.assertEqual(self.call(self.a,"/api/me")[1]["saved"],[])
        self.call(self.b,"/api/me")
        body = {"title_id":"orbit-nine","saved":True}
        status, profile = self.call(self.a,"/api/watchlist",body)
        self.assertEqual(status,200)
        self.assertEqual(profile["saved"],["orbit-nine"])
        self.assertEqual(profile["recommendations"][0]["title"]["id"],"signal-falls")
        self.assertEqual(profile["recommendations"][0]["reason"],"Matches a saved genre")
        self.assertNotIn("orbit-nine",[r["title"]["id"] for r in profile["recommendations"]])
        self.assertEqual(self.call(self.a,"/api/watchlist",body)[1]["saved"],["orbit-nine"])
        self.assertEqual(self.call(self.b,"/api/me")[1]["saved"],[])
        self.assertEqual(self.call(self.a,"/api/watchlist",{"title_id":"orbit-nine","saved":False})[1]["saved"],[])

    def test_persistence_after_restart(self):
        self.call(self.a,"/api/me")
        self.call(self.a,"/api/watchlist",{"title_id":"paper-trails","saved":True})
        self.stop()
        self.start()
        self.assertEqual(self.call(self.a,"/api/me")[1]["saved"],["paper-trails"])

    def test_uninitialized_guest_and_foreign_origin_denied(self):
        body={"title_id":"orbit-nine","saved":True}
        self.assertEqual(self.call(self.a,"/api/watchlist",body)[0],401)
        self.call(self.a,"/api/me")
        self.assertEqual(self.call(self.a,"/api/watchlist",body,origin="https://example.invalid")[0],403)
        self.assertEqual(self.call(self.a,"/api/me")[1]["saved"],[])

    def test_invalid_requests(self):
        self.call(self.a,"/api/me")
        for payload in [{"title_id":"not-found","saved":True},{"title_id":"orbit-nine","saved":1},{"title_id":[],"saved":True},{"title_id":"orbit-nine","saved":True,"extra":1},[]]:
            self.assertEqual(self.call(self.a,"/api/watchlist",payload)[0],400)
        self.assertEqual(self.call(self.a,"/api/me")[1]["saved"],[])

    def test_cookie_hashed_and_static_allowlist(self):
        with self.a.open(self.origin+"/api/me") as res:
            header=res.headers["Set-Cookie"]
        self.assertIn("HttpOnly",header)
        self.assertIn("SameSite=Strict",header)
        token=header.split("=",1)[1].split(";",1)[0]
        with sqlite3.connect(self.path) as db:
            stored=db.execute("SELECT token FROM sessions").fetchone()[0]
        self.assertNotEqual(stored,token)
        self.assertEqual(len(stored),64)
        for path in ["/server.py","/catalog.json","/streamshelf.sqlite3","/logo.svg","/index.html","/../server.py"]:
            self.assertEqual(self.call(self.a,path)[0],404)
        with self.a.open(self.origin+"/") as res:
            self.assertIn(b"STREAMSHELF",res.read())
            self.assertIn("frame-ancestors 'none'",res.headers["Content-Security-Policy"])
