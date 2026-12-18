"""Render the plugin templates locally and screenshot them."""

import json
import sys
from pathlib import Path

from liquid import Environment

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "plugin" / "src"
OUT = ROOT / "preview-out"
CSS = "https://trmnl.com/css/latest/plugins.css"
JS = "https://trmnl.com/js/latest/plugins.js"
# Each layout with the mashup it sits in (full has none).
LAYOUTS = {
    "full": None,
    "half_horizontal": "1Tx1B",
    "half_vertical": "1Lx1R",
    "quadrant": "2x2",
}
# Screen classes, then the width and height the framework draws at.
DEVICES = {
    "og": ("screen--og screen--md screen--1bit", 800, 480),
    "x": ("screen--v2 screen--lg screen--density-2x screen--4bit", 1872, 1404),
    "x_portrait": ("screen--v2 screen--lg screen--density-2x screen--4bit "
                   "screen--portrait", 1404, 1872),
}

_env = Environment()


def render(layout: str, data: dict) -> str:
    """Render plugin/src/<layout>.liquid with the given variables."""
    source = (SRC / f"{layout}.liquid").read_text(encoding="utf-8")
    return _env.parse(source).render(data)


def wrap(layout: str, markup: str, device: str = "og") -> str:
    """Put rendered markup in a full page for one device."""
    view = f"<div class=\"view view--{layout}\">\n{markup}\n</div>"
    if LAYOUTS[layout]:
        view = f"<div class=\"mashup mashup--{LAYOUTS[layout]}\">{view}</div>"
    return (
        "<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\">\n"
        f"<link rel=\"stylesheet\" href=\"{CSS}\">\n"
        f"<script src=\"{JS}\"></script>\n"
        "<style>body{margin:0;background:#fff}</style></head>\n"
        "<body class=\"environment trmnl\">\n"
        f"<div class=\"screen {DEVICES[device][0]}\">{view}</div>\n"
        "</body></html>\n"
    )


def main() -> None:
    sample = json.loads(
        (ROOT / "plugin" / "preview" / "sample.json").read_text(encoding="utf-8"))
    OUT.mkdir(exist_ok=True)
    for device in DEVICES:
        for layout in LAYOUTS:
            (OUT / f"{device}-{layout}.html").write_text(
                wrap(layout, render(layout, sample), device), encoding="utf-8")
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        print("Playwright not installed; wrote HTML only.")
        return
    with sync_playwright() as p:
        browser = None
        # Playwright's own Chromium, then an installed Chrome or Edge.
        for channel in (None, "chrome", "msedge"):
            try:
                browser = p.chromium.launch(channel=channel)
                break
            except Exception as exc:
                error = exc
        if browser is None:
            print(f"No browser available ({error}); wrote HTML only.")
            return
        for device, (_, w, h) in DEVICES.items():
            page = browser.new_page(viewport={"width": w, "height": h})
            for layout in LAYOUTS:
                page.goto((OUT / f"{device}-{layout}.html").as_uri())
                page.wait_for_timeout(500)
                page.screenshot(path=str(OUT / f"{device}-{layout}.png"))
            page.close()
        browser.close()
    print(f"Wrote previews to {OUT}")


if __name__ == "__main__":
    sys.exit(main())
