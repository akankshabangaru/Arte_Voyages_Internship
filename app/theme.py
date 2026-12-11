"""Shared look for every page: colours, type, the page header and common parts.

The look borrows from South Asian craft rather than from software dashboards: warm ivory paper,
deep peacock, indigo and pomegranate inks, a marigold garland (toran) across the top and a carved
lattice (jaali) pattern in the header. Each tool has its own ink colour, set by a class on <body>:
t-home, t-extractor, t-rates or t-planner.

Only fonts that come with Windows and macOS are used, so nothing is downloaded and the pages work
without internet. The CSS goes after each page's own rules, so it decides the final look.
"""

from __future__ import annotations

from urllib.parse import quote

HOME_PORT = 8004

# carved lattice tile: an eight-point star with rings, drawn as thin white lines
JAALI = quote(
    "<svg xmlns='http://www.w3.org/2000/svg' width='64' height='64' viewBox='0 0 64 64'>"
    "<g fill='none' stroke='#ffffff' stroke-opacity='0.11' stroke-width='1.3'>"
    "<rect x='18' y='18' width='28' height='28'/>"
    "<rect x='18' y='18' width='28' height='28' transform='rotate(45 32 32)'/>"
    "<circle cx='32' cy='32' r='6'/>"
    "<circle cx='0' cy='0' r='10'/><circle cx='64' cy='0' r='10'/>"
    "<circle cx='0' cy='64' r='10'/><circle cx='64' cy='64' r='10'/>"
    "</g></svg>", safe="")

