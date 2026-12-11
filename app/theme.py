"""Shared look for every page: colours, type, the page header and common parts.

The look is meant to feel like a printed travel brochure rather than a software dashboard: warm
ivory paper, deep peacock, indigo and pomegranate inks, a marigold garland (toran) across the top
and a carved lattice (jaali) pattern in the header. Each tool has its own ink colour, set by a
class on <body>: t-home, t-extractor, t-rates or t-planner.

Type: Bodoni for titles and large figures, Sitka Text for reading, Candara for small labels and
buttons. All come with Windows or Office and have fallbacks, so nothing is downloaded and the
pages work without internet. The CSS goes after each page's own rules, so it decides the look.
"""

from __future__ import annotations

from urllib.parse import quote

HOME_PORT = 8004

# carved lattice tile: an eight-point star with rings, drawn as thin white lines
JAALI = quote(
    "<svg xmlns='http://www.w3.org/2000/svg' width='64' height='64' viewBox='0 0 64 64'>"
    "<g fill='none' stroke='#ffffff' stroke-opacity='0.10' stroke-width='1.2'>"
    "<rect x='18' y='18' width='28' height='28'/>"
    "<rect x='18' y='18' width='28' height='28' transform='rotate(45 32 32)'/>"
    "<circle cx='32' cy='32' r='6'/>"
    "<circle cx='0' cy='0' r='10'/><circle cx='64' cy='0' r='10'/>"
    "<circle cx='0' cy='64' r='10'/><circle cx='64' cy='64' r='10'/>"
    "</g></svg>", safe="")

