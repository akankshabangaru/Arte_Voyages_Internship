"""Special Occasion Journey Planner demo page. Standard library only.

Run from the project root:
    python app/common_occasion_demo.py      (then open http://localhost:8005)

Paste an enquiry (or pick a sample), and the page shows what the planner understood (the
occasion, milestone, who it is for, its date and whether it falls during the trip, with the
words highlighted in the enquiry), the draft suggestions with their reasons, and a review
panel where the travel manager approves or rejects each one. Reviews are saved on this
computer only, in data/common_occasion/reviews.jsonl.

The server only listens on this computer (127.0.0.1) and logs nothing. The page inserts all
text with textContent or createElement, never as HTML.
"""

from __future__ import annotations

import argparse
import json
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pydantic import ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "app"))

from theme import THEME_CSS, masthead  # noqa: E402
from uc2_info import INFO_CSS, INFO_JS  # noqa: E402

from src.common_occasion import evaluate as EV  # noqa: E402
from src.common_occasion import review as R  # noqa: E402
from src.common_occasion.catalogue import default_catalogue  # noqa: E402
from src.common_occasion.planner import plan  # noqa: E402
from src.uc2_extractor import lexicon as lx  # noqa: E402

MAX_CHARS = 20_000
MAX_BODY = 100_000

# written for this demo; not taken from the gold or held-out sets
SAMPLES = [
    {"label": "English: 50th birthday in Udaipur",
     "text": "My husband turns 50 on 14 March and we will be in Udaipur from 10 to 20 March 2027 with our two "
             "kids. We love food, and I am vegetarian."},
    {"label": "French: 40th wedding anniversary in Kerala",
     "text": "Pour nos noces de rubis (40 ans de mariage !), mon épouse et moi rêvons du Kerala, du 3 au 15 "
             "novembre 2027. Au programme : cuisine locale et yoga."},
    {"label": "German: 25th wedding anniversary in Sri Lanka",
     "text": "Wir feiern unseren 25. Hochzeitstag am 12. Februar und möchten vom 5. bis 19. Februar 2027 nach "
             "Sri Lanka reisen. Wir lieben Tee und Fotografie."},
    {"label": "English: honeymoon and a birthday in the Maldives",
     "text": "Honeymoon in the Maldives, 20 Dec to 5 Jan, overwater villa please. My wife's birthday is on "
             "2 January."},
    {"label": "English: anniversary with children (adults-only left out)",
     "text": "We celebrate our 30th wedding anniversary in Kerala in December with our two children, aged 8 and 11."},
    {"label": "English: no occasion written (set it by hand)",
     "text": "Hello, we would like two weeks in Rajasthan in October, staying in palace hotels."},
]

INFO = {
    "results": "Read from the single scoring of 36 synthetic enquiries written after the planner was built (not "
               "blind). The set is frozen and is never scored again. Timing was the weakest part; it was improved "
               "afterwards and checked only on new example sentences (not blind), so these numbers do not show "
               "that change.",
    "understood": "Read by the Inquiry Extractor (rules only), then the planner works out the milestone, "
                  "who the occasion is for, its date and whether it falls during the trip (from its date, the "
                  "trip dates for Christmas or New Year, or words such as 'we'll celebrate it in Goa'). Nothing "
                  "is guessed: what is not written stays empty.",
    "points": "Points are fixed rules, set before any testing: made for this occasion 3, suits any celebration 1; "
              "same place or inside the requested area 3, wider area 2; each shared interest or accommodation 1. "
              "Being in the same country is not enough.",
    "catalogue": "Experiences written for this project, for every destination and occasion the extractor knows. "
                 "No prices or supplier names: the travel team arranges the details once a suggestion is approved.",
    "override": "The extractor misses some occasions (it found 40% of them in its locked test), so the travel "
                "manager can set the occasion by hand.",
    "review": "Approve or reject each suggestion. The review is saved on this computer only. It is a record of "
              "decisions, not training data.",
    "draft": "A starting point for a message to the client, built from the approved suggestions. Edit it before "
             "sending; it is never sent automatically.",
    "price": "Suggestions linked to a hotel stay show a rough nightly rate and range from Hotel Rate "
             "Prediction. Its inputs come from the enquiry (dates, adults, children, type of stay); anything "
             "missing takes a stated default. The model learned from two Portuguese hotels (2015-2016 prices), "
             "so it is a rough guide in EUR, not a quote.",
}

