"""Capture each Argos view on a fictitious API, in both themes.

Usage (Playwright and its Chromium installed in a dedicated venv):
    $PLAYWRIGHT_VENV/bin/python scripts/capture.py

Builds the web app, serves web/dist/ and a simulated /api/ on a free local port
(fictitious data from scripts/capture-fixture.json, report from examples/), freezes
the browser clock, and writes docs/screenshots/{view}-{theme}.png for each view of
the navigation and theme in dark, light. No backend, network, LLM or real data.
"""

import functools
import json
import os
import subprocess
import threading
from datetime import datetime
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlparse

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
WEB = ROOT / "web"
DIST = WEB / "dist"
FIXTURE = json.loads(
    (ROOT / "scripts" / "capture-fixture.json").read_text(encoding="utf-8")
)
OUT_DIR = ROOT / "docs" / "screenshots"

THEMES = ["dark", "light"]
THEME_KEY = "argos-theme"  # localStorage key read by web/src/ThemeSwitch.tsx
MESSAGES_KEY = "argos-assistant-messages"  # read by web/src/views/AssistantView.tsx
VIEWS = {
    "home": "Homepage",
    "watch": "Flux",
    "assistant": "Assistants",
    "analysis": "Data Analysis",
    "health": "Santé",
    "config": "Config",
}
VIEWPORT = {"width": 1280, "height": 800}


def api_payload(path: str):
    """Fictitious answer of the simulated API for one endpoint (AI mode)."""

    endpoint = path.removeprefix("/api")
    articles = FIXTURE["articles"]

    # signaux
    if endpoint == "/articles/favorites":
        return {"articles": [a for a in articles if a["id"] in FIXTURE["favorites"]]}
    if endpoint == "/articles/p0":
        return {"articles": [a for a in articles if a["priorité"] == 0]}
    if endpoint == "/articles/feedback":
        return {"articles": [a for a in articles if a["candidate"]]}
    if endpoint.startswith("/articles"):
        return {"articles": articles}

    # état, santé et configuration
    simple = {
        "/sources": FIXTURE["sources"],
        "/stats": FIXTURE["stats"],
        "/refresh": FIXTURE["refresh"],
        "/health/app": FIXTURE["health_app"],
        "/health/sources": {"sources": FIXTURE["health_sources"]},
        "/collection/runs": {"runs": FIXTURE["runs"]},
        "/views": [],
    }
    if endpoint in simple:
        return simple[endpoint]
    if endpoint == "/summary":
        report = ROOT / FIXTURE["summary"]
        return {
            "content": report.read_text(encoding="utf-8"),
            "updated_at": FIXTURE["now"],
            "filename": report.name,
        }
    if endpoint.startswith("/config/"):
        relative = FIXTURE["config_files"].get(endpoint.removeprefix("/config/"))
        return {
            "content": (ROOT / relative).read_text(encoding="utf-8") if relative else ""
        }

    return {}


class Handler(SimpleHTTPRequestHandler):
    """Static files of web/dist/ with an SPA fallback, and the simulated /api/."""

    def log_message(self, format, *args):
        pass

    def do_GET(self):
        path = urlparse(self.path).path
        if path.startswith("/api/"):
            self.send_json(api_payload(path))
            return
        if not (DIST / path.lstrip("/")).is_file():
            self.path = "/index.html"
        super().do_GET()

    def do_POST(self):
        self.send_json(api_payload(urlparse(self.path).path))

    def send_json(self, payload) -> None:
        body = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def serve() -> ThreadingHTTPServer:
    """Serve web/dist/ and the simulated API on 127.0.0.1 with a free port."""

    handler = functools.partial(Handler, directory=str(DIST))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    return server


def shoot(page, path: Path) -> None:
    """Screenshot the page at full document height once network, fonts and paint have settled."""

    # settle
    page.wait_for_load_state("networkidle")
    page.evaluate("document.fonts.ready")
    page.wait_for_timeout(400)

    # viewport as tall as the document, then back to the base size
    height = page.evaluate("document.documentElement.scrollHeight")
    page.set_viewport_size(
        {"width": VIEWPORT["width"], "height": max(VIEWPORT["height"], height)}
    )
    page.wait_for_timeout(150)
    page.screenshot(path=path)
    page.set_viewport_size(VIEWPORT)


def capture_theme(browser, url: str, theme: str) -> list[Path]:
    """Capture every view of the navigation for one theme."""

    # fresh context: theme and conversation stored before the app reads them
    context = browser.new_context(
        viewport=VIEWPORT, locale="fr-FR", timezone_id="Europe/Paris"
    )
    messages = json.dumps(FIXTURE["assistant_messages"])
    context.add_init_script(
        f"localStorage.setItem('{THEME_KEY}', '{theme}');"
        f"localStorage.setItem('{MESSAGES_KEY}', {json.dumps(messages)});"
    )
    page = context.new_page()
    page.clock.set_fixed_time(datetime.fromisoformat(FIXTURE["now"]))
    errors = []
    page.on("pageerror", lambda error: errors.append(str(error)))
    written = []

    # une capture par vue
    page.goto(url)
    for view, label in VIEWS.items():
        page.get_by_role("button", name=label, exact=True).click()
        path = OUT_DIR / f"{view}-{theme}.png"
        shoot(page, path)
        written.append(path)

    context.close()
    if errors:
        raise RuntimeError(f"page errors ({theme}): {errors}")

    return written


def main() -> None:
    """Build the app, then capture both themes."""

    # build sans lien d'accueil
    environment = {k: v for k, v in os.environ.items() if k != "VITE_HOME_URL"}
    subprocess.run(["npm", "run", "build"], cwd=WEB, check=True, env=environment)
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    server = serve()
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    written = []
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            for theme in THEMES:
                written += capture_theme(browser, url, theme)
            browser.close()
    finally:
        server.shutdown()

    # logging
    log_content = "\n".join(str(path.relative_to(ROOT)) for path in written)
    print(log_content)


if __name__ == "__main__":
    main()