THEME_CSS = """
  :root {
    --paper: #f4ecdf; --sheet: #fffbf3; --ink: #1f2430; --muted: #6d6458; --line: #e4d8c5; --line-strong: #c9b99f;
    --marigold: #d99a2b; --marigold-soft: #f9ecd2; --terracotta: #a94a28; --terracotta-soft: #f5e0d5;
    --jade: #2c6e52; --jade-soft: #e2eee6;
    --display: "Bodoni MT", "Sitka Banner", Didot, "Bodoni 72", "Book Antiqua", Georgia, serif;
    --text: "Sitka Text", Constantia, Georgia, "Times New Roman", serif;
    --label: Candara, Corbel, "Gill Sans", "Segoe UI", sans-serif;
    --accent: #0e5e63; --accent-deep: #0a4447; --accent-soft: #e2eeec;
  }
  body.t-extractor { --accent: #0e5e63; --accent-deep: #0a4447; --accent-soft: #e2eeec; }
  body.t-rates { --accent: #2f3d8f; --accent-deep: #222c6b; --accent-soft: #e8e9f4; }
  body.t-planner { --accent: #8f3445; --accent-deep: #6a2433; --accent-soft: #f4e4e7; }
  body.t-home { --accent: #0e5e63; --accent-deep: #0a4447; --accent-soft: #e2eeec; }

  html { background: var(--paper); }
  body { margin: 0; background: var(--paper); color: var(--ink); font-family: var(--text); font-size: 18px;
         line-height: 1.6; font-variant-numeric: lining-nums; }
  input, select, textarea, button, svg text { font-variant-numeric: lining-nums; }
  ::selection { background: var(--marigold-soft); color: var(--ink); }

  /* ---- header: garland, lattice, title ---- */
  .toran { height: 24px; position: relative;
           background: radial-gradient(circle at 10px 7px, #f3cd73 0 2px, transparent 2.6px) 0 0 / 20px 15px repeat-x,
                       radial-gradient(circle at 10px 7px, var(--marigold) 0 6px, transparent 6.6px) 0 0 / 20px 15px repeat-x,
                       linear-gradient(rgba(0,0,0,0.28), rgba(0,0,0,0.28)) 0 0 / 100% 15px no-repeat,
                       var(--accent-deep); }
  .toran::after { content: ""; position: absolute; left: 0; right: 0; top: 14px; height: 10px;
                  background: conic-gradient(from -40deg at 50% 100%, #5a9a5f 80deg, transparent 0) 0 0 / 20px 10px repeat-x; }
  .masthead { position: relative; color: #fbf5ea; padding: 26px 24px 90px; background-color: var(--accent-deep);
              background-image: url("data:image/svg+xml,__JAALI__"); }
  .mast-inner { max-width: 1160px; margin: 0 auto; }
  .masthead nav.topnav { font-family: var(--label); font-size: 15px; letter-spacing: 0.04em;
                         color: rgba(251,245,234,0.7); margin: 0 0 30px; }
  .masthead nav.topnav a { color: #fbf5ea; text-decoration: none; border-bottom: 1px solid var(--marigold); }
  .masthead nav.topnav a:hover, .masthead nav.topnav a:focus { color: #f3cd73; }
  .kicker { margin: 0 0 6px; font-family: var(--display); font-style: italic; font-size: 22px; color: #f0c467; }
  .masthead h1 { font-family: var(--display); font-weight: 400; font-size: clamp(38px, 5vw, 62px); line-height: 1.05;
                 margin: 0 0 16px; color: #fffaf0; }
  .lede { max-width: 740px; margin: 0; font-size: 18px; color: rgba(251,245,234,0.86); }

  /* ---- the sheet that holds each tool ---- */
  main { position: relative; max-width: 1160px; margin: -56px auto 44px; box-sizing: border-box;
         background: var(--sheet); border: 1px solid var(--line); border-radius: 3px; padding: 36px 48px 44px;
         box-shadow: 0 2px 0 var(--line); }
  @media (max-width: 760px) { main { margin: -56px 8px 24px; padding: 22px 18px 28px; } .masthead { padding: 20px 16px 80px; } }

  h2 { font-family: var(--display); font-weight: 400; font-size: 32px; line-height: 1.15; color: var(--ink);
       margin: 42px 0 12px; border: none; padding: 0; }
  h2::before { content: ""; display: block; width: 44px; height: 2px; background: var(--marigold); margin: 0 0 12px; }
  h3 { font-family: var(--display); font-weight: 400; }
  a { color: var(--accent); text-decoration-color: var(--marigold); text-underline-offset: 3px; }
  .small { font-size: 16px; color: var(--muted); }
  .error { color: var(--terracotta); font-weight: 600; }

  /* ---- controls ---- */
  button { font-family: var(--label); font-size: 16px; letter-spacing: 0.02em; padding: 8px 16px; border-radius: 2px;
           cursor: pointer; border: 1px solid var(--line-strong); background: var(--sheet); color: var(--ink);
           transition: background 0.15s, border-color 0.15s, color 0.15s; }
  button:hover { border-color: var(--accent); color: var(--accent); }
  button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, a:focus-visible {
           outline: 2px solid var(--marigold); outline-offset: 2px; }
  button:disabled { opacity: 0.45; cursor: not-allowed; }
  button.primary { background: var(--accent); border-color: var(--accent); color: #fffaf0; font-size: 17px;
                   letter-spacing: 0.06em; padding: 11px 28px; box-shadow: none; }
  button.primary:hover { background: var(--accent-deep); border-color: var(--accent-deep); color: #fffaf0; }
  textarea, input[type=text], input[type=number], input[type=date], select {
           font-family: var(--text); font-size: 17px; color: var(--ink); background: #fffdf9;
           border: 1px solid var(--line-strong); border-radius: 2px; padding: 9px 12px; box-sizing: border-box; }
  textarea { width: 100%; line-height: 1.6; }
  textarea:focus, input:focus, select:focus { border-color: var(--accent); }
  ::placeholder { color: #a99f90; font-style: italic; }
  input[type=radio], input[type=checkbox] { accent-color: var(--accent); }

  /* ---- tables ---- */
  table { width: 100%; border-collapse: collapse; margin-top: 10px; font-variant-numeric: lining-nums tabular-nums; }
  th { background: transparent; color: var(--muted); font-family: var(--label); font-size: 15px; font-weight: 400;
       text-align: left; padding: 10px 12px; border-bottom: 1px solid var(--ink); }
  td { padding: 12px; border-bottom: 1px solid var(--line); vertical-align: top; }

  /* ---- info icons ---- */
  button.info { width: 20px; height: 20px; border: 1px solid var(--muted); color: var(--muted); background: transparent;
                font: italic 13px/1 Georgia, serif; padding: 0; margin: 0 2px 0 8px; border-radius: 50%; letter-spacing: 0; }
  button.info:hover, button.info:focus { border-color: var(--accent); background: var(--accent); color: #fffaf0; outline: none; }
  #info-pop { background: var(--sheet); color: var(--ink); font: 16px/1.55 var(--text); border-radius: 2px;
              border: 1px solid var(--line-strong); border-top: 3px solid var(--marigold);
              box-shadow: 0 10px 24px -14px rgba(31,36,48,0.45); }

  /* ---- footer ---- */
  footer { margin-top: 36px; padding-top: 16px; border-top: 1px solid var(--line); color: var(--muted);
           font-size: 15px; font-style: italic; }
""".replace("__JAALI__", JAALI)


def masthead(page_name: str, kicker: str, title_html: str, lede: str) -> str:
    """The header of a tool page: garland, lattice band, a link back home, the title and one short line."""
    return (
        '<div class="toran" aria-hidden="true"></div>\n'
        '<header class="masthead"><div class="mast-inner">\n'
        f'  <nav class="topnav"><a id="home-link" href="http://127.0.0.1:{HOME_PORT}/">Kenexoft AI/ML</a>'
        f' &nbsp;/&nbsp; {page_name}</nav>\n'
        '  <script>(function () { const a = document.getElementById("home-link");'
        f' a.href = location.protocol + "//" + location.hostname + ":{HOME_PORT}/"; }})();</script>\n'
        f'  <p class="kicker">{kicker}</p>\n'
        f'  <h1>{title_html}</h1>\n'
        f'  <p class="lede">{lede}</p>\n'
        '</div></header>\n')
