"""Optional browser integration check; requires Playwright and a Chromium binary.

python -m pip install playwright
python -m playwright install chromium
python -m dashboard.browser_smoke [--chromium /path/to/chromium]

This starts a temporary local server and uses 2025 booking features only.
"""
import argparse
import csv
import io
import json
import threading
from http.server import ThreadingHTTPServer

from .app import handler_for
from .core import DEMO_IDS, DashboardService


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--chromium")
    args = parser.parse_args()
    from playwright.sync_api import sync_playwright, expect
    service = DashboardService()
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler_for(service))
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    checks, errors = [], []
    try:
        with sync_playwright() as p:
            options = {"headless": True}
            if args.chromium:
                options["executable_path"] = args.chromium
            browser = p.chromium.launch(**options)
            page = browser.new_page(viewport={"width": 1440, "height": 1100})
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(f"http://127.0.0.1:{server.server_port}")
            expect(page.locator("#recommendation")).to_contain_text("Take UA 1299")
            expect(page.locator("#recommendation")).to_contain_text("$220")
            expect(page.locator("#itinerary")).to_contain_text("Dec 2, 2025")
            checks.append("Berkeley default and after-midnight itinerary")

            page.locator("#threshold").evaluate("el=>{el.value='99.9';el.dispatchEvent(new Event('input',{bubbles:true}));}")
            expect(page.locator("#recommendation")).to_contain_text("No flight meets your 99.9% threshold")
            expect(page.locator("#recommendation")).to_contain_text("still falls below")
            checks.append("Explicit no-qualifying-option state")

            page.locator("#reset-demo").click()
            expect(page.locator("#recommendation")).to_contain_text("Take UA 1299")
            price = page.get_by_role("spinbutton", name="Ticket price for UA 1299", exact=True)
            price.fill("150");price.press("Tab")
            expect(page.locator("#recommendation")).to_contain_text("$150")
            checks.append("Editable ticket price updates decision")

            page.locator("#transfer").select_option("5")
            expect(page.locator("#itinerary")).to_contain_text("23:50")
            expect(page.locator("#itinerary")).to_contain_text("12th Street")
            page.locator("#airport").select_option("50")
            expect(page.locator("#transfer")).to_have_value("3")
            expect(page.locator("#itinerary")).to_contain_text("50 min gate-to-train")
            checks.append("Transfer route changes and unsupported combination prevented")

            page.locator("#edit-flights").click()
            expect(page.locator("#flights-dialog")).to_be_visible()
            page.locator("#late-flights").click()
            page.locator("#apply-flights").click()
            expect(page.locator("#flight-count")).not_to_have_text("3")
            checks.append("Candidate flight selection")

            page.locator("#edit-flights").click()
            page.locator("#import-csv").set_input_files({"name": "bad.csv", "mimeType": "text/csv",
                "buffer": b"flight_id,ticket_price_usd\nunknown,100\n"})
            expect(page.locator("#picker-error")).to_contain_text("not in this origin")
            content = "flight_id,ticket_price_usd\n" + "\n".join(f"{fid},{v}" for fid, v in zip(DEMO_IDS, [260, 220, 165]))
            page.locator("#import-csv").set_input_files({"name": "prices.csv", "mimeType": "text/csv", "buffer": content.encode()})
            expect(page.locator("#flights-dialog")).not_to_be_visible()
            expect(page.locator("#flight-count")).to_have_text("3")
            expect(page.locator("#export")).to_be_enabled()
            with page.expect_download() as event:
                page.locator("#export").click()
            download = event.value
            with open(download.path()) as file:
                rows = list(csv.DictReader(file))
            assert len(rows) == 3 and all(r["model_sha256"] == service.model_hash for r in rows)
            checks.append("Invalid/valid CSV import and provenance-preserving export")

            page.locator("#destination").select_option("CT:paloalto")
            page.locator("#service-date").fill("2025-01-27")
            page.locator("#service-date").dispatch_event("change")
            expect(page.locator("#unavailable")).to_be_visible()
            expect(page.locator("#unavailable-title")).to_contain_text("Caltrain schedule coverage is missing")
            expect(page.locator("#results")).not_to_be_visible()
            expect(page.locator("#export")).to_be_disabled()
            checks.append("Missing Caltrain coverage has no scored result")

            page.locator("#reset-demo").click()
            expect(page.locator("#recommendation")).to_contain_text("Take UA 1299")
            price = page.get_by_role("spinbutton", name="Ticket price for UA 1299", exact=True)
            price.fill("");price.press("Tab")
            expect(page.locator("#export")).to_be_disabled()
            page.locator("#threshold").evaluate("el=>{el.value='91';el.dispatchEvent(new Event('input',{bubbles:true}));}")
            expect(page.locator("#error")).to_contain_text("nonnegative price")
            page.locator("#reset-demo").click()
            expect(page.locator("#export")).to_be_enabled()
            expect(page.locator("#recommendation")).to_contain_text("$220")
            checks.append("Invalid prices block export; reset recovers")

            for width in [1440, 1024, 768, 390]:
                page.set_viewport_size({"width": width, "height": 900})
                assert not page.evaluate("document.documentElement.scrollWidth>innerWidth"), f"Overflow at {width}px"
            checks.append("Responsive page without document overflow at four widths")
            page.locator("#about").click()
            expect(page.locator("#about-dialog")).to_be_visible()
            expect(page.locator("#about-dialog")).to_contain_text("79.20% observed")
            page.keyboard.press("Escape")
            checks.append("Reliability dialog and keyboard dismissal")
            assert not errors, errors
            browser.close()
    finally:
        server.shutdown();server.server_close()
    print(json.dumps({"passed": len(checks), "checks": checks, "javascript_errors": errors}, indent=2))


if __name__ == "__main__":
    main()
