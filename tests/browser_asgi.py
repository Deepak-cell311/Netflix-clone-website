"""Optional real browser smoke via Uvicorn + disposable SQLite or PostgreSQL."""
import os
import subprocess
import tempfile
import time
from pathlib import Path
from urllib.request import urlopen
from playwright.sync_api import sync_playwright, expect

def main():
    import sys
    origin="http://127.0.0.1:18391"
    pg=os.getenv("STREAMSHELF_TEST_PG")
    if pg:
        from urllib.parse import urlsplit
        import psycopg
        u=urlsplit(pg)
        assert u.hostname in ("localhost","127.0.0.1") and u.path.startswith("/streamshelf_test")
        with psycopg.connect(pg) as db:
            db.execute(Path("schema.sql").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        env={**os.environ,"STREAMSHELF_ORIGIN":origin,"STREAMSHELF_LOCAL_DB":str(Path(tmp)/"browser.sqlite3")}
        if pg: env["STREAMSHELF_DATABASE_URL"]=pg
        else: env.pop("STREAMSHELF_DATABASE_URL",None)
        server=subprocess.Popen([sys.executable,"-m","uvicorn","main:app","--host","127.0.0.1","--port","18391"],env=env)
        try:
            for _ in range(50):
                try:
                    with urlopen(origin+"/api/health",timeout=1) as r:
                        if r.status==200: break
                except OSError: time.sleep(.2)
            else: raise RuntimeError("ASGI server not healthy")
            with sync_playwright() as pw:
                browser=pw.chromium.launch(headless=True,args=["--no-sandbox","--disable-dev-shm-usage"],**({"executable_path":os.environ["CHROMIUM_PATH"]} if os.getenv("CHROMIUM_PATH") else {}))
                page=browser.new_context(viewport={"width":390,"height":844}).new_page()
                page.goto(origin);expect(page.locator("#results article")).to_have_count(8)
                page.get_by_label("Search").fill("sci-fi");expect(page.locator("#results article")).to_have_count(2)
                page.locator("#results").get_by_role("button",name="Save Orbit Nine",exact=True).click()
                expect(page.locator("#watchlist").get_by_text("Orbit Nine",exact=True)).to_be_visible()
                expect(page.locator("#recommendations article").first.get_by_text("Signal Falls",exact=True)).to_be_visible()
                page.reload();expect(page.locator("#watchlist").get_by_text("Orbit Nine",exact=True)).to_be_visible()
                guest=browser.new_context().new_page();guest.goto(origin);expect(guest.locator("#watchlist").get_by_text("Nothing saved yet.")).to_be_visible()
                page.locator("#watchlist").get_by_role("button",name="Remove Orbit Nine",exact=True).click()
                expect(page.locator("#watchlist").get_by_text("Nothing saved yet.")).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
                browser.close()
                print("PASS real Uvicorn + Chromium 390px search, save/rank/reload, guest isolation/remove/no overflow; database:", "PostgreSQL" if pg else "SQLite")
        finally:
            server.terminate();server.wait(timeout=10)

if __name__=="__main__": main()
