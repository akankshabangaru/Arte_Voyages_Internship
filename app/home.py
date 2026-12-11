"""Home page that links the project's tools (standard library only).

Run from the project root:
    python app/home.py            (then open http://localhost:8004)

One card per use case, with a short description, a live status dot (checked from the browser),
Open buttons and one or two headline numbers. The numbers are read from the project's results
files each time the page loads, never typed in here; a missing file shows "not available".
The server only listens on this computer (127.0.0.1). The page inserts all text with
textContent, never as HTML.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NOT_AVAILABLE = "not available"

CARDS = [
    {"key": "extractor", "title": "UC 2.2 Inquiry Extractor", "subtitle": "English, French, German",
     "port": 8000, "check": "/",
     "description": "Reads a client's travel email and fills in a client profile: where, when, who is "
                    "travelling, budget, hotel wishes, food needs and special occasions.",
     "links": [{"label": "Open", "port": 8000, "path": "/"},
               {"label": "Highlighter", "port": 8002, "path": "/"}]},
    {"key": "rates", "title": "UC 2.1 Hotel Rate Prediction", "subtitle": "Nightly rate and price range",
     "port": 8003, "check": "/",
     "description": "Estimates a nightly hotel rate and a likely price range for a booking, and explains "
                    "what drives the price.",
     "links": [{"label": "Open", "port": 8003, "path": "/"}]},
    {"key": "occasion", "title": "Special Occasion Journey Planner", "subtitle": "Common use case, built on UC 2.2 and UC 2.1",
     "port": 8005, "check": "/",
     "description": "Finds birthdays, anniversaries and other milestones in a trip request and suggests "
                    "personal experiences, with a rough price. A travel manager reviews them first.",
     "links": [{"label": "Open", "port": 8005, "path": "/"}]},
]
API = {"port": 8001, "path": "/docs", "check": "/health"}


def _json(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _number(label: str, read) -> dict:
    """One headline number. Anything missing or unreadable shows as not available."""
    try:
        value = read()
    except (TypeError, KeyError, IndexError, AttributeError, ValueError):
        value = None
    return {"label": label, "value": value if value else NOT_AVAILABLE}


def _fair_number(root: Path):
    try:
        text = (root / "docs" / "uc2_results.md").read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r"only fair number is the first held-out run\*\* \((\d\.\d\d) / (\d\.\d\d) / (\d\.\d\d)\)", text)
    return f"English {m.group(1)} / French {m.group(2)} / German {m.group(3)}" if m else None


def _catalogue_size(root: Path):
    try:
        text = (root / "src" / "common_occasion" / "catalogue.toml").read_text(encoding="utf-8")
    except OSError:
        return None
    return str(len(re.findall(r"^\[\[experience\]\]", text, re.M))) or None


def headline_numbers(root: Path = ROOT) -> dict[str, list[dict]]:
    rates = _json(root / "models" / "uc21_rates" / "metrics.json")
    calibrated = _json(root / "models" / "uc21_rates" / "calibration_metrics.json")
    occasion = _json(root / "data" / "common_occasion" / "testset" / "results.json")
    return {
        "extractor": [
            _number("Accuracy on unseen enquiries (F1, 1.00 is perfect)", lambda: _fair_number(root)),
        ],
        "rates": [
            _number("Average error on 2017 bookings (simple guess: 24.76 EUR)",
                    lambda: f"{rates['overall']['gradient_boosting']['mae']:.2f} EUR"),
            _number("Real rate inside the price range",
                    lambda: f"{calibrated['overall']['coverage'] * 100:.1f}% of bookings"),
        ],
        "occasion": [
            _number("Occasions found correctly (F1, 1.00 is perfect)",
                    lambda: "{f1:.2f}".format(**occasion["occasion_found"]["all"])),
            _number("Experience ideas", lambda: _catalogue_size(root)),
        ],
    }


PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Kenexoft AI/ML</title>
<style>
  body { font-family: Arial, Helvetica, sans-serif; font-size: 20px; line-height: 1.45; color: #1a1a1a;
         background: #ffffff; margin: 0; }
  main { max-width: 1200px; margin: 0 auto; padding: 24px 20px 40px; }
  h1 { font-size: 32px; margin: 0 0 6px; }
  h2 { font-size: 24px; margin: 0; }
  .small { font-size: 17px; color: #555; }
  .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(330px, 1fr)); gap: 18px; }
  .card { border: 2px solid #ccc; border-radius: 8px; padding: 16px 18px; display: flex; flex-direction: column; gap: 10px; }
  .title { display: flex; align-items: center; gap: 10px; }
  .dot { width: 16px; height: 16px; border-radius: 50%; background: #9a9a9a; flex: none; }
  .dot.up { background: #1d8a3a; }
  .state { font-size: 16px; color: #555; }
  dl { margin: 0; }
  dt { font-size: 16px; color: #555; }
  dd { margin: 0 0 8px; font-weight: bold; font-size: 22px; }
  dd.missing { font-weight: normal; color: #9a9a9a; font-size: 18px; }
  a.button { font-size: 18px; padding: 10px 18px; border-radius: 6px; text-decoration: none;
             background: #1f4e8c; color: #fff; font-weight: bold; }
  .sub { font-size: 16px; color: #555; margin: -6px 0 0 26px; }
  .links { display: flex; gap: 10px; margin-top: auto; }
  a.button.light { background: #fff; color: #1f4e8c; border: 2px solid #1f4e8c; }
  footer { margin-top: 32px; padding-top: 12px; border-top: 1px solid #ccc; color: #555; font-size: 17px; }
</style>
</head>
<body>
<main>
  <h1>Kenexoft AI/ML</h1>
  <p class="small">Three tools for a luxury South Asia travel company. Everything runs on this computer.</p>
  <div id="cards" class="cards"></div>
  <footer>All three tools are also available to other software through one API:
    <a id="api" target="_blank" rel="noopener">API documentation</a>.
    Numbers come from test runs recorded in the project's results files. A grey dot means the tool is not running.</footer>
</main>
<script>
const CARDS = __CARDS__;
const API = __API__;
const NUMBERS = __NUMBERS__;

function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}

function base(item) { return location.protocol + "//" + location.hostname + ":" + item.port; }
document.getElementById("api").href = base(API) + API.path;

const checks = [];
const box = document.getElementById("cards");
for (const card of CARDS) {
  const section = el("section", null, "card");
  const title = el("div", null, "title");
  const dot = el("span", null, "dot");
  dot.setAttribute("aria-hidden", "true");
  const state = el("span", "checking\\u2026", "state");
  title.appendChild(dot);
  title.appendChild(el("h2", card.title));
  title.appendChild(state);
  section.appendChild(title);
  section.appendChild(el("p", card.subtitle, "sub"));
  section.appendChild(el("p", card.description));
  const list = el("dl");
  for (const n of NUMBERS[card.key] || []) {
    list.appendChild(el("dt", n.label));
    list.appendChild(el("dd", n.value, n.value === "not available" ? "missing" : ""));
  }
  section.appendChild(list);
  const links = el("div", null, "links");
  card.links.forEach((link, i) => {
    const a = el("a", link.label, i ? "button light" : "button");
    a.href = base(link) + link.path;
    a.target = "_blank";
    a.rel = "noopener";
    links.appendChild(a);
  });
  section.appendChild(links);
  box.appendChild(section);
  checks.push({card, dot, state});
}

// A server counts as up if it answers at all. "no-cors" lets the browser ask without reading the reply.
async function answers(url) {
  const stop = new AbortController();
  const timer = setTimeout(() => stop.abort(), 3000);
  try {
    await fetch(url, {mode: "no-cors", cache: "no-store", signal: stop.signal});
    return true;
  } catch (err) {
    return false;
  } finally {
    clearTimeout(timer);
  }
}
async function refresh() {
  for (const c of checks) {
    const up = await answers(base(c.card) + c.card.check);
    c.dot.className = "dot" + (up ? " up" : "");
    c.state.textContent = up ? "running" : "not running";
  }
}
refresh();
setInterval(refresh, 15000);
</script>
</body>
</html>
"""


def _script_json(data) -> str:
    # json.dumps output is safe inside a script block once "</" is escaped
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def render_page(numbers: dict) -> bytes:
    page = PAGE.replace("__CARDS__", _script_json(CARDS))
    page = page.replace("__API__", _script_json(API))
    page = page.replace("__NUMBERS__", _script_json(numbers))
    return page.encode("utf-8")


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path in ("/", "/index.html"):
            body, status, kind = render_page(headline_numbers()), 200, "text/html; charset=utf-8"
        else:
            body, status, kind = b'{"error": "not found"}', 404, "application/json"
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt, *args) -> None:  # keep the console quiet
        pass


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Home page for the project's tools.")
    parser.add_argument("--port", type=int, default=8004)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Home page running at http://localhost:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
