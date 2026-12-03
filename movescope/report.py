"""Report rendering: the JSON report is the canonical output; the
HTML page is a static, self-contained render of the same dict (no
JavaScript, no external assets) so it can be opened from disk, served
by any static host, or screenshotted for the demo.

Design: a dark attribution desk. One hero panel carries the move
itself (giant signed figure, the prose headline, and the beta /
residual decomposition as a labelled bar); the supporting stats sit
in a single hairline-divided band; findings read as a ledger of
evidence panels. Grotesque system type, tabular numerals, hairline
rules, one violet accent used sparingly.
"""

import html
import json


def to_json(report):
    return json.dumps(report, indent=2, ensure_ascii=False)


def _e(v):
    return html.escape(str(v))


def _evidence_table(evidence):
    if not evidence:
        return ""
    rows = "".join(
        f"<tr><td>{_e(k)}</td><td>{_e(v)}</td></tr>" for k, v in evidence)
    return f"<table class='ev'>{rows}</table>"


def _pct(x):
    return "n/a" if x is None else f"{x:+.2f}%"


def _decomp_bar(d):
    """Horizontal decomposition bar: token change = SOL (beta) +
    residual, drawn only from the decomposition values already in
    the report. Segment widths are proportional to each component's
    absolute contribution; negative components are hatched and keep
    their signed label. Omitted when any value is missing or both
    components are zero."""
    tok = d.get("token_change_pct")
    sol = d.get("sol_change_pct")
    res = d.get("residual_pp")
    if tok is None or sol is None or res is None:
        return ""
    total = abs(sol) + abs(res)
    if total == 0:
        return ""

    def seg(cls, val):
        w = abs(val) / total * 100
        if w == 0:
            return ""
        neg = " neg" if val < 0 else ""
        inner = f"<span>{_pct(val)}</span>" if w >= 16 else ""
        return (f"<div class='seg {cls}{neg}' "
                f"style='width:{w:.2f}%'>{inner}</div>")

    return f"""
  <div class="decomp">
    <div class="decomp-cap">Decomposition of the move</div>
    <div class="bar">{seg('seg-sol', sol)}{seg('seg-res', res)}</div>
    <div class="legend">
      <span class="li"><i class="sw sw-sol"></i>SOL (beta)
        <b>{_pct(sol)}</b></span>
      <span class="li"><i class="sw sw-res"></i>Residual
        <b>{_pct(res)}</b></span>
      <span class="li total">Token change <b>{_pct(tok)}</b></span>
    </div>
  </div>"""


def _hero_num(d):
    """The token change as the hero figure of the top panel: the
    same _pct() formatting as the Token change stat below, coloured
    by sign (green up / red down). Renders nothing when the change
    is unknown."""
    tok = d.get("token_change_pct")
    if tok is None:
        return ""
    cls = "pos" if tok > 0 else "neg" if tok < 0 else "flat"
    return f"<div class='hero-num {cls}'>{_pct(tok)}</div>"


def render_html(report):
    t = report["token"]
    d = report["decomposition"]
    findings = "".join(f"""
      <section class="card kind-{_e(f['kind'])}">
        <div class="card-head">
          <span class="tag">{_e(f['kind'])}</span>
          <h3>{_e(f['title'])}</h3>
        </div>
        <p>{_e(f['detail'])}</p>
        {_evidence_table(f['evidence'])}
      </section>""" for f in report["findings"])
    method = "".join(
        f"<li><span class='step-no'>{i:02d}</span>"
        f"<span class='step-tx'>{_e(m)}</span></li>"
        for i, m in enumerate(report["method"], 1))
    sources = "".join(
        f"<tr><td>{_e(s.get('kind', ''))}</td>"
        f"<td class='url'>{_e(s.get('url', ''))}"
        f"{(' :: ' + _e(s['method'])) if s.get('method') else ''}</td>"
        f"<td class='ts'>{_e(s.get('fetched_at_utc', ''))}"
        f"{' (cache)' if s.get('from_cache') else ''}</td></tr>"
        for s in report["sources"])

    def pct(x):
        return _pct(x)

    def usd(x):
        return "n/a" if x is None else f"${x:,.0f}"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>MoveScope — why did {_e(t['symbol'])} move?</title>
