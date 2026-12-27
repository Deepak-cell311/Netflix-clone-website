"""Optional actual browser QA; requires Python Playwright and Chromium."""
import os
from pathlib import Path
import tempfile
import threading

from playwright.sync_api import sync_playwright, expect
from server import create_server


def main():
    with tempfile.TemporaryDirectory() as directory:
        server = create_server(0, Path(directory) / "smoke.sqlite3")
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True, args=["--no-sandbox","--disable-dev-shm-usage"], **({"executable_path":os.environ["CHROMIUM_PATH"]} if os.getenv("CHROMIUM_PATH") else {}))
                mobile = browser.new_context(viewport={"width":390,"height":844})
                page = mobile.new_page()
                page.goto(server.origin)
                expect(page.locator("#results article")).to_have_count(8)
                search=page.get_by_label("Search")
                search.fill("sci-fi")
                expect(page.locator("#results article")).to_have_count(2)
                page.locator("#results").get_by_role("button",name="Save Orbit Nine",exact=True).click()
                expect(page.locator("#watchlist").get_by_text("Orbit Nine",exact=True)).to_be_visible()
                expect(page.locator("#recommendations article").first.get_by_text("Signal Falls",exact=True)).to_be_visible()
                page.reload()
                expect(page.locator("#watchlist").get_by_text("Orbit Nine",exact=True)).to_be_visible()
                guest2=browser.new_context().new_page()
                guest2.goto(server.origin)
                expect(guest2.locator("#watchlist").get_by_text("Nothing saved yet.")).to_be_visible()
                page.locator("#watchlist").get_by_role("button",name="Remove Orbit Nine",exact=True).click()
                expect(page.locator("#watchlist").get_by_text("Nothing saved yet.")).to_be_visible()
                assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1")
                browser.close()
                print("PASS Chromium 390px search, save, recommendation, reload persistence, guest isolation, remove and horizontal overflow")
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__":
    main()
