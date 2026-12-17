"""Render the plugin templates locally and screenshot them."""

import json
import sys
from pathlib import Path

from liquid import Environment

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "plugin" / "src"
OUT = ROOT / "preview-out"
CSS = "https://trmnl.com/css/latest/plugins.css"
LAYOUTS = {
    "full": (800, 480),
    "half_horizontal": (800, 240),
    "half_vertical": (400, 480),
    "quadrant": (400, 240),
}

_env = Environment()


def render(layout: str, data: dict) -> str:
    """Render plugin/src/<layout>.liquid with the given variables."""
    source = (SRC / f"{layout}.liquid").read_text(encoding="utf-8")
    return _env.parse(source).render(data)


def wrap(layout: str, markup: str) -> str:
    return (
        "<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\">\n"
        f"<link rel=\"stylesheet\" href=\"{CSS}\">\n"
        "<style>body{margin:0;background:#fff}</style></head>\n"
        "<body class=\"environment trmnl\">\n"
        f"<div class=\"screen\"><div class=\"view view--{layout}\">\n"
        f"{markup}\n</div></div>\n</body></html>\n"
    )


def main() -> None:
    sample = json.loads(
        (ROOT / "plugin" / "preview" / "sample.json").read_text(encoding="utf-8"))
    OUT.mkdir(exist_ok=True)
    for layout in LAYOUTS:
        (OUT / f"{layout}.html").write_text(
            wrap(layout, render(layout, sample)), encoding="utf-8")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright not installed; wrote HTML only.")
        return
    with sync_playwright() as p:
        try:
            browser = p.chromium.launch()
        except Exception:
            try:
                browser = p.chromium.launch(executable_path="/usr/bin/google-chrome")
            except Exception as exc:
                print(f"No browser available ({exc}); wrote HTML only.")
                return
        for layout, (w, h) in LAYOUTS.items():
            page = browser.new_page(viewport={"width": w, "height": h})
            page.goto((OUT / f"{layout}.html").as_uri())
            page.wait_for_timeout(500)
            page.screenshot(path=str(OUT / f"{layout}.png"))
            page.close()
        browser.close()
    print(f"Wrote previews to {OUT}")


if __name__ == "__main__":
    sys.exit(main())
