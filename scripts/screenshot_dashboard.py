"""Screenshot site/index.html with Playwright (headless Chromium) for the README."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("playwright not installed - skipping screenshots")
        return 0
    page_url = (ROOT / "site" / "index.html").resolve().as_uri()
    out = ROOT / "docs" / "images"
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for theme, suffix in [("light", ""), ("dark", "_dark")]:
            page = browser.new_page(viewport={"width": 1440, "height": 900}, device_scale_factor=1,
                                    color_scheme=theme)
            page.goto(page_url)
            page.wait_for_timeout(1500)
            page.screenshot(path=str(out / f"dashboard_full{suffix}.png"), full_page=True)
            if not suffix:
                page.screenshot(path=str(out / "dashboard_top.png"))
                page.click("button[data-r='EMEA']")
                page.wait_for_timeout(800)
                page.screenshot(path=str(out / "dashboard_emea.png"), full_page=True)
            page.close()
        browser.close()
    print(f"screenshots written to {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
