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
sys.path.insert(0, str(ROOT / "app"))

from theme import JAALI, THEME_CSS  # noqa: E402

NOT_AVAILABLE = "not available"

CARDS = [
    {"key": "extractor", "title": "Inquiry Extractor", "subtitle": "English, French, German",
     "port": 8000, "check": "/",
     "description": "Reads a client's travel email and fills in a client profile: where, when, who is "
                    "travelling, budget, hotel wishes, food needs and special occasions. The words used are "
                    "highlighted in the email.",
     "links": [{"label": "Open", "port": 8000, "path": "/"}]},
    {"key": "rates", "title": "Hotel Rate Prediction", "subtitle": "Nightly rate and price range",
     "port": 8003, "check": "/",
     "description": "Estimates a nightly hotel rate and a likely price range for a booking, and explains "
                    "what drives the price.",
     "links": [{"label": "Open", "port": 8003, "path": "/"}]},
    {"key": "occasion", "title": "Special Occasion Journey Planner", "subtitle": "Uses the Inquiry Extractor and Hotel Rate Prediction",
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
__THEME_CSS__
  body.t-home main { background: transparent; box-shadow: none; padding: 0; margin-top: -78px; }
  .hero { padding-bottom: 120px; }
  .hero h1 { font-size: clamp(44px, 6vw, 76px); margin-bottom: 16px; }
  .hero .lede { font-size: 20px; max-width: 820px; }
  .cards { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 22px; }
  .card { display: flex; flex-direction: column; background: var(--sheet); border-radius: 22px; overflow: hidden;
          box-shadow: 0 1px 0 var(--line), 0 28px 50px -34px rgba(29,36,51,0.55);
          transition: transform 0.2s ease, box-shadow 0.2s ease; }
  .card:hover { transform: translateY(-4px); box-shadow: 0 1px 0 var(--line), 0 36px 60px -34px rgba(29,36,51,0.6); }
  .c-extractor { --c: #0e5e63; --c-deep: #08393c; }
  .c-rates { --c: #2f3d8f; --c-deep: #1a2259; }
  .c-occasion { --c: #9b3a4c; --c-deep: #5e1f2c; }
  .band { position: relative; height: 112px; padding: 16px 20px; box-sizing: border-box; color: #fdf8ee;
          background-color: var(--c-deep);
          background-image: url("data:image/svg+xml,__JAALI__"), linear-gradient(150deg, var(--c-deep), var(--c));
          display: flex; justify-content: space-between; align-items: flex-end; }
  .band::after { content: ""; position: absolute; left: 0; right: 0; bottom: 0; height: 4px;
                 background: repeating-linear-gradient(90deg, var(--marigold) 0 14px, transparent 14px 20px); }
  .num { font-family: var(--serif); font-size: 64px; line-height: 0.9; color: rgba(253,248,238,0.92); }
  .status { position: absolute; top: 14px; right: 16px; display: inline-flex; align-items: center; gap: 7px;
            font-size: 12px; letter-spacing: 0.14em; text-transform: uppercase; padding: 4px 11px;
            border-radius: 999px; background: rgba(0,0,0,0.22); color: #fdf8ee; }
  .dot { width: 9px; height: 9px; border-radius: 50%; background: #b9b0a2; flex: none; }
  .dot.up { background: #7fe0a0; box-shadow: 0 0 0 3px rgba(127,224,160,0.25); }
  .body { padding: 20px 24px 24px; display: flex; flex-direction: column; gap: 10px; flex: 1; }
  .sub { margin: 0; font-size: 12px; letter-spacing: 0.16em; text-transform: uppercase; color: var(--c); font-weight: 700; }
  .card h2 { margin: 0; font-size: 30px; line-height: 1.15; }
  .card h2::before { display: none; }
  .desc { margin: 0; color: #3e3a33; font-size: 17px; }
  dl { margin: 6px 0 0; padding-top: 12px; border-top: 1px solid var(--line); }
  dt { font-size: 12px; letter-spacing: 0.12em; text-transform: uppercase; color: var(--muted); }
  dd { margin: 2px 0 12px; font-family: var(--serif); font-size: 26px; line-height: 1.2; color: var(--c); }
  dd.missing { font-family: var(--sans); font-size: 16px; color: #a89f92; }
  .links { margin-top: auto; padding-top: 4px; }
  a.button { display: inline-block; font-size: 16px; font-weight: 600; padding: 11px 24px; border-radius: 999px;
             text-decoration: none; background: var(--c); color: #fffaf0; letter-spacing: 0.02em;
             box-shadow: 0 10px 22px -12px var(--c); transition: background 0.15s, transform 0.15s; }
  a.button:hover { background: var(--c-deep); transform: translateY(-1px); }
  .flow { margin: 34px 0 0; background: var(--sheet); border-radius: 22px; padding: 24px 28px;
          box-shadow: 0 1px 0 var(--line); }
  .flow h2 { margin: 0 0 16px; font-size: 26px; }
  .steps { display: grid; grid-template-columns: 1fr auto 1fr auto 1fr; align-items: center; gap: 12px; }
  .step { border: 1px solid var(--line); border-radius: 16px; padding: 14px 16px; background: #fbf5ea; }
  .step b { display: block; font-family: var(--serif); font-weight: 400; font-size: 20px; }
  .step span { font-size: 15px; color: var(--muted); }
  .step.s1 b { color: #0e5e63; } .step.s2 b { color: #9b3a4c; } .step.s3 b { color: #2f3d8f; }
  .arrow { font-family: var(--serif); font-size: 30px; color: var(--marigold); }
  @media (max-width: 860px) { .steps { grid-template-columns: 1fr; } .arrow { transform: rotate(90deg); justify-self: center; } }
  footer { text-align: center; border-top: none; }
</style>
</head>
<body class="t-home">
<div class="toran" aria-hidden="true"></div>
<header class="masthead hero"><div class="mast-inner">
  <p class="kicker">Internship project &middot; luxury South Asia travel</p>
  <h1>Kenexoft AI/ML</h1>
  <p class="lede">Three tools for a luxury South Asia travel company: read a client's email, price a hotel night
    and plan the celebration. Everything runs on this computer.</p>
</div></header>
<main>
  <div id="cards" class="cards"></div>
  <section class="flow">
    <h2>How the three fit together</h2>
    <div class="steps">
      <div class="step s1"><b>Inquiry Extractor</b><span>reads the client's email and fills in the profile</span></div>
      <div class="arrow" aria-hidden="true">&rarr;</div>
      <div class="step s2"><b>Special Occasion Journey Planner</b><span>finds the occasion and drafts experiences</span></div>
      <div class="arrow" aria-hidden="true">&larr;</div>
      <div class="step s3"><b>Hotel Rate Prediction</b><span>adds a rough nightly price to hotel ideas</span></div>
    </div>
  </section>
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
  const section = el("section", null, "card c-" + card.key);
  const band = el("div", null, "band");
  band.appendChild(el("span", String(CARDS.indexOf(card) + 1).padStart(2, "0"), "num"));
  const status = el("span", null, "status");
  const dot = el("span", null, "dot");
  dot.setAttribute("aria-hidden", "true");
  const state = el("span", "checking\\u2026", "state");
  status.appendChild(dot);
  status.appendChild(state);
  band.appendChild(status);
  section.appendChild(band);
  const body = el("div", null, "body");
  body.appendChild(el("p", card.subtitle, "sub"));
  body.appendChild(el("h2", card.title));
  body.appendChild(el("p", card.description, "desc"));
  const list = el("dl");
  for (const n of NUMBERS[card.key] || []) {
    list.appendChild(el("dt", n.label));
    list.appendChild(el("dd", n.value, n.value === "not available" ? "missing" : ""));
  }
  body.appendChild(list);
  const links = el("div", null, "links");
  card.links.forEach((link, i) => {
    const a = el("a", link.label + " \\u2192", i ? "button light" : "button");
    a.href = base(link) + link.path;
    a.target = "_blank";
    a.rel = "noopener";
    links.appendChild(a);
  });
  body.appendChild(links);
  section.appendChild(body);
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
    page = page.replace("__THEME_CSS__", THEME_CSS).replace("__JAALI__", JAALI)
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
