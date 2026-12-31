"""Run the real app with the sample invoices, test the main flow in a browser, and save the README screenshots.

It uses its own temporary data folder, so your bills never appear in a screenshot.
First time only:  python -m playwright install chromium
"""
import os
import secrets
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SHOTS = ROOT / "docs" / "screenshots" / "upgrade"
PORT = 8123
URL = f"http://127.0.0.1:{PORT}"
PASSWORD = secrets.token_urlsafe(12)


def log_in(page, role: str) -> None:
    page.goto(f"{URL}/login")
    page.get_by_label("Work email").fill(f"{role}@company.example")
    page.get_by_label("Password").fill(PASSWORD)
    page.get_by_role("button", name="Log in").click()
    page.get_by_role("button", name="Log out").wait_for()


def log_out(page) -> None:
    page.get_by_role("button", name="Log out").click()
    page.get_by_role("heading", name="Log in").wait_for()


def upload(page, files: list[Path]) -> None:
    page.locator("#files").set_input_files([str(f) for f in files])
    for file in files:
        page.get_by_text(file.name, exact=True).first.wait_for()


def wait_until_done(page) -> None:
    expect(page.locator(".status", has_text="Waiting")).to_have_count(0, timeout=300_000)
    expect(page.locator(".status", has_text="Processing")).to_have_count(0, timeout=300_000)


def flow(page) -> None:
    def shot(name: str) -> None:
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(400)
        page.screenshot(path=SHOTS / f"{name}.png",full_page=name in {"dashboard","orders","review"})

    samples = ROOT / "samples"
    history = sorted((samples / "vendor-history").glob("*.png"))
    bills = sorted(p for p in samples.iterdir() if p.name[0] == "0")

    page.goto(URL)
    shot("home")
    page.goto(f"{URL}/login")
    page.get_by_label("Work email").fill("uploader@company.example")
    shot("login")

    log_in(page, "uploader")
    page.get_by_label("Demo batch",exact=False).check()
    upload(page, history)
    wait_until_done(page)
    upload(page, bills)
    page.locator(".progress li.now", has_text="Read text").first.wait_for(timeout=300_000)
    page.locator(".status.warn").nth(1).wait_for(timeout=300_000)
    page.locator(".progress li.now", has_text="Read text").first.wait_for(timeout=300_000)
    shot("upload")
    wait_until_done(page)
    expect(page.get_by_text("Not processed")).to_have_count(1)
    page.goto(f"{URL}/review")
    expect(page.get_by_role("heading", name="Your role cannot open this page")).to_be_visible()
    page.get_by_role("link", name="Go to my page").click()
    log_out(page)

    log_in(page, "reviewer")
    expect(page.locator("tbody tr")).to_have_count(4)
    page.get_by_role("link", name="Review Lotus Paper Mart INV-2041").click()
    page.get_by_label("Invoice number").click()
    page.locator(".spot").wait_for()
    shot("review")
    page.get_by_role("button", name="Reject invoice").click()
    page.get_by_label("Reason").fill("Already approved from the PDF copy.")
    page.get_by_role("button", name="Reject bill").click()
    page.get_by_text("was rejected.").wait_for()

    page.get_by_role("link", name="Review Lotus Paper Mart INV-2057").click()
    page.get_by_label("Total", exact=True).fill("9,968")
    page.get_by_role("button", name="Save changes and check again").click()
    page.get_by_text("Saved. All checks passed now.").wait_for()
    page.get_by_role("button", name="Approve invoice").click()
    page.get_by_text("was approved.").wait_for()
    log_out(page)

    log_in(page, "admin")
    expect(page.get_by_text("Waiting for review").first).to_be_visible()
    page.get_by_text("Kaveri Packaging").first.wait_for()
    page.get_by_text("Synthetic evaluation",exact=False).click()
    page.get_by_text("Isolation Forest",exact=False).wait_for()
    shot("dashboard")
    with page.expect_download() as download:
        page.get_by_role("link", name="Export to Excel").click()
    assert download.value.suggested_filename == "billsahi-invoices.xlsx"
    with page.expect_download() as csv_download:
        page.get_by_role("link",name="Download all as CSV").click()
    assert csv_download.value.suggested_filename=="invoices.csv"
    page.get_by_role("button",name="Next",exact=True).click()
    expect(page.get_by_text("12 results · Page 2",exact=True)).to_be_visible()
    page.get_by_placeholder("Vendor, number or filename").fill("Lotus")
    expect(page.get_by_text("3 results · Page 1",exact=True)).to_be_visible()
    page.get_by_role("link", name="Purchasing").click()
    for label,value in [("Order number","PO-321"),("Supplier","Lotus Paper Mart"),("Supplier GSTIN","27UDMZV1950J1ZW"),
                        ("Description","Laptop stand"),("Quantity","10"),("Unit price (₹)","600")]:
        page.get_by_label(label, exact=True).fill(value)
    page.get_by_role("button",name="Record order").click()
    page.get_by_label("Delivered Laptop stand").fill("10")
    page.get_by_label("Receipt number").fill("GR-1")
    page.get_by_role("button",name="Record receipt").click()
    page.get_by_text("Received in full",exact=False).wait_for()
    shot("orders")
    page.set_viewport_size({"width":390,"height":844})
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    page.set_viewport_size({"width":1360,"height":850})
    page.get_by_role("link", name="Users").click()
    page.get_by_text("reviewer@company.example").wait_for()
    shot("users")


def main() -> None:
    SHOTS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        env = {**os.environ, "DB_URL": "", "MODEL_DIR":folder, "RISK_WEIGHTS":"{}", "REQUIRE_PO":"false", "AUTO_APPROVE":"true", "APPROVAL_LIMIT":"0", "DATA_DIR": folder, "SEED_PASSWORD": PASSWORD, "JWT_SECRET": secrets.token_urlsafe(48), "COOKIE_SECURE": "false"}
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--app-dir", str(ROOT / "backend"), "--port", str(PORT)],
                                  cwd=ROOT, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            for _ in range(60):
                try:
                    urllib.request.urlopen(f"{URL}/api/health", timeout=2)
                    break
                except OSError:
                    time.sleep(1)
            else:
                raise SystemExit("The app did not start. Run scripts\\start.ps1 to see the reason.")
            with sync_playwright() as play:
                browser = play.chromium.launch()
                page = browser.new_page(viewport={"width": 1360, "height": 850})
                problems: list[str] = []
                page.on("pageerror", lambda error: problems.append(str(error)))
                page.on("console", lambda m: problems.append(m.text) if m.type == "error" and "401" not in m.text else None)
                try:
                    flow(page)
                except Exception:
                    page.screenshot(path=Path(tempfile.gettempdir()) / "billsahi-problem.png", full_page=True)
                    raise
                browser.close()
                if problems:
                    raise SystemExit("The browser reported errors:\n" + "\n".join(problems))
        finally:
            server.terminate()
            server.wait(timeout=30)
    print("The browser test passed. Screenshots are in", SHOTS)


if __name__ == "__main__":
    main()