# Look of the parts only this page has (the shared look is in theme.py).
PAGE_CSS = """
  .tag { font-family: var(--display); font-style: italic; font-size: 19px; padding: 0; border: none;
         background: none; color: var(--accent); }
  .samples { gap: 4px 6px; margin: 6px 0 14px; }
  .samples button { border: none; background: none; padding: 2px 4px; font-family: var(--text); font-size: 16px;
                    color: var(--accent); text-decoration: underline; text-decoration-color: var(--marigold);
                    text-underline-offset: 4px; }
  .samples button:hover { color: var(--accent-deep); text-decoration-thickness: 2px; }
  textarea { min-height: 120px; font-size: 18px; }
  .row { gap: 14px; margin-top: 14px; }
  .row > label { font-family: var(--label); font-size: 16px; color: var(--muted); }
  .row > label select { font-size: 16px; color: var(--ink); margin-left: 8px; }
  .enquiry { background: #fffdf9; border: 1px solid var(--line); border-left: 3px solid var(--marigold); border-radius: 2px;
             padding: 18px 22px; font-size: 19px; line-height: 2; }
  mark { color: var(--ink); padding: 2px 4px; border-radius: 2px; }
  .k-occasion { background: #f7d995; } .k-milestone { background: #f1cc9c; } .k-who { background: #d6d3ee; }
  .k-date { background: #c4def0; } .k-place { background: #bddfd9; } .k-interest { background: #eec2cf; }
  .legend { display: flex; flex-wrap: wrap; gap: 6px 18px; margin: 4px 0 10px; }
  .legend mark { background: none !important; padding: 0; font-family: var(--label); font-size: 14px; color: var(--muted);
                 display: inline-flex; align-items: center; gap: 7px; margin: 0; }
  .legend mark::before { content: ""; width: 12px; height: 12px; border: 1px solid rgba(31,36,48,0.15); }
  .legend .k-occasion::before { background: #f7d995; } .legend .k-milestone::before { background: #f1cc9c; }
  .legend .k-who::before { background: #d6d3ee; } .legend .k-date::before { background: #c4def0; }
  .legend .k-place::before { background: #bddfd9; } .legend .k-interest::before { background: #eec2cf; }
  .flags { list-style: none; padding: 0; }
  .flags li { margin: 6px 0; padding: 8px 14px; border-left: 3px solid var(--terracotta); background: var(--terracotta-soft);
              font-size: 16px; font-style: italic; }
  .flag-missing, .flag-ambiguous { color: #74311a; }
  .flag-check { color: #2f3d8f; border-left-color: #2f3d8f !important; background: #e8e9f4 !important; }
  .card { background: #fffdf9; border: 1px solid var(--line); border-top: 3px solid var(--accent); border-radius: 2px;
          padding: 18px 24px 16px; margin: 16px 0; transition: border-color 0.2s, background 0.2s; }
  .card.approved { border-color: #b9d5c5; border-top-color: var(--jade); background: #f4f9f6; }
  .card.rejected { border-top-color: var(--line-strong); background: #f6f0e6; opacity: 0.65; }
  .card h3 { font-size: 27px; margin: 0 0 2px; color: var(--ink); }
  .pts { float: right; font-family: var(--display); font-size: 30px; line-height: 1; color: var(--accent);
         text-align: right; margin: 0 0 6px 16px; }
  .reasons { margin: 10px 0 8px; padding-left: 20px; }
  .reasons li::marker { color: var(--marigold); }
  .quote { font-style: italic; color: #6b5f4f; }
  .note { color: var(--terracotta); font-size: 16px; font-style: italic; }
  .price { margin-top: 10px; padding: 12px 16px; border-left: 3px solid var(--marigold); background: var(--marigold-soft);
           border-radius: 0; font-size: 16px; }
  .price strong { color: #6b4208; font-weight: 600; }
  .price summary { cursor: pointer; color: var(--accent); margin-top: 4px; font-family: var(--label); }
  .decide { gap: 0; margin-top: 14px; }
  .decide label { font-family: var(--label); font-size: 15px; padding: 5px 14px; border: 1px solid var(--line-strong);
                  margin-right: -1px; cursor: pointer; background: var(--sheet); }
  .decide label:has(input[value="approved"]:checked) { background: var(--jade); border-color: var(--jade); color: #fff; }
  .decide label:has(input[value="rejected"]:checked) { background: var(--terracotta); border-color: var(--terracotta); color: #fff; }
  .decide label:has(input[value=""]:checked) { background: #ece2d1; }
  .decide input[type=radio] { position: absolute; opacity: 0; width: 1px; height: 1px; }
  .decide label:focus-within { outline: 2px solid var(--marigold); outline-offset: 2px; }
  .decide input[type=text] { font-size: 15px; padding: 6px 12px; margin-left: 14px; }
  #draft { min-height: 170px; font-size: 17px; background: #fffdf9; }
  #results td:first-child { color: var(--muted); width: 36%; font-family: var(--label); }
  #results td:last-child { font-family: var(--display); font-size: 20px; }
"""