THEME_CSS = """
  :root {
    --paper: #f6efe3; --sheet: #fffcf6; --ink: #1d2433; --muted: #6a6257; --line: #e7dccb; --line-strong: #cdbfa8;
    --marigold: #e9a23b; --marigold-soft: #fcefd6; --terracotta: #b8532d; --terracotta-soft: #f8e3d9;
    --jade: #2f7a59; --jade-soft: #e1f0e8; --leaf: #3f8a4e;
    --serif: "Palatino Linotype", "Book Antiqua", Palatino, "Iowan Old Style", Georgia, serif;
    --sans: "Segoe UI", "Helvetica Neue", Helvetica, Arial, sans-serif;
    --accent: #0e5e63; --accent-deep: #08393c; --accent-soft: #e2efed;
  }
  body.t-extractor { --accent: #0e5e63; --accent-deep: #08393c; --accent-soft: #e2efed; }
  body.t-rates { --accent: #2f3d8f; --accent-deep: #1a2259; --accent-soft: #e7e9f5; }
  body.t-planner { --accent: #9b3a4c; --accent-deep: #5e1f2c; --accent-soft: #f6e5e8; }
  body.t-home { --accent: #0e5e63; --accent-deep: #08393c; --accent-soft: #e2efed; }

  html { background: var(--paper); }
  body { margin: 0; background: var(--paper); color: var(--ink); font-family: var(--sans); font-size: 19px;
         line-height: 1.55; -webkit-font-smoothing: antialiased; }
  ::selection { background: var(--marigold); color: var(--ink); }

  /* ---- header: garland, lattice, title ---- */
  .toran { height: 24px; position: relative;
           background: radial-gradient(circle at 10px 7px, #f6cf6b 0 2px, transparent 2.6px) 0 0 / 20px 15px repeat-x,
                       radial-gradient(circle at 10px 7px, var(--marigold) 0 6px, transparent 6.6px) 0 0 / 20px 15px repeat-x,
                       linear-gradient(rgba(0,0,0,0.3), rgba(0,0,0,0.3)) 0 0 / 100% 15px no-repeat,
                       var(--accent-deep); }
  .toran::after { content: ""; position: absolute; left: 0; right: 0; top: 14px; height: 10px;
                  background: conic-gradient(from -40deg at 50% 100%, #5aa867 80deg, transparent 0) 0 0 / 20px 10px repeat-x; }
  .masthead { position: relative; color: #fdf8ee; padding: 26px 24px 92px;
              background-color: var(--accent-deep);
              background-image: url("data:image/svg+xml,__JAALI__"),
                                linear-gradient(160deg, var(--accent-deep) 10%, var(--accent) 100%); }
  .mast-inner { max-width: 1180px; margin: 0 auto; }
  .masthead nav.topnav { font-size: 14px; letter-spacing: 0.06em; text-transform: uppercase; color: rgba(253,248,238,0.7);
                         margin: 0 0 26px; }
  .masthead nav.topnav a { color: #fdf8ee; text-decoration: none; border-bottom: 1px solid rgba(233,162,59,0.8);
                           padding-bottom: 1px; }
  .masthead nav.topnav a:hover, .masthead nav.topnav a:focus { color: var(--marigold); }
  .kicker { margin: 0 0 10px; font-size: 14px; letter-spacing: 0.22em; text-transform: uppercase;
            color: var(--marigold); font-weight: 600; }
  .masthead h1 { font-family: var(--serif); font-weight: 400; font-size: clamp(34px, 4.6vw, 54px); line-height: 1.08;
                 margin: 0 0 14px; letter-spacing: 0.005em; color: #fffaf0; }
  .masthead h1 .h1-note { display: block; font-size: 0.42em; letter-spacing: 0.18em; text-transform: uppercase;
                          font-family: var(--sans); color: rgba(253,248,238,0.75); margin-top: 10px; }
  .lede { max-width: 760px; margin: 0; font-size: 19px; color: rgba(253,248,238,0.86); }

  /* ---- the sheet that holds each tool ---- */
  main { position: relative; max-width: 1180px; margin: -60px auto 40px; box-sizing: border-box;
         background: var(--sheet); border-radius: 20px; padding: 34px 44px 40px;
         box-shadow: 0 1px 0 var(--line), 0 30px 60px -36px rgba(29,36,51,0.45); }
  @media (max-width: 760px) { main { margin: -60px 10px 24px; padding: 22px 18px 28px; } .masthead { padding: 20px 16px 84px; } }

  h2 { font-family: var(--serif); font-weight: 400; font-size: 29px; color: var(--ink); margin: 38px 0 12px;
       border: none; padding: 0; display: flex; align-items: center; gap: 12px; }
  h2::before { content: ""; width: 11px; height: 11px; flex: none; transform: rotate(45deg); border-radius: 2px;
               background: var(--marigold); box-shadow: 0 0 0 4px var(--marigold-soft); }
  main > h2:first-child, main > *:first-child h2:first-child { margin-top: 4px; }
  h3 { font-family: var(--serif); font-weight: 400; }
  a { color: var(--accent); }
  .small { font-size: 16px; color: var(--muted); }
  .error { color: var(--terracotta); font-weight: 600; }

  /* ---- controls ---- */
  button { font-family: var(--sans); font-size: 16px; padding: 9px 16px; border-radius: 999px; cursor: pointer;
           border: 1px solid var(--line-strong); background: var(--sheet); color: var(--ink);
           transition: background 0.15s, border-color 0.15s, color 0.15s, transform 0.15s, box-shadow 0.15s; }
  button:hover { border-color: var(--accent); color: var(--accent); background: var(--accent-soft); }
  button:focus-visible, input:focus-visible, select:focus-visible, textarea:focus-visible, a:focus-visible {
           outline: 3px solid var(--marigold); outline-offset: 2px; }
  button:disabled { opacity: 0.45; cursor: not-allowed; }
  button.primary { background: var(--accent); border-color: var(--accent); color: #fffaf0; font-weight: 600;
                   font-size: 17px; padding: 11px 26px; letter-spacing: 0.02em;
                   box-shadow: 0 10px 22px -12px var(--accent); }
  button.primary:hover { background: var(--accent-deep); border-color: var(--accent-deep); color: #fffaf0;
                         transform: translateY(-1px); }
  textarea, input[type=text], input[type=number], input[type=date], select {
           font-family: var(--sans); font-size: 18px; color: var(--ink); background: #fffefb;
           border: 1px solid var(--line-strong); border-radius: 12px; padding: 10px 13px; box-sizing: border-box; }
  textarea { width: 100%; line-height: 1.55; box-shadow: inset 0 2px 6px rgba(29,36,51,0.05); }
  textarea:focus, input:focus, select:focus { border-color: var(--accent); }
  ::placeholder { color: #a89f92; }
  input[type=radio], input[type=checkbox] { accent-color: var(--accent); }

  /* ---- tables ---- */
  table { width: 100%; border-collapse: collapse; margin-top: 10px; font-variant-numeric: tabular-nums; }
  th { background: transparent; color: var(--muted); font-size: 13px; font-weight: 600; letter-spacing: 0.12em;
       text-transform: uppercase; text-align: left; padding: 10px 12px; border-bottom: 2px solid var(--ink); }
  td { padding: 12px; border-bottom: 1px solid var(--line); vertical-align: top; }
  tbody tr:hover td { background: #fbf5ea; }

  /* ---- info icons ---- */
  button.info { width: 22px; height: 22px; border: 1.5px solid var(--accent); color: var(--accent); background: transparent;
                font: italic 700 14px Georgia, serif; padding: 0; margin: 0 2px 0 8px; border-radius: 50%; transform: none; }
  button.info:hover, button.info:focus { background: var(--accent); color: #fffaf0; outline: none; }
  #info-pop { background: var(--ink); color: #fdf8ee; font: 16px/1.5 var(--sans); border-radius: 12px;
              border-top: 3px solid var(--marigold); box-shadow: 0 18px 40px -16px rgba(0,0,0,0.5); }

  /* ---- footer ---- */
  footer { margin-top: 34px; padding-top: 16px; border-top: 1px solid var(--line); color: var(--muted); font-size: 15px; }
  .page-foot { max-width: 1180px; margin: 0 auto 36px; padding: 0 24px; color: var(--muted); font-size: 14px;
               letter-spacing: 0.04em; text-align: center; }
  .page-foot span { color: var(--marigold); padding: 0 8px; }
""".replace("__JAALI__", JAALI)


def masthead(page_name: str, kicker: str, title_html: str, lede: str) -> str:
    """The header of a tool page: garland, lattice band, a link back home, the title and one short line."""
    return (
        '<div class="toran" aria-hidden="true"></div>\n'
        '<header class="masthead"><div class="mast-inner">\n'
        f'  <nav class="topnav"><a id="home-link" href="http://127.0.0.1:{HOME_PORT}/">Kenexoft AI/ML</a>'
        f' &nbsp;&rsaquo;&nbsp; {page_name}</nav>\n'
        '  <script>(function () { const a = document.getElementById("home-link");'
        f' a.href = location.protocol + "//" + location.hostname + ":{HOME_PORT}/"; }})();</script>\n'
        f'  <p class="kicker">{kicker}</p>\n'
        f'  <h1>{title_html}</h1>\n'
        f'  <p class="lede">{lede}</p>\n'
        '</div></header>\n')


PAGE_FOOT = ('<p class="page-foot">Kenexoft AI/ML<span>&#10022;</span>runs on this computer'
             '<span>&#10022;</span>public and synthetic data only</p>')