<style>
  :root {{
    --ink: #0a0c11;
    --surface: #10131c;
    --surface2: #141927;
    --line: #232a3d;
    --line-soft: #1a2030;
    --text: #eceef4;
    --body: #b7becd;
    --muted: #7d8698;
    --accent: #8b7cf6;
    --accent-ink: #c9c2fb;
    --pos: #43bd7f;
    --neg: #e26055;
  }}
  * {{ box-sizing: border-box; }}
  body {{ background: var(--ink); color: var(--text);
    font-family: "Inter", "SF Pro Text", -apple-system,
    "Segoe UI", Roboto, "Noto Sans", "Helvetica Neue", Arial,
    sans-serif; margin: 0; padding: 40px 24px 64px;
    font-variant-numeric: tabular-nums;
    -webkit-font-smoothing: antialiased; }}
  main {{ max-width: 920px; margin: 0 auto; }}
  .brandbar {{ display: flex; justify-content: space-between;
    align-items: baseline; gap: 16px; padding-bottom: 14px;
    border-bottom: 1px solid var(--line); }}
  .brand {{ font-size: .78rem; font-weight: 800;
    letter-spacing: .22em; text-transform: uppercase; }}
  .brand i {{ color: var(--accent); font-style: normal; }}
  .brand-meta {{ color: var(--muted); font-size: .78rem;
    letter-spacing: .04em; white-space: nowrap; }}
  h1 {{ font-size: 2.1rem; font-weight: 750; letter-spacing: -.022em;
    line-height: 1.12; margin: 26px 0 8px; }}
  h2 {{ font-size: .8rem; font-weight: 700; letter-spacing: .16em;
    text-transform: uppercase; color: var(--muted);
    margin: 44px 0 14px; }}
  .sub {{ color: var(--muted); font-size: .88rem; line-height: 1.6; }}
  .sub code {{ color: var(--body); font-size: .8rem;
    font-family: ui-monospace, "SF Mono", Menlo, Consolas, monospace;
    word-break: break-all; }}
  .hero {{ background: linear-gradient(180deg, var(--surface2),
    var(--surface)); border: 1px solid var(--line);
    border-radius: 18px; padding: 30px 32px 26px; margin: 24px 0 0; }}
  .hero-row {{ display: flex; align-items: flex-start;
    gap: 12px 34px; flex-wrap: wrap; }}
  .hero-num {{ font-size: clamp(3.2rem, 8vw, 4.6rem);
    font-weight: 800; letter-spacing: -.03em; line-height: .98;
    flex: none; font-variant-numeric: tabular-nums; }}
  .hero-num.pos {{ color: var(--pos); }}
  .hero-num.neg {{ color: var(--neg); }}
  .hero-side {{ flex: 1 1 320px; min-width: 260px; padding-top: 6px; }}
  .headline {{ font-size: 1.24rem; line-height: 1.45; margin: 0;
    font-weight: 550; letter-spacing: -.008em; }}
  .hero-chip {{ margin-top: 16px; }}
  .chip {{ display: inline-flex; align-items: center; gap: 7px;
    padding: 5px 12px 5px 10px; border-radius: 999px;
    border: 1px solid rgba(139,124,246,.5);
    background: rgba(139,124,246,.12); color: var(--accent-ink);
    font-size: .82rem; font-weight: 650; line-height: 1.3; }}
  .chip::before {{ content: ""; width: 6px; height: 6px;
    border-radius: 50%; background: var(--accent); flex: none; }}
  .decomp {{ margin: 26px 0 2px; padding-top: 20px;
    border-top: 1px solid var(--line-soft); }}
  .decomp-cap {{ font-size: .72rem; font-weight: 700;
    letter-spacing: .14em; text-transform: uppercase;
    color: var(--muted); margin-bottom: 10px; }}
  .decomp .bar {{ display: flex; height: 26px; border-radius: 7px;
    overflow: hidden; background: #0c0f18;
    border: 1px solid var(--line-soft); }}
  .seg {{ display: flex; align-items: center; justify-content: center;
    min-width: 0; }}
  .seg span {{ font-size: .76rem; font-weight: 700; color: #0b0f1c;
    white-space: nowrap; padding: 0 8px; }}
  .seg-sol {{ background: #5d5680; }}
  .seg-sol span {{ color: #e9e5fb; }}
  .seg-res {{ background: var(--accent); }}
  .seg.neg {{ background-image: repeating-linear-gradient(45deg,
    rgba(9,11,17,.42) 0 6px, transparent 6px 12px); }}
  .legend {{ display: flex; flex-wrap: wrap; gap: 6px 24px;
    margin-top: 10px; font-size: .84rem; color: var(--muted); }}
  .legend .li {{ display: inline-flex; align-items: center; gap: 7px; }}
  .legend b {{ color: var(--text); font-weight: 650; }}
  .legend .total {{ margin-left: auto; }}
  .sw {{ width: 9px; height: 9px; border-radius: 3px; flex: none; }}
  .sw-sol {{ background: #5d5680; }}
  .sw-res {{ background: var(--accent); }}
  .band {{ display: grid; grid-template-columns: 1fr 1fr 1fr 1fr 1.3fr;
    margin-top: 22px; border-top: 1px solid var(--line);
    border-bottom: 1px solid var(--line); }}
  .band .stat {{ padding: 16px 18px 15px; }}
  .band .stat + .stat {{ border-left: 1px solid var(--line-soft); }}
  .band b {{ display: block; font-size: 1.32rem; font-weight: 700;
    margin-top: 6px; letter-spacing: -.01em;
    font-variant-numeric: tabular-nums; }}
  .band .lab {{ color: var(--muted); font-size: .7rem; font-weight: 650;
    text-transform: uppercase; letter-spacing: .11em; }}
  .band .stat .chip {{ margin-top: 8px; }}
  .card {{ background: var(--surface); border: 1px solid var(--line);
    border-radius: 14px; padding: 20px 24px 16px; margin: 12px 0; }}
  .card-head {{ display: flex; align-items: center; gap: 12px;
    margin-bottom: 9px; }}
  .card h3 {{ margin: 0; font-size: 1.02rem; font-weight: 650;
    letter-spacing: -.005em; }}
  .tag {{ flex: none; font-size: .66rem; font-weight: 750;
    letter-spacing: .13em; text-transform: uppercase;
    padding: 3px 8px; border-radius: 5px; color: var(--muted);
    border: 1px solid var(--line); background: var(--surface2); }}
  .kind-flag .tag {{ color: #e7b958; border-color: rgba(231,185,88,.4); }}
  .kind-gap .tag {{ color: #ef8d84; border-color: rgba(239,141,132,.4); }}
  .kind-volume .tag, .kind-flow .tag {{ color: #6fd598;
    border-color: rgba(111,213,152,.35); }}
  .kind-onchain .tag {{ color: var(--accent-ink);
    border-color: rgba(139,124,246,.45); }}
  .card p {{ margin: 0 0 12px; line-height: 1.62; color: var(--body);
    font-size: .96rem; }}
  table.ev, table.src {{ border-collapse: collapse; width: 100%;
    font-size: .88rem; font-variant-numeric: tabular-nums; }}
  table.ev td, table.src td {{ border-top: 1px solid var(--line-soft);
    padding: 7px 8px; vertical-align: top; line-height: 1.5; }}
  table.ev td:first-child {{ color: var(--muted); width: 42%;
    padding-left: 0; }}
  table.ev td:last-child, table.src td:last-child {{
    padding-right: 0; }}
  table.src td:first-child {{ color: var(--muted); padding-left: 0;
    white-space: nowrap; }}
  td.url {{ word-break: break-all; color: var(--accent-ink);
    font-size: .8rem; }}
  td.ts {{ color: var(--muted); white-space: nowrap; }}
  ul.method {{ margin: 0; padding: 0; list-style: none; }}
  ul.method li {{ display: flex; gap: 18px; align-items: baseline;
    padding: 13px 0; border-top: 1px solid var(--line-soft); }}
  ul.method li:first-child {{ border-top: 0; padding-top: 2px; }}
  .step-no {{ flex: none; width: 2.2em; font-size: 1.3rem;
    font-weight: 800; letter-spacing: -.01em; color: var(--accent);
    font-variant-numeric: tabular-nums; line-height: 1; }}
  .step-tx {{ line-height: 1.6; color: var(--body);
    font-size: .94rem; }}
  footer {{ margin-top: 44px; color: var(--muted); font-size: .85rem;
    border-top: 1px solid var(--line); padding-top: 16px;
    line-height: 1.65; }}
  a {{ color: var(--accent-ink); }}
  @media (max-width: 720px) {{
    body {{ padding: 26px 14px 44px; }}
    h1 {{ font-size: 1.62rem; }}
    .hero {{ padding: 22px 20px 20px; border-radius: 14px; }}
    .headline {{ font-size: 1.1rem; }}
    .band {{ grid-template-columns: repeat(2, 1fr); }}
    .band .stat {{ border-top: 1px solid var(--line-soft); }}
    .band .stat:nth-child(-n+2) {{ border-top: 0; }}
    .band .stat:nth-child(odd) {{ border-left: 0; }}
    .card {{ padding: 16px 17px 12px; }}
    .legend .total {{ margin-left: 0; }}
    td.ts {{ white-space: normal; }}
    .brand-meta {{ display: none; }}
  }}
</style>
</head>
<body>
<main>
  <div class="brandbar">
    <div class="brand">Move<i>Scope</i></div>
    <div class="brand-meta">Token move attribution · Solana</div>
  </div>
  <h1>Why did {_e(t['symbol'])} move?</h1>
  <div class="sub">{_e(t['name'])} · mint <code>{_e(t['address'])}</code>
    · window {_e(report['window'])} · generated
    {_e(report['generated_at_utc'])} UTC</div>

  <section class="hero">
    <div class="hero-row">
      {_hero_num(d)}
      <div class="hero-side">
        <p class="headline">{_e(report['headline'])}</p>
        <div class="hero-chip"><span class="chip">{_e(report['classification'])}</span></div>
      </div>
    </div>
{_decomp_bar(d)}
  </section>
  <div class="band">
    <div class="stat"><span class="lab">Token change</span>
      <b>{pct(d['token_change_pct'])}</b></div>
    <div class="stat"><span class="lab">SOL (beta)</span>
      <b>{pct(d['sol_change_pct'])}</b></div>
    <div class="stat"><span class="lab">Residual</span>
      <b>{pct(d['residual_pp'])}</b></div>
    <div class="stat"><span class="lab">Volume ({_e(report['window'])})</span>
      <b>{usd(d['volume_window_usd_all_pools'])}</b></div>
    <div class="stat"><span class="lab">Classification</span><br>
      <span class="chip">{_e(report['classification'])}</span></div>
  </div>

  <h2>Findings</h2>
  {findings}

  <h2>Method</h2>
  <ul class="method">{method}</ul>

  <h2>Sources &amp; provenance</h2>
  <p class="sub">Every figure above comes from one of these fetches.
  Nothing else was used.</p>
  <table class="src">{sources}</table>

  <footer>
    Data from CoinGecko API. Onchain facts read from a public Solana
    RPC. MoveScope attributes moves only from fetched market and
    onchain data; it does not use news or social sources and reports
    a move as unidentified when the data shows no driver.<br>
    Built for the Long Tail hackathon (CoinGecko API × Superteam
    Earn), AI Agents track.
  </footer>
</main>
</body>
</html>
"""