PAGE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Special Occasion Journey Planner</title>
<style>
  body { font-family: Arial, Helvetica, sans-serif; font-size: 21px; line-height: 1.5; color: #111; background: #fff; margin: 0; }
  main { max-width: 1200px; margin: 0 auto; padding: 20px; }
  h1 { font-size: 32px; margin: 0 0 4px; }
  h2 { font-size: 25px; margin: 30px 0 8px; border-bottom: 2px solid #1f4e8c; padding-bottom: 4px; }
  .small { font-size: 18px; color: #444; }
  .tag { display: inline-block; font-size: 16px; padding: 2px 10px; border-radius: 12px; background: #fde7c8;
         border: 1px solid #c2410c; margin-right: 6px; }
  textarea { width: 100%; box-sizing: border-box; font: inherit; font-size: 20px; padding: 10px; min-height: 110px;
             border: 2px solid #888; border-radius: 6px; }
  select, input[type=text] { font: inherit; font-size: 19px; padding: 6px 8px; border: 2px solid #888; border-radius: 6px; }
  button { font-size: 18px; padding: 8px 14px; border-radius: 6px; border: 2px solid #555; background: #f2f2f2; cursor: pointer; }
  button.primary { background: #1f4e8c; color: #fff; border-color: #1f4e8c; font-weight: bold; }
  .samples { display: flex; flex-wrap: wrap; gap: 8px; margin: 8px 0 12px; }
  .samples button { font-size: 16px; }
  .row { display: flex; flex-wrap: wrap; gap: 14px; align-items: center; margin-top: 10px; }
  .enquiry { border: 2px solid #ccc; border-radius: 6px; padding: 12px 16px; background: #fafafa; white-space: pre-wrap; }
  mark { padding: 1px 3px; border-radius: 4px; }
  .k-occasion { background: #fde68a; } .k-milestone { background: #fdba74; } .k-who { background: #c4b5fd; }
  .k-date { background: #93c5fd; } .k-place { background: #86efac; } .k-interest { background: #f9a8d4; }
  .legend mark { margin-right: 8px; font-size: 16px; }
  table { width: 100%; border-collapse: collapse; margin-top: 8px; }
  th, td { text-align: left; padding: 8px 10px; border-bottom: 1px solid #ccc; vertical-align: top; }
  th { background: #eef1f5; }
  .flags li { margin: 4px 0; }
  .flag-missing { color: #9a3412; } .flag-ambiguous { color: #9b1c1c; } .flag-check { color: #1e40af; }
  .card { border: 2px solid #ccc; border-radius: 8px; padding: 12px 16px; margin: 12px 0; }
  .card.approved { border-color: #15803d; background: #f0fdf4; }
  .card.rejected { border-color: #9b1c1c; background: #fef2f2; opacity: 0.8; }
  .card h3 { margin: 0; font-size: 22px; }
  .pts { float: right; font-weight: bold; color: #1f4e8c; }
  .reasons { margin: 6px 0; padding-left: 22px; }
  .quote { color: #555; font-style: italic; }
  .note { color: #9a3412; font-size: 18px; }
  .price { margin-top: 6px; padding: 6px 10px; border-left: 4px solid #1f4e8c; background: #f3f6fb; font-size: 18px; }
  .price details { margin-top: 4px; } .price ul { margin: 4px 0; padding-left: 22px; }
  .decide { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; margin-top: 8px; }
  .decide input[type=text] { flex: 1; min-width: 220px; }
  .error { color: #9b1c1c; font-weight: bold; }
__INFO_CSS__
__THEME_CSS__
</style>
</head>
<body class="t-planner">
__MASTHEAD__
<main>
  <p><span class="tag" id="catalogue-tag"></span><span data-info-slot="catalogue"></span></p>

  <h2>1. Enquiry</h2>
  <div class="samples" id="samples"></div>
  <textarea id="text" maxlength="20000" placeholder="Paste a travel enquiry in English, French or German"></textarea>
  <div class="row">
    <label>Occasion <select id="occasion"></select></label><span data-info-slot="override"></span>
    <button class="primary" id="go" type="button">Plan suggestions</button>
    <span id="status" class="small"></span>
  </div>

  <div id="result" hidden>
    <h2>2. What the planner understood<span data-info-slot="understood"></span></h2>
    <div class="legend small">
      <mark class="k-occasion">occasion</mark><mark class="k-milestone">milestone</mark><mark class="k-who">who</mark>
      <mark class="k-date">occasion date</mark><mark class="k-place">destination</mark><mark class="k-interest">interest</mark>
    </div>
    <div class="enquiry" id="highlighted"></div>
    <table><thead><tr><th>Occasion</th><th>Milestone</th><th>For</th><th>Date</th><th>During the trip?</th></tr></thead>
      <tbody id="occasions"></tbody></table>
    <p class="small" id="dest"></p>
    <ul class="flags" id="flags"></ul>

    <h2>3. Draft suggestions<span data-info-slot="points"></span><span data-info-slot="price"></span></h2>
    <div id="suggestions"></div>
    <div id="excluded"></div>

    <h2>4. Travel manager review<span data-info-slot="review"></span></h2>
    <div class="row"><input type="text" id="reviewer-note" maxlength="500" placeholder="Note for the file (optional)" style="flex:1">
      <button class="primary" id="save" type="button">Save review</button></div>
    <p id="save-status" class="small"></p>
    <h3>Draft message for the client<span data-info-slot="draft"></span></h3>
    <textarea id="draft" placeholder="Approve suggestions to build a draft"></textarea>
  </div>

  <h2>How well it works<span data-info-slot="results"></span></h2>
  <table id="results"><tbody></tbody></table>
</main>
<script>
const STATE = __STATE__;
function el(tag, text, cls) {
  const node = document.createElement(tag);
  if (text !== undefined && text !== null) node.textContent = String(text);
  if (cls) node.className = cls;
  return node;
}
const $ = (id) => document.getElementById(id);
let current = null;      // the last plan
let request = null;      // what produced it

for (const s of STATE.samples) {
  const b = el("button", s.label);
  b.type = "button";
  b.addEventListener("click", () => { $("text").value = s.text; $("occasion").value = ""; run(); });
  $("samples").appendChild(b);
}
const anyOpt = el("option", "From the enquiry"); anyOpt.value = ""; $("occasion").appendChild(anyOpt);
for (const o of STATE.occasions) { const opt = el("option", o); opt.value = o; $("occasion").appendChild(opt); }
$("catalogue-tag").textContent = "Experience list: " + STATE.catalogue_size + " ideas";
const resultsBody = document.querySelector("#results tbody");
if (!STATE.results) {
  const tr = el("tr"); tr.appendChild(el("td", "Not scored yet.")); resultsBody.appendChild(tr);
} else {
  for (const [what, value] of STATE.results) {
    const tr = el("tr"); tr.appendChild(el("td", what)); tr.appendChild(el("td", value)); resultsBody.appendChild(tr);
  }
}

function prettyDate(pd) {
  if (!pd) return "";
  const months = ["January","February","March","April","May","June","July","August","September","October","November","December"];
  return (pd.day ? pd.day + " " : "") + months[pd.month - 1] + (pd.year ? " " + pd.year : "");
}
function ordinal(n) {
  const s = (n % 100 >= 11 && n % 100 <= 13) ? "th" : ({1: "st", 2: "nd", 3: "rd"}[n % 10] || "th");
  return n + s;
}

function highlight(text, marks) {
  const box = $("highlighted");
  box.textContent = "";
  marks.sort((a, b) => a.start - b.start || b.end - a.end);
  let pos = 0;
  for (const m of marks) {
    if (m.start < pos) continue;             // overlapping marks are skipped, never nested
    if (m.start > pos) box.appendChild(document.createTextNode(text.slice(pos, m.start)));
    const mark = el("mark", text.slice(m.start, m.end), "k-" + m.kind);
    mark.title = m.kind;
    box.appendChild(mark);
    pos = m.end;
  }
  if (pos < text.length) box.appendChild(document.createTextNode(text.slice(pos)));
}

function marksFor(p) {
  const marks = [];
  const add = (span, kind) => { if (span) marks.push({start: span.start, end: span.end, kind}); };
  for (const d of p.occasions) {
    add(d.milestone_evidence, "milestone"); add(d.who_evidence, "who"); add(d.date_evidence, "date"); add(d.evidence, "occasion");
  }
  for (const e of p.profile.evidence) {
    if (e.field === "destination") add(e, "place");
    if (e.field === "interests") add(e, "interest");
  }
  return marks;
}

function show(p, text) {
  current = p;
  $("result").hidden = false;
  highlight(text, marksFor(p));
  const tb = $("occasions"); tb.textContent = "";
  if (!p.occasions.length) {
    const tr = el("tr"); const td = el("td", "No occasion found. Choose one above to plan by hand."); td.colSpan = 5;
    tr.appendChild(td); tb.appendChild(tr);
  }
  for (const d of p.occasions) {
    const tr = el("tr");
    tr.appendChild(el("td", d.occasion + (p.occasion_source === "enquiry" ? "" : " (set by hand)")));
    tr.appendChild(el("td", d.milestone ? ordinal(d.milestone) : "-"));
    tr.appendChild(el("td", d.who || "-"));
    tr.appendChild(el("td", d.date ? prettyDate(d.date) : (d.date_readings.length ? "unclear: " + d.date_readings.map(prettyDate).join(" or ") : "-")));
    let timing = d.timing + (d.trip_day ? " (day " + d.trip_day + ")" : "");
    if (d.timing_note) timing += " - " + d.timing_note;
    tr.appendChild(el("td", timing));
    tb.appendChild(tr);
  }
  $("dest").textContent = "Destinations: " + (p.destinations.join(", ") || "none found");
  const fl = $("flags"); fl.textContent = "";
  for (const f of p.flags) fl.appendChild(el("li", f.kind + ": " + f.message, "flag-" + f.kind));

  const box = $("suggestions"); box.textContent = "";
  if (!p.suggestions.length) box.appendChild(el("p", "No suggestions.", "small"));
  p.suggestions.forEach((s, i) => {
    const card = el("div", null, "card");
    card.dataset.id = s.experience_id;
    const h = el("h3", (i + 1) + ". " + s.title);
    h.appendChild(el("span", s.points + " points", "pts"));
    card.appendChild(h);
    card.appendChild(el("div", s.summary, "small"));
    const ul = el("ul", null, "reasons");
    for (const r of s.reasons) {
      const li = el("li", "+" + r.points + " " + r.kind + ": " + r.text);
      if (r.evidence) li.appendChild(el("span", '  "' + r.evidence.text + '"', "quote"));
      ul.appendChild(li);
    }
    card.appendChild(ul);
    for (const n of s.notes) card.appendChild(el("div", "Note: " + n, "note"));
    if (s.price) card.appendChild(priceBox(s.price));
    const row = el("div", null, "decide");
    for (const [value, label] of [["approved", "Approve"], ["rejected", "Reject"], ["", "Undecided"]]) {
      const lab = el("label");
      const radio = document.createElement("input");
      radio.type = "radio"; radio.name = "d-" + s.experience_id; radio.value = value;
      if (value === "") radio.checked = true;
      radio.addEventListener("change", () => { card.className = "card " + value; buildDraft(); });
      lab.appendChild(radio); lab.appendChild(document.createTextNode(" " + label));
      row.appendChild(lab);
    }
    const note = document.createElement("input");
    note.type = "text"; note.maxLength = 500; note.placeholder = "Note (optional)"; note.className = "dnote";
    row.appendChild(note);
    card.appendChild(row);
    box.appendChild(card);
  });
  const ex = $("excluded"); ex.textContent = "";
  if (p.excluded.length) {
    ex.appendChild(el("p", "Left out:", "small"));
    const ul = el("ul", null, "small");
    for (const e of p.excluded) ul.appendChild(el("li", e.title + " - " + e.reason));
    ex.appendChild(ul);
  }
  $("save-status").textContent = "";
  buildDraft();
}

function eur(x) { return Math.round(x) + " EUR"; }
function priceBox(pr) {
  const box = el("div", null, "price");
  if (!pr.available) { box.appendChild(el("div", "Price guide: " + pr.message)); return box; }
  box.appendChild(el("strong", "Price guide: about " + eur(pr.rate) + " a night, range " +
    Math.round(pr.low) + "-" + eur(pr.high)));
  box.appendChild(el("span", "  (" + pr.stay_type + ", priced as the model's " + pr.hotel_model + ")", "small"));
  const det = el("details");
  det.appendChild(el("summary", "Inputs used for this price"));
  const ul = el("ul");
  for (const f of pr.from_enquiry) ul.appendChild(el("li", "From the enquiry: " + f));
  for (const d of pr.defaults_used) ul.appendChild(el("li", "Default: " + d));
  det.appendChild(ul);
  box.appendChild(det);
  box.appendChild(el("div", pr.note, "small"));
  return box;
}

function decisions() {
  const out = [];
  for (const card of document.querySelectorAll("#suggestions .card")) {
    const chosen = card.querySelector("input[type=radio]:checked");
    if (chosen && chosen.value) out.push({experience_id: card.dataset.id, decision: chosen.value,
                                          note: card.querySelector(".dnote").value});
  }
  return out;
}

function buildDraft() {
  if (!current) return;
  const approved = decisions().filter((d) => d.decision === "approved").map((d) => d.experience_id);
  if (!approved.length) { $("draft").value = ""; return; }
  const d = current.occasions[0];
  let what = "your trip";
  if (d) what = "the " + (d.milestone ? ordinal(d.milestone) + " " : "") + d.occasion;
  const lines = ["To make " + what + " special, we would love to arrange:"];
  let priced = false;
  for (const s of current.suggestions) {
    if (!approved.includes(s.experience_id)) continue;
    const od = current.occasions.find((o) => o.occasion === s.occasion);
    const when = od && od.date && od.timing === "during the trip" ? " (on " + prettyDate(od.date) + ")" : "";
    lines.push("- " + s.title + when);
    if (s.price && s.price.available) {
      lines.push("  Rough price guide for the stay (" + s.price.stay_type + "): about " + eur(s.price.rate) +
                 " a night (range " + Math.round(s.price.low) + "-" + eur(s.price.high) + ")");
      priced = true;
    } else if (s.price) {
      lines.push("  Price for the stay: not available yet");
    }
  }
  if (priced) lines.push("", "The price guide is a rough estimate in EUR from a model that learned from two " +
    "Portuguese hotels. It is not a quote; we will confirm the real price with the hotel.");
  lines.push("", "Please let us know what you think, and we will take care of the details.");
  $("draft").value = lines.join("\\n");
}

async function run() {
  const text = $("text").value.trim();
  if (!text) { $("status").textContent = "Paste an enquiry first."; return; }
  const occ = $("occasion").value;
  request = {text, occasions: occ ? [occ] : null};
  $("status").textContent = "Working...";
  try {
    const r = await fetch("/plan", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(request)});
    const data = await r.json();
    if (!r.ok) { $("status").textContent = data.error || "Something went wrong."; $("status").className = "error"; return; }
    $("status").textContent = ""; $("status").className = "small";
    show(data.plan, text);
  } catch (e) { $("status").textContent = "The planner is not answering."; $("status").className = "error"; }
}
$("go").addEventListener("click", run);
// ?sample=N opens the page with sample N already planned (handy for a demo link)
const sampleNo = new URLSearchParams(location.search).get("sample");
if (sampleNo !== null && STATE.samples[Number(sampleNo)]) { $("text").value = STATE.samples[Number(sampleNo)].text; run(); }

$("save").addEventListener("click", async () => {
  const ds = decisions();
  if (!current || !ds.length) { $("save-status").textContent = "Approve or reject at least one suggestion first."; return; }
  const body = {...request, decisions: ds, reviewer_note: $("reviewer-note").value};
  const r = await fetch("/review", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  const data = await r.json();
  if (!r.ok) { $("save-status").textContent = data.error || "Could not save."; return; }
  $("save-status").textContent = "Saved on this computer.";
});
__INFO_JS__
</script>
</body>
</html>
"""


def _script_json(data) -> str:
    # json.dumps output is safe inside a script block once "</" is escaped
    return json.dumps(data, ensure_ascii=False).replace("</", "<\\/")


def test_results(path: Path = EV.RESULTS) -> list[list[str]] | None:
    """Rows for the results table, read from the single scoring (results.json); None if not scored."""
    try:
        r = json.loads(path.read_text(encoding="utf-8"))
        m = r["occasion_found"]["all"]
        rows = [["Tested on", f"{r['enquiries']} example enquiries in English, French and German, scored once"],
                ["Occasion found", f"F1 {m['f1']:.2f} (right when it says so: {m['precision']:.2f}, "
                                   f"found: {m['recall']:.2f})"]]
        names = {"milestone": "Milestone (50th, 25th...)", "who": "Who it is for", "date": "Occasion date",
                 "timing": "During or outside the trip", "trip_day": "Which day of the trip"}
        rows += [[names[k], f"{v['accuracy']:.2f} correct"] for k, v in r["details_on_correct_occasions"].items()]
        return rows
    except (OSError, ValueError, KeyError, TypeError):
        return None


def page_state(reviews_path: Path = R.REVIEWS_FILE, results_path: Path = EV.RESULTS) -> dict:
    return {"samples": SAMPLES, "occasions": list(lx.OCCASIONS),
            "catalogue_size": len(default_catalogue().experience),
            "results": test_results(results_path)}


def render_page(reviews_path: Path = R.REVIEWS_FILE, results_path: Path = EV.RESULTS) -> bytes:
    page = PAGE.replace("__STATE__", _script_json(page_state(reviews_path, results_path)))
    page = page.replace("__MASTHEAD__", masthead(
        "Special Occasion Journey Planner", "For birthdays, anniversaries and other milestones",
        "Special Occasion Journey Planner",
        "Uses the Inquiry Extractor to read the enquiry and Hotel Rate Prediction for a rough price. It finds "
        "birthdays, anniversaries and other milestones in a trip request and drafts personal experiences. "
        "A travel manager reviews every suggestion before anything reaches the client."))
    page = page.replace("__THEME_CSS__", THEME_CSS + PAGE_CSS)
    page = page.replace("__INFO_CSS__", INFO_CSS).replace("__INFO_JS__", INFO_JS.replace("__INFO__", _script_json(INFO)))
    return page.encode("utf-8")


def handle_plan(data) -> tuple[int, dict]:
    if not isinstance(data, dict) or not isinstance(data.get("text"), str) or not data["text"].strip():
        return 400, {"error": "send {\"text\": \"...\"} with the enquiry"}
    if len(data["text"]) > MAX_CHARS:
        return 400, {"error": f"the enquiry is longer than {MAX_CHARS} characters"}
    occasions = data.get("occasions")
    if occasions is not None and (not isinstance(occasions, list) or not all(isinstance(o, str) for o in occasions)):
        return 400, {"error": "occasions must be a list of occasion names"}
    try:
        p = plan(data["text"], occasions=occasions)
    except ValueError:
        return 400, {"error": "unknown occasion"}
    return 200, {"plan": p.model_dump(mode="json")}


def handle_review(data, path: Path = R.REVIEWS_FILE) -> tuple[int, dict]:
    try:
        req = R.ReviewRequest.model_validate(data)
        R.save_review(req, path)
    except ValidationError:
        return 400, {"error": "the review is not complete or not valid"}
    except ValueError as err:
        return 400, {"error": str(err)}
    return 200, {"saved": True, "review_count": R.count_reviews(path)}


class Handler(BaseHTTPRequestHandler):
    reviews_path: Path = R.REVIEWS_FILE

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: dict) -> None:
        self._send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:
        if self.path.split("?", 1)[0] in ("/", "/index.html"):   # "/?sample=0" opens a sample
            self._send(200, render_page(self.reviews_path), "text/html; charset=utf-8")
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self) -> None:
        if self.path not in ("/plan", "/review"):
            self._json(404, {"error": "not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            data = json.loads(self.rfile.read(length).decode("utf-8")) if 0 < length <= MAX_BODY else None
        except ValueError:
            data = None
        if self.path == "/plan":
            status, out = handle_plan(data)
        else:
            status, out = handle_review(data, self.reviews_path)
        self._json(status, out)

    def log_message(self, fmt, *args) -> None:  # nothing is logged
        pass


def make_server(port: int, reviews_path: Path = R.REVIEWS_FILE) -> ThreadingHTTPServer:
    Handler.reviews_path = reviews_path
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Special Occasion Journey Planner demo page.")
    parser.add_argument("--port", type=int, default=8005)
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    server = make_server(args.port)
    print(f"Special Occasion Journey Planner running at http://localhost:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
