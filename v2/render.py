"""Render the weekly report (NL + EN) to HTML and PDF with WeasyPrint.

Layout: 1 summary & decisions · 2 performance & positions · 3 scan & markets ·
4 method & disclaimer. Every number comes from facts; every sentence of
commentary comes from narrate (AI or fallback).
"""
from __future__ import annotations

import html
import re
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FONTS = ROOT / "assets" / "fonts"
BLUE, ORANGE = "#2a78d6", "#eb6834"  # validated categorical slots 1–2 (dataviz validator, light)

MONTHS = {
    "en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
    "nl": ["januari", "februari", "maart", "april", "mei", "juni", "juli", "augustus", "september", "oktober", "november", "december"],
}
T = {
    "title": {"en": "Weekly ETF Review", "nl": "Wekelijkse ETF Review"},
    "subtitle": {"en": "European UCITS model portfolio", "nl": "Europese UCITS-modelportefeuille"},
    "footer": {"en": "Model portfolio · rules-based · not personal advice", "nl": "Modelportefeuille · regelgebaseerd · geen persoonlijk advies"},
    "value": {"en": "Portfolio value", "nl": "Waarde portefeuille"},
    "week": {"en": "This week", "nl": "Deze week"},
    "since": {"en": "Since", "nl": "Sinds"},
    "cash": {"en": "Cash", "nl": "Kas"},
    "vs": {"en": "benchmark", "nl": "benchmark"},
    "decisions": {"en": "This week's decisions", "nl": "Besluiten deze week"},
    "h_happened": {"en": "What happened", "nl": "Wat er gebeurde"},
    "h_why": {"en": "Why", "nl": "Waarom"},
    "h_do": {"en": "What we are doing", "nl": "Wat we doen"},
    "att_title": {"en": "What explains the gap with the benchmark", "nl": "Wat verklaart het verschil met de benchmark"},
    "bench_label": {"en": "Benchmark (70% VWCE / 30% EUNA)", "nl": "Benchmark (70% VWCE / 30% EUNA)"},
    "att_sub": {"en": "Contribution since {d}, percentage points", "nl": "Bijdrage sinds {d}, procentpunt"},
    "att_total": {"en": "Total gap", "nl": "Totaal verschil"},
    "cash_item": {"en": "Cash", "nl": "Kas"},
    "action": {"en": "Action", "nl": "Actie"}, "fund": {"en": "Fund", "nl": "Fonds"},
    "amount": {"en": "Amount", "nl": "Bedrag"}, "why": {"en": "Why", "nl": "Waarom"},
    "buy": {"en": "Buy", "nl": "Koop"}, "sell": {"en": "Sell", "nl": "Verkoop"}, "planned": {"en": "Planned", "nl": "Gepland"},
    "no_trades": {"en": "No trades this week: every holding is within its rules.", "nl": "Geen transacties deze week: alle posities vallen binnen de regels."},
    "performance": {"en": "Performance", "nl": "Rendement"},
    "chart_title": {"en": "Value of €100 invested on", "nl": "Waarde van €100 belegd op"},
    "portfolio": {"en": "Portfolio", "nl": "Portefeuille"},
    "positions": {"en": "Positions after this week's trades", "nl": "Posities na de transacties van deze week"},
    "role": {"en": "Role", "nl": "Rol"}, "weight": {"en": "Weight", "nl": "Gewicht"},
    "w1": {"en": "1 wk", "nl": "1 wk"}, "m3": {"en": "3 mo", "nl": "3 mnd"}, "m6": {"en": "6 mo", "nl": "6 mnd"}, "m12": {"en": "12 mo", "nl": "12 mnd"},
    "trend": {"en": "Trend", "nl": "Trend"}, "rank": {"en": "Rank", "nl": "Rang"}, "score": {"en": "Score", "nl": "Score"},
    "core": {"en": "Core", "nl": "Kern"}, "reference": {"en": "To sell", "nl": "Te verkopen"}, "satellite": {"en": "Satellite", "nl": "Satelliet"}, "defensive": {"en": "Defensive", "nl": "Defensief"},
    "up": {"en": "Up", "nl": "Op"}, "down": {"en": "Down", "nl": "Neer"},
    "scan": {"en": "The scan: all funds ranked", "nl": "De scan: alle fondsen gerangschikt"},
    "scan_intro": {"en": "{n} funds ranked on 3-, 6- and 12-month returns (score 0–100). Trend is up when the price is above its 200-day average.",
                   "nl": "{n} fondsen gerangschikt op rendement over 3, 6 en 12 maanden (score 0–100). De trend is op wanneer de koers boven het 200-daags gemiddelde staat."},
    "state": {"en": "Market state", "nl": "Markttoestand"},
    "risk_on": {"en": "Risk-on", "nl": "Risicobereid"}, "risk_off": {"en": "Risk-off (defensive)", "nl": "Defensief"},
    "breadth": {"en": "{b}% of ranked funds in an uptrend (defensive below {t}% with world equity in a downtrend)",
                "nl": "{b}% van de gerangschikte fondsen in een opwaartse trend (defensief onder {t}% bij een dalende trend in wereldaandelen)"},
    "top5": {"en": "Top 5", "nl": "Top 5"},
    "held": {"en": "held", "nl": "in bezit"}, "new": {"en": "new", "nl": "nieuw"},
    "markets": {"en": "Markets and macro", "nl": "Markten en macro"},
    "asset": {"en": "Asset class", "nl": "Categorie"},
    "indicator": {"en": "Indicator", "nl": "Indicator"}, "latest": {"en": "Latest", "nl": "Laatste"},
    "m1ago": {"en": "1 mo ago", "nl": "1 mnd geleden"}, "y1ago": {"en": "1 yr ago", "nl": "1 jaar geleden"}, "asof": {"en": "Date", "nl": "Datum"},
    "unavailable": {"en": "unavailable", "nl": "niet beschikbaar"}, "not_current": {"en": "not current", "nl": "niet actueel"},
    "watch": {"en": "What the rules are watching", "nl": "Waar de regels op letten"},
    "method": {"en": "How this portfolio works", "nl": "Zo werkt deze portefeuille"},
    "data": {"en": "Data and method", "nl": "Data en methode"},
    "disclaimer": {"en": "Important information", "nl": "Belangrijke informatie"},
}
WHY_DROP = re.compile(r"[a-z]+_[a-z_]+")  # internal identifiers must never reach the reader


def t(key: str, lang: str, **kw) -> str:
    entry = T.get(key)
    return entry[lang].format(**kw) if entry else str(key).replace("_", " ")


def e(x) -> str:
    return html.escape(str(x))


def num(v, lang: str, nd: int = 2, sign: bool = False) -> str:
    if v is None:
        return "–"
    s = f"{v:+,.{nd}f}" if sign else f"{v:,.{nd}f}"
    if lang == "nl":
        s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return s.replace("-", "−")


def eur(v, lang: str, nd: int = 0) -> str:
    return ("€ " if lang == "nl" else "€") + num(v, lang, nd)


def long_date(d: str, lang: str) -> str:
    x = date.fromisoformat(d)
    return f"{x.day} {MONTHS[lang][x.month - 1]} {x.year}"


def short_name(name: str) -> str:
    n = re.sub(r"\s+UCITS ETF.*$", "", name)
    return n.replace("iShares ", "iShares ").strip()


def tone(v) -> str:
    return "" if v is None else ("pos" if v > 0 else "neg" if v < 0 else "")


# ── Chart ───────────────────────────────────────────────────────────────────
def chart_svg(points: list[dict], lang: str) -> str:
    W, H, L, R, TP, B = 640, 230, 44, 92, 14, 30
    ys = [p["portfolio_index"] for p in points] + [p["benchmark_index"] for p in points]
    lo, hi = min(ys), max(ys)
    pad = max(0.5, (hi - lo) * 0.15)
    lo, hi = lo - pad, hi + pad
    n = len(points)
    X = lambda i: L + (W - L - R) * (i / (n - 1 if n > 1 else 1))
    Y = lambda v: TP + (H - TP - B) * (1 - (v - lo) / (hi - lo))
    step = 1 if hi - lo <= 6 else 2 if hi - lo <= 12 else 5
    grid = []
    g = int(lo // step + 1) * step
    while g < hi:
        grid.append(f'<line x1="{L}" x2="{W - R}" y1="{Y(g):.1f}" y2="{Y(g):.1f}" stroke="{'#b9b6ae' if g == 100 else '#e6e4df'}" stroke-width="1"/>'
                    f'<text x="{L - 6}" y="{Y(g) + 3.5:.1f}" font-family="Inter" font-size="9" fill="#6b6a66" text-anchor="end">{num(g, lang, 0)}</text>')
        g += step
    xl, seen = [], set()
    for i, p in enumerate(points):
        m = p["date"][:7]
        if m not in seen:
            seen.add(m)
            d = date.fromisoformat(p["date"])
            xl.append(f'<text x="{X(i):.1f}" y="{H - 10}" font-family="Inter" font-size="9" fill="#6b6a66" text-anchor="middle">{MONTHS[lang][d.month - 1][:3]}</text>')
    def path(key):
        return "M" + " L".join(f"{X(i):.1f},{Y(p[key]):.1f}" for i, p in enumerate(points))
    lp, lb = points[-1]["portfolio_index"], points[-1]["benchmark_index"]
    yp, yb = Y(lp), Y(lb)
    if abs(yp - yb) < 14:  # keep end labels apart
        mid = (yp + yb) / 2
        yp, yb = (mid - 7, mid + 7) if lp >= lb else (mid + 7, mid - 7)
    return f'''<svg viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg" role="img">
{''.join(grid)}{''.join(xl)}
<path d="{path("benchmark_index")}" fill="none" stroke="{ORANGE}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
<path d="{path("portfolio_index")}" fill="none" stroke="{BLUE}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>
<circle cx="{X(n - 1):.1f}" cy="{Y(lb):.1f}" r="3" fill="{ORANGE}" stroke="#fff" stroke-width="2"/>
<circle cx="{X(n - 1):.1f}" cy="{Y(lp):.1f}" r="3" fill="{BLUE}" stroke="#fff" stroke-width="2"/>
<text x="{X(n - 1) + 8:.1f}" y="{yp + 3:.1f}" font-family="Inter" font-weight="600" font-size="9.5" fill="#1d1d1b">{t("portfolio", lang)} {num(lp, lang)}</text>
<text x="{X(n - 1) + 8:.1f}" y="{yb + 3:.1f}" font-family="Inter" font-weight="600" font-size="9.5" fill="#1d1d1b">Benchmark {num(lb, lang)}</text>
</svg>'''


def attribution_svg(att: dict, lang: str) -> str:
    items = sorted(att["items"], key=lambda x: x["pts"])
    W, row, L, R = 250, 19, 44, 40
    H = row * len(items) + 8
    m = max(0.5, max(abs(x["pts"]) for x in items))
    zero = L + (W - L - R) * 0.5 if any(x["pts"] > 0 for x in items) and any(x["pts"] < 0 for x in items) else (W - R if all(x["pts"] <= 0 for x in items) else L)
    scale = (W - L - R) * (0.5 if zero not in (L, W - R) else 1.0) / m
    out = []
    for k, x in enumerate(items):
        y = 4 + k * row
        w = abs(x["pts"]) * scale
        x0 = zero - w if x["pts"] < 0 else zero
        col = ORANGE if x["pts"] < 0 else BLUE
        label = t("cash_item", lang) if x["id"] == "CASH" else x["id"]
        out.append(f'<text x="{L - 6}" y="{y + 12:.1f}" font-family="Inter" font-weight="600" font-size="9" fill="#1d1d1b" text-anchor="end">{e(label)}</text>')
        if w >= 0.5:
            out.append(f'<rect x="{x0:.1f}" y="{y + 3:.1f}" width="{w:.1f}" height="11" rx="2" fill="{col}"/>')
        vx = (x0 - 4) if x["pts"] < 0 else (zero + w + 4)
        anchor = "end" if x["pts"] < 0 else "start"
        if x["pts"] < 0 and vx < L + 22:  # no room left of the bar: write inside-right of zero
            vx, anchor = zero + 4, "start"
        out.append(f'<text x="{vx:.1f}" y="{y + 12:.1f}" font-family="Inter" font-size="8.5" fill="#3a3936" text-anchor="{anchor}">{num(x["pts"], lang, 2, True)}</text>')
    out.append(f'<line x1="{zero:.1f}" x2="{zero:.1f}" y1="0" y2="{H}" stroke="#8a8882" stroke-width="1"/>')
    return f'<svg viewBox="0 0 {W} {H}" width="100%" xmlns="http://www.w3.org/2000/svg" role="img">{"".join(out)}</svg>'


# ── Page builders ───────────────────────────────────────────────────────────
def kpi(label, main, sub="", cls=""):
    return f'<div class="kpi"><div class="k-label">{label}</div><div class="k-main {cls}">{main}</div><div class="k-sub">{sub}</div></div>'


def decisions_table(f, c, lang):
    texts = {x.get("id"): x.get("text", "") for x in c.get("trades", []) if isinstance(x, dict)}
    rows = []
    for tr in f["trades"]:
        rows.append(f'<tr><td><span class="tag {tr["side"]}">{t(tr["side"], lang)}</span></td><td><b>{e(tr["id"])}</b><div class="sub">{e(short_name(tr["name"]))}</div></td>'
                    f'<td class="num">{eur(tr["amount_eur"], lang)}</td><td>{e(texts.get(tr["id"], ""))}</td></tr>')
    if f["deferred"]:  # one compact row: planned changes follow in later weeks
        ids = ", ".join(f'{x["id"]} ({("koop" if x["kind"] == "entry" else "verkoop") if lang == "nl" else ("buy" if x["kind"] == "entry" else "sell")})' for x in f["deferred"])
        note = (f"Volgen in de komende weken: maximaal {f['rules']['max_changes_per_week']} fondswissels per week." if lang == "nl"
                else f"Follow in the coming weeks: at most {f['rules']['max_changes_per_week']} fund changes per week.")
        rows.append(f'<tr class="muted"><td><span class="tag planned">{t("planned", lang)}</span></td><td colspan="2"><b>{e(ids)}</b></td><td>{e(note)}</td></tr>')
    return (f'<table class="dec"><thead><tr><th>{t("action", lang)}</th><th>{t("fund", lang)}</th><th class="num">{t("amount", lang)}</th><th>{t("why", lang)}</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'
            if rows else f'<p class="note">{t("no_trades", lang)}</p>')


def page_summary(f, c, lang):
    p = f["portfolio"]
    tiles = "".join([
        kpi(t("value", lang), eur(p["value_eur"], lang), f'{p["n_positions"]} ' + ("funds" if lang == "en" else "fondsen")),
        kpi(t("week", lang), num(p["week_return_pct"], lang, sign=True) + "%", f'{t("vs", lang)} {num(p["benchmark_week_return_pct"], lang, sign=True)}%', tone(p["week_return_pct"])),
        kpi(f'{t("since", lang)} {long_date(f["track_record_start"], lang)}', num(p["since_start_return_pct"], lang, sign=True) + "%",
            f'{t("vs", lang)} {num(p["benchmark_since_start_return_pct"], lang, sign=True)}%', tone(p["since_start_return_pct"])),
        kpi(t("cash", lang), num(p["cash_pct"], lang, 1) + "%", eur(p["cash_eur"], lang)),
    ])
    att = (f.get("attribution") or {}).get("since_start")
    side = ""
    if att and att["items"]:
        side = (f'<div class="att"><div class="att-title">{t("att_title", lang)}</div><div class="att-sub">{t("att_sub", lang, d=long_date(att["from"], lang))}</div>'
                f'{attribution_svg(att, lang)}<div class="att-total">{t("att_total", lang)}: <b>{num(att["gap_pts"], lang, 2, True)}</b></div></div>')
    return f'''<section class="page first">
<header class="mast"><div><div class="brand">{t("title", lang)}</div><div class="subbrand">{t("subtitle", lang)}</div></div><div class="date">{long_date(f["report_date"], lang)}</div></header>
<h1>{e(c["headline"])}</h1>
<div class="kpis">{tiles}</div>
<div class="chart-head"><span>{t("chart_title", lang)} {long_date(f["track_record_start"], lang)}</span>
<span class="legend"><i style="background:{BLUE}"></i>{t("portfolio", lang)} <i style="background:{ORANGE}"></i>{t("bench_label", lang)}</span></div>
{chart_svg(f["chart"], lang)}
<div class="story"><div class="narr">
<h3>{t("h_happened", lang)}</h3><p>{e(c["what_happened"])}</p>
<h3>{t("h_why", lang)}</h3><p>{e(c["why"])}</p>
<h3>{t("h_do", lang)}</h3><p>{e(c["what_we_do"])}</p>
</div>{side}</div>
</section>'''


def page_performance(f, c, lang):
    rows = []
    for p in f["positions"]:
        rows.append(f'<tr><td><b>{e(p["id"])}</b><div class="sub">{e(short_name(p["name"]))}</div></td><td>{t(p["role"], lang) if p["role"] else ""}</td>'
                    f'<td class="num">{eur(p["value_eur"], lang)}</td><td class="num">{num(p["weight_pct"], lang, 1)}%</td>'
                    f'<td class="num {tone(p["week_return_pct"])}">{num(p["week_return_pct"], lang, sign=True)}%</td>'
                    f'<td class="num {tone(p["return_3m_pct"])}">{num(p["return_3m_pct"], lang, sign=True)}%</td>'
                    f'<td>{t(p["trend"], lang) if p["trend"] else "–"}</td><td class="num">{p["rank"] or "–"}</td></tr>')
    cash = f["portfolio"]
    rows.append(f'<tr class="muted"><td><b>{t("cash", lang)}</b></td><td></td><td class="num">{eur(cash["cash_eur"], lang)}</td><td class="num">{num(cash["cash_pct"], lang, 1)}%</td><td></td><td></td><td></td><td></td></tr>')
    return f'''<section class="page flow">
<h2 class="top">{t("decisions", lang)}</h2>
{decisions_table(f, c, lang)}
<h2>{t("positions", lang)}</h2>
<table><thead><tr><th>{t("fund", lang)}</th><th>{t("role", lang)}</th><th class="num">{"Value" if lang == "en" else "Waarde"}</th><th class="num">{t("weight", lang)}</th>
<th class="num">{t("w1", lang)}</th><th class="num">{t("m3", lang)}</th><th>{t("trend", lang)}</th><th class="num">{t("rank", lang)}</th></tr></thead><tbody>{"".join(rows)}</tbody></table>
</section>'''


def page_scan(f, c, lang, method=""):
    rg = f["regime"]
    def srow(r):
        flags = []
        if r["held"]:
            flags.append(f'<span class="pill">{t("held", lang)}</span>')
        if r.get("new_in_top5"):
            flags.append(f'<span class="pill new">{t("new", lang)}</span>')
        bar = f'<span class="bar"><span style="width:{max(2, r["score"])}%"></span></span>'
        return (f'<tr><td class="num">{r["rank"]}</td><td><b>{e(r["id"])}</b> {"".join(flags)}<div class="sub">{e(short_name(r["name"]))}</div></td>'
                f'<td class="num">{r["score"]} {bar}</td>'
                f'<td class="num {tone(r["return_3m_pct"])}">{num(r["return_3m_pct"], lang, 1, True)}%</td>'
                f'<td class="num {tone(r["return_6m_pct"])}">{num(r["return_6m_pct"], lang, 1, True)}%</td>'
                f'<td class="num {tone(r["return_12m_pct"])}">{num(r["return_12m_pct"], lang, 1, True)}%</td><td>{t(r["trend"], lang)}</td></tr>')
    head = (f'<thead><tr><th class="num">#</th><th>{t("fund", lang)}</th><th class="num">{t("score", lang)}</th><th class="num">{t("m3", lang)}</th>'
            f'<th class="num">{t("m6", lang)}</th><th class="num">{t("m12", lang)}</th><th>{t("trend", lang)}</th></tr></thead>')
    mk = "".join(f'<tr><td>{e(m["label_" + lang])} <span class="sub-inline">{e(m["id"])}</span></td><td class="num {tone(m["week_pct"])}">{num(m["week_pct"], lang, sign=True)}%</td>'
                 f'<td class="num {tone(m["return_3m_pct"])}">{num(m["return_3m_pct"], lang, 1, True)}%</td><td class="num {tone(m["return_12m_pct"])}">{num(m["return_12m_pct"], lang, 1, True)}%</td></tr>' for m in f["market"])
    mac = []
    for m in f["macro"].values():
        if not m.get("available"):
            mac.append(f'<tr class="muted"><td>{e(m["label_" + lang])}</td><td colspan="4">{t("unavailable", lang)}</td></tr>')
            continue
        u = m["unit"]
        monthly = m.get("source") == "eurostat"
        nd = 4 if not u else (1 if monthly else 2)
        stale = f' <span class="pill">{t("not_current", lang)}</span>' if m.get("stale") else ""
        mac.append(f'<tr><td>{e(m["label_" + lang])}{stale}</td><td class="num"><b>{num(m["value"], lang, nd)}{u}</b></td><td class="num">{num(m["value_1m_ago"], lang, nd)}{u if m["value_1m_ago"] is not None else ""}</td>'
                   f'<td class="num">{num(m["value_1y_ago"], lang, nd)}{u if m["value_1y_ago"] is not None else ""}</td><td class="num sub-inline">{(MONTHS[lang][int(m["date"][5:7]) - 1] + " " + m["date"][:4]) if monthly else long_date(m["date"], lang)}</td></tr>')
    watch = "".join(f"<li>{e(w)}</li>" for w in c.get("watch", []))
    return f'''<section class="flow">
<h2>{t("scan", lang)}</h2>
<div class="state"><span class="tag {"pos" if rg["state"] == "risk_on" else "neg"}-bg">{t("state", lang)}: {t(rg["state"], lang)}</span>
<span>{t("breadth", lang, b=num(rg["breadth_pct"], lang, 1), t=rg["breadth_threshold_pct"])}</span></div>
<p class="note">{t("scan_intro", lang, n=rg["n_ranked"])}</p>
<h3>{t("top5", lang)}</h3><table class="scan">{head}<tbody>{"".join(srow(r) for r in f["scan_top5"])}</tbody></table>
{radar_html(f, lang)}
<h2>{t("watch", lang)}</h2><ul class="watch">{watch}</ul>
<h2>{t("markets", lang)}</h2>
<p>{e(c["markets"])}</p>
<table><thead><tr><th>{t("asset", lang)}</th><th class="num">{t("w1", lang)}</th><th class="num">{t("m3", lang)}</th><th class="num">{t("m12", lang)}</th></tr></thead><tbody>{mk}</tbody></table>
<table class="gap"><thead><tr><th>{t("indicator", lang)}</th><th class="num">{t("latest", lang)}</th><th class="num">{t("m1ago", lang)}</th><th class="num">{t("y1ago", lang)}</th><th class="num">{t("asof", lang)}</th></tr></thead><tbody>{"".join(mac)}</tbody></table>
{method}'''


def page_method(f, lang, ai=False):
    r = f["rules"]
    if lang == "nl":
        how = [
            f"Kern: VWCE (aandelen) en EUNA (obligaties), daaromheen {r['satellites']['risk_on']} satellieten van circa {num(r['satellite_weight_pct'], 'nl', 0)}% en circa {num(r['cash_target_pct'], 'nl', 0)}% kas. Satellieten zijn de sterkste fondsen op rendement over 3, 6 en 12 maanden met een opwaartse trend, één per thema of regio.",
            f"Een satelliet blijft zolang hij in de top 15 staat en de trend op is; een nieuw fonds vervangt hem alleen bij minstens {r['replacement_margin_pts']} punten meer. Verkoop op trend volgt na twee weken onder het 200-daags gemiddelde.",
            f"Defensief bij een dalende trend in wereldaandelen en zwakke breedte: {r['satellites']['risk_off']} satellieten, de rest in een geldmarktfonds (XEON); bij inflatie boven 3% en stijgend houdt de kern kortlopende staatsobligaties (IBGS) aan. Maximaal {r['max_changes_per_week']} fondswissels per week. Doel: meedoen met de markt en grote verliezen beperken; geen belofte van een beter rendement dan de benchmark.",
        ]
        data = ("Benchmark: 70% wereldwijde aandelen (VWCE) en 30% wereldwijde obligaties (EUNA), wekelijks geherbalanceerd. "
                "Koersen: slotkoersen op Xetra en Euronext Amsterdam in euro (Yahoo Finance), posities gecontroleerd tegen een tweede bron (Alpha Vantage). "
                "Rendementen zijn koersrendementen; bij uitkerende fondsen (Dist) zijn dividenden niet meegerekend. Transacties worden gemodelleerd tegen de slotkoers van woensdag "
                f"met hele stukken en {num(r['cost_bps'] / 100, 'nl')}% geschatte kosten per transactie. " +
                "Macrodata: ECB Data Portal, Federal Reserve Bank of New York en Eurostat. " +
                ("Het commentaar is opgesteld met behulp van AI op basis van uitsluitend de cijfers in dit rapport; elk getal in de tekst wordt automatisch gecontroleerd tegen die cijfers."
                 if ai else "Het commentaar is vaste tekst, automatisch gevuld met de cijfers in dit rapport."))
        disc = ("Dit rapport beschrijft een fictieve modelportefeuille die volgens vaste regels wordt beheerd. Er wordt niet daadwerkelijk belegd. Het rapport is algemene informatie "
                "en geen persoonlijk beleggingsadvies: het houdt geen rekening met uw financiële situatie, doelen of risicobereidheid. Beleggen brengt risico's met zich mee; u kunt "
                "(een deel van) uw inleg verliezen. In het verleden behaalde resultaten bieden geen garantie voor de toekomst. Lees voor u belegt de essentiële-informatiedocumenten (KID) van de fondsen.")
    else:
        how = [
            f"Core: VWCE (equities) and EUNA (bonds), with {r['satellites']['risk_on']} satellites of about {num(r['satellite_weight_pct'], 'en', 0)}% and about {num(r['cash_target_pct'], 'en', 0)}% cash. Satellites are the strongest funds on 3-, 6- and 12-month returns in an uptrend, one per theme or region.",
            f"A satellite stays while it ranks in the top 15 with its trend up; a newcomer replaces it only if it scores at least {r['replacement_margin_pts']} points higher. A trend sale follows two weeks below the 200-day average.",
            f"Defensive when world equity trends down and breadth is weak: {r['satellites']['risk_off']} satellites, the rest in a money-market fund (XEON); with inflation above 3% and rising, the core holds short-dated government bonds (IBGS). At most {r['max_changes_per_week']} fund changes per week. Aim: keep up with the market and limit large losses; no promise to beat the benchmark.",
        ]
        data = ("Benchmark: 70% world equity (VWCE) and 30% global bonds (EUNA), rebalanced weekly. "
                "Prices: closing prices on Xetra and Euronext Amsterdam in euro (Yahoo Finance), with holdings checked against a second source (Alpha Vantage). "
                "Returns are price returns; for distributing funds (Dist) dividends are not included. Trades are modelled at the Wednesday close in whole shares "
                f"with an estimated {num(r['cost_bps'] / 100, 'en')}% cost per trade. Macro data: ECB Data Portal, Federal Reserve Bank of New York and Eurostat. "
                + ("The commentary is drafted with the help of AI from the figures in this report only; every number in the text is checked automatically against those figures."
                   if ai else "The commentary is fixed text, filled in automatically with the figures in this report."))
        disc = ("This report describes a hypothetical model portfolio managed by fixed rules. No money is actually invested. It is general information, not personal investment advice: "
                "it does not take your financial situation, objectives or risk tolerance into account. Investing involves risk; you can lose some or all of your money. "
                "Past performance is no guarantee of future results. Read the funds' key information documents (KID) before investing.")
    items = "".join(f"<li>{e(x)}</li>" for x in how)
    return f'''<h2>{t("method", lang)}</h2><ol class="how">{items}</ol>
<h2>{t("data", lang)}</h2><p class="small">{e(data)}</p>
<h2>{t("disclaimer", lang)}</h2><p class="small">{e(disc)}</p>
</section>'''



# ── Opportunity radar (information only) ─────────────────────────────────────
RADAR_T = {
    "radar": {"en": "Opportunity radar", "nl": "Kansenradar"},
    "radar_intro": {"en": "Information only, no decisions. Watching: not held, rank {a}–{b}, trend up. Candidate: also 2 weeks in the top {k} with trend up, ahead of {ref} over 12 months ({rr}%), score up on {w} weeks ago, no overlap with a holding.",
                    "nl": "Alleen informatie, geen besluit. Volgen: niet in bezit, rang {a}–{b}, trend op. Kandidaat: daarnaast 2 weken in de top {k} met trend op, over 12 maanden beter dan {ref} ({rr}%), score hoger dan {w} weken geleden, geen overlap met bezit."},
    "radar_threshold": {"en": " With all satellite slots filled, a newcomer needs a score of at least {s} under the current rules.",
                        "nl": " Met alle satellietplaatsen bezet heeft een nieuw fonds volgens de huidige regels een score van minstens {s} nodig."},
    "radar_none": {"en": "No fund meets the watch conditions this week.", "nl": "Geen fonds voldoet deze week aan de voorwaarden om te volgen."},
    "stage": {"en": "Stage", "nl": "Fase"}, "candidate": {"en": "Candidate", "nl": "Kandidaat"}, "watch_stage": {"en": "Watching", "nl": "Volgen"},
    "rank_then": {"en": "Rank (then)", "nl": "Rang (toen)"}, "score_then": {"en": "Score (then)", "nl": "Score (toen)"},
    "missing": {"en": "Still needed", "nl": "Nog nodig"},
    "m_top_two_weeks": {"en": "top {k} 2 wk", "nl": "top {k} 2 wk"},
    "m_trend_two_weeks": {"en": "trend 2 wk", "nl": "trend 2 wk"},
    "m_beats_reference": {"en": "> {ref} 12 mo", "nl": "> {ref} 12 mnd"},
    "m_improving": {"en": "score up", "nl": "score omhoog"},
    "m_no_overlap": {"en": "no overlap", "nl": "geen overlap"},
}


def rt(key: str, lang: str, **kw) -> str:
    return RADAR_T[key][lang].format(**kw)


def radar_html(f: dict, lang: str) -> str:
    rd = f.get("radar")
    if not rd:
        return ""
    k, ref = rd["keep_limit"], rd["reference"]
    intro = rt("radar_intro", lang, a=6, b=20, k=k, ref=ref, rr=num(rd["reference_return_12m_pct"], lang, 1, True), w=rd["compare_weeks"])
    if rd.get("entry_threshold_score") is not None:
        intro += rt("radar_threshold", lang, s=rd["entry_threshold_score"])
    rows = []
    for x in rd["items"]:
        need = ", ".join(rt("m_" + m, lang, k=k, ref=ref) for m in x["missing"]) or "–"
        tag = (f'<span class="tag buy">{rt("candidate", lang)}</span>' if x["stage"] == "candidate" else f'<span class="tag planned">{rt("watch_stage", lang)}</span>')
        rows.append(f'<tr><td class="nw"><b>{e(x["id"])}</b> <span class="sub-inline">{e(short_name(x["name"])[:24])}</span></td><td>{tag}</td>'
                    f'<td class="num">{x["rank"]} <span class="sub-inline">({x["rank_before"] if x["rank_before"] is not None else "–"})</span></td>'
                    f'<td class="num">{x["score"]} <span class="sub-inline">({x["score_before"] if x["score_before"] is not None else "–"})</span></td>'
                    f'<td class="num {tone(x["return_12m_pct"])}">{num(x["return_12m_pct"], lang, 1, True)}%</td><td class="small">{e(need)}</td></tr>')
    table = (f'<table class="scan"><thead><tr><th>{t("fund", lang)}</th><th>{rt("stage", lang)}</th><th class="num">{rt("rank_then", lang)}</th>'
             f'<th class="num">{rt("score_then", lang)}</th><th class="num">{t("m12", lang)}</th><th>{rt("missing", lang)}</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'
             if rows else f'<p class="note">{rt("radar_none", lang)}</p>')
    return f'<h3>{rt("radar", lang)}</h3><p class="note">{e(intro)}</p>{table}{theses_html(f, lang)}'


# ── Forward-looking theses (pilot, information only; v2/thesis.py) ───────────
TH_T = {
    "title": {"en": "Outlook: Claude's theses (pilot)", "nl": "Vooruitblik: theses van Claude (pilot)"},
    "intro": {"en": "Information only, no decisions. Each week Claude reads public news and data, builds theses with a cause-and-effect chain and estimates the chance that the fund beats VWCE over the horizon; a red team argues against each one three times, without seeing that chance. The chance shown blends Claude with the fund's recent record, shrunk to 50%. Active = the price confirms; rejected = turned down by the red team or below {m}%; no room = passed but the list was full. Every thesis is scored at its horizon. Regime: {r}.",
              "nl": "Alleen informatie, geen besluit. Claude leest elke week openbaar nieuws en data, bouwt theses met een keten van oorzaak en gevolg en schat de kans dat het fonds VWCE verslaat binnen de horizon; een rood team zoekt drie keer de tegenargumenten, zonder die kans te zien. De getoonde kans mengt Claude met het recente verleden van het fonds, teruggetrokken naar 50%. Actief = de koers bevestigt; afgewezen = door het rode team of onder {m}%; geen plek = goedgekeurd maar de lijst was vol. Elke these wordt op de horizon gescoord. Regime: {r}."},
    "thesis": {"en": "Thesis", "nl": "These"}, "chance": {"en": "Chance", "nl": "Kans"}, "horizon": {"en": "Horizon", "nl": "Horizon"},
    "stage": {"en": "Stage", "nl": "Fase"}, "active": {"en": "Active", "nl": "Actief"}, "idea": {"en": "Idea", "nl": "Idee"},
    "rejected": {"en": "Rejected", "nl": "Afgewezen"}, "no_room": {"en": "No room", "nl": "Geen plek"},
    "blind": {"en": " Blind score (Claude without prices, all {f} funds, {w} weeks): {n} weeks logged{x}.", "nl": " Blinde score (Claude zonder koersen, alle {f} fondsen, {w} weken): {n} weken vastgelegd{x}."},
    "blind_x": {"en": "; extra beyond momentum and record {c} pts per sd (t {t}, {k} weeks scored)", "nl": "; extra bovenop momentum en verleden {c} pt per sd (t {t}, {k} weken gescoord)"},
    "since": {"en": "since {d}", "nl": "sinds {d}"},
    "base": {"en": " · recent record, shrunk: {b}%", "nl": " · recent verleden, afgezwakt: {b}%"},
    "cards_note": {"en": " The full reasoning per thesis is in the attachment.", "nl": " De volledige onderbouwing per these staat in de bijlage (Engels)."},
    "naive": {"en": "; trend-only forecast {x}", "nl": "; alleen-trend-voorspelling {x}"},
    "1m": {"en": "1 mo", "nl": "1 mnd"}, "3m": {"en": "3 mo", "nl": "3 mnd"}, "6m": {"en": "6 mo", "nl": "6 mnd"},
    "none": {"en": "No open theses.", "nl": "Geen open theses."},
    "no_ai": {"en": " No new theses this week: Claude was not available.", "nl": " Geen nieuwe theses deze week: Claude was niet beschikbaar."},
    "score": {"en": "Shadow portfolio of the active theses since {d}: {s}%, against {r}% for the momentum radar and {v}% for VWCE (total returns, dividends included). Scored so far: {n} theses, {h} correct{b}. Process check after {w} weeks; first verdict after {vd} weeks.",
              "nl": "Schaduwportefeuille van de actieve theses sinds {d}: {s}%, tegen {r}% voor de momentumradar en {v}% voor VWCE (totaalrendement, inclusief dividend). Tot nu toe gescoord: {n} theses, {h} goed{b}. Procescontrole na {w} weken; eerste oordeel na {vd} weken."},
    "brier": {"en": ", Brier score {x} (always 50% = 0.25)", "nl": ", Brier-score {x} (altijd 50% = 0,25)"},
}


def tht(key: str, lang: str, **kw) -> str:
    return TH_T[key][lang].format(**kw)


def theses_html(f: dict, lang: str) -> str:
    th = f.get("theses")
    if not th or not th.get("available"):
        return ""
    intro = tht("intro", lang, r=th["regime"]["label_" + lang], m=th.get("min_probability_pct", 55))
    if th.get("source") == "none":
        intro += tht("no_ai", lang)
    rows = []
    for x in th["open"]:
        cls, st = {"active": ("buy", tht("active", lang)), "idea": ("planned", tht("idea", lang)), "no_room": ("planned", tht("no_room", lang))}.get(x["stage"], ("sell", tht("rejected", lang)))
        rows.append(f'<tr><td>{e(x["title_" + lang])}<div class="sub">{e(x["id"])} · {tht("since", lang, d=long_date(x["created"], lang))}{tht("base", lang, b=x["record_pct"]) if x.get("record_pct") is not None else ""}</div></td>'
                    f'<td class="nw"><b>{e(x["fund"])}</b></td><td class="num">{x["probability_pct"]}%</td><td class="nw">{tht(x["horizon"], lang)}</td>'
                    f'<td><span class="tag {cls}">{st}</span></td></tr>')
    table = (f'<table class="scan"><thead><tr><th>{tht("thesis", lang)}</th><th>{t("fund", lang)}</th><th class="num">{tht("chance", lang)}</th>'
             f'<th>{tht("horizon", lang)}</th><th>{tht("stage", lang)}</th></tr></thead><tbody>{"".join(rows)}</tbody></table>'
             if rows else f'<p class="note">{tht("none", lang)}</p>')
    sc, sh = th["score"], th["shadow"]
    b = tht("brier", lang, x=num(sc["brier"], lang, 3)) if sc["brier"] is not None else ""
    if sc.get("brier_naive") is not None:
        b += tht("naive", lang, x=num(sc["brier_naive"], lang, 3))
    score = tht("score", lang, d=long_date(sh["since"], lang), s=num(sh["shadow_pct"], lang, sign=True), r=num(sh["radar_pct"], lang, sign=True),
                v=num(sh["vwce_pct"], lang, sign=True), n=sc["closed"], h=sc["hits"], b=b, w=sc["review_after_weeks"], m=sc["min_closed"], vd=sc.get("verdict_after_weeks") or 52)
    bl = th.get("blind") or {}
    if bl.get("weeks_logged"):
        hp = (bl.get("horizons") or {}).get("primary") or {}
        x = tht("blind_x", lang, c=num(hp["claude_coef_pts"], lang, 2, sign=True), t=num(hp["claude_t"], lang, 1) if hp.get("claude_t") is not None else "–",
                k=hp["closed_weeks"]) if hp.get("claude_coef_pts") is not None else ""
        score += tht("blind", lang, f=len(bl.get("this_week") or []), w=hp.get("weeks", 4), n=bl["weeks_logged"], x=x)
    if th.get("cards") or bl.get("this_week"):
        score += tht("cards_note", lang)
    return f'<h3>{tht("title", lang)}</h3><p class="note">{e(intro)}</p>{table}<p class="note">{e(score)}</p>'

CARD_T = {
    "title": {"en": "Opportunity radar: the reasoning behind each thesis", "nl": "Kansenradar: de onderbouwing per these"},
    "intro": {"en": "Written by Claude from the numbered public news and data of this week; checked by code (every source exists, every number is in the inputs). Information only, not advice. The chance that the fund beats VWCE over the horizon is a fixed blend: half Claude (the analyst's estimate and the red team's median of three runs, made without seeing the analyst's number), half the fund's recent record against VWCE, shrunk to 50% because it rests on few independent periods.",
              "nl": "Geschreven door Claude op basis van het genummerde openbare nieuws en de data van deze week; gecontroleerd door code (elke bron bestaat, elk getal staat in de invoer). Alleen informatie, geen advies. De kans dat het fonds VWCE verslaat binnen de horizon is een vaste mix: half Claude (de analist en de mediaan van drie runs van het rode team, dat de kans van de analist niet ziet), half het recente verleden van het fonds tegen VWCE, teruggetrokken naar 50% omdat het op weinig onafhankelijke perioden rust."},
    "meta": {"en": "{st} · {f} · horizon {h} · chance {p}% = blend of analyst {pp}%, red team {rt} and recent record {b} · lens: {l}",
             "nl": "{st} · {f} · horizon {h} · kans {p}% = mix van analist {pp}%, rood team {rt} en recent verleden {b} · invalshoek: {l}"},
    "rt": {"en": "{m}% (runs {r})", "nl": "{m}% (runs {r})"},
    "rec": {"en": "{raw}% raw, {s}% shrunk", "nl": "{raw}% ruw, {s}% afgezwakt"},
    "why": {"en": "Why not shown as a thesis", "nl": "Waarom geen these"},
    "support": {"en": "Do the sources support it? (red team)", "nl": "Dragen de bronnen het? (rood team)"},
    "blind_title": {"en": "Blind score: Claude without prices", "nl": "Blinde score: Claude zonder koersen"},
    "blind_intro": {"en": "Each week Claude gives every fund a chance to beat VWCE over {w} weeks from news and macro data only: no prices, ranks or trends, three runs (median; spread = disagreement between runs). Measured each week against momentum (12-month return) and the recent record: only what Claude adds beyond those counts. First verdict after {v} weeks.",
                    "nl": "Elke week geeft Claude elk fonds een kans om VWCE te verslaan over {w} weken, alleen op basis van nieuws en macrodata: geen koersen, rang of trend, drie runs (mediaan; spreiding = onenigheid tussen runs). Elke week gemeten tegen momentum (12-maandsrendement) en het recente verleden: alleen wat Claude daarbovenop toevoegt telt. Eerste oordeel na {v} weken."},
    "blind_top": {"en": "Highest this week", "nl": "Hoogste deze week"}, "blind_bottom": {"en": "Lowest this week", "nl": "Laagste deze week"},
    "blind_eval": {"en": "Measured so far", "nl": "Tot nu toe gemeten"},
    "eval_row": {"en": "{h} weeks: {k} weeks scored · extra beyond momentum and record {c} pts per sd (t {t}) · rank correlation Claude {ic1}, momentum {ic2}, record {ic3}",
                 "nl": "{h} weken: {k} weken gescoord · extra bovenop momentum en verleden {c} pt per sd (t {t}) · rangcorrelatie Claude {ic1}, momentum {ic2}, verleden {ic3}"},
    "brier_parts": {"en": "Closed theses, Brier score per forecaster (lower is better; always 50% = 0.25): analyst {a}, red team {r}, record {rc}, final {f}, trend-only {n}. Mean excess return over VWCE {x} pts.",
                    "nl": "Gesloten theses, Brier-score per voorspeller (lager is beter; altijd 50% = 0,25): analist {a}, rood team {r}, verleden {rc}, eindkans {f}, alleen trend {n}. Gemiddeld meerrendement t.o.v. VWCE {x} pt."},
    "trigger": {"en": "Trigger", "nl": "Aanleiding"}, "chain": {"en": "Cause and effect", "nl": "Keten van oorzaak en gevolg"},
    "priced": {"en": "What is already priced in", "nl": "Wat al is ingeprijsd"}, "falsified": {"en": "Refuted if", "nl": "Weerlegd als"},
    "counter": {"en": "Red team", "nl": "Rode team"}, "sources": {"en": "Sources", "nl": "Bronnen"},
    "path": {"en": "Chance over time", "nl": "Kans door de tijd"},
}


def scores_html(th: dict, lang: str, ct) -> str:
    bp, sc = th.get("brier_parts") or {}, th.get("score") or {}
    if not sc.get("closed"):
        return ""
    f = lambda k: num(bp[k], lang, 3) if bp.get(k) is not None else "–"
    x = num(th["mean_excess_pts"], lang, 2, sign=True) if th.get("mean_excess_pts") is not None else "–"
    return f'<p class="note">{e(ct("brier_parts", a=f("brier_analyst"), r=f("brier_redteam"), rc=f("brier_record"), f=f("brier"), n=f("brier_naive"), x=x))}</p>'


def blind_html(th: dict, lang: str, ct) -> str:
    bl = th.get("blind") or {}
    rows = bl.get("this_week") or []
    if not rows:
        return ""
    hz = bl.get("horizons") or {}
    w = (hz.get("primary") or {}).get("weeks", 4)
    v = (th.get("score") or {}).get("verdict_after_weeks", 52)
    tr = lambda xs: "".join(f'<tr><td class="nw"><b>{e(x["fund"])}</b></td><td class="num">{round(x["probability"] * 100)}%</td><td class="num">±{round(x["spread"] * 100)}</td></tr>' for xs_ in [xs] for x in xs_)
    tab = lambda title, xs: (f'<div style="flex:1"><h3>{ct(title)}</h3><table class="scan"><tbody>{tr(xs)}</tbody></table></div>')
    evals = []
    for key in ("primary", "secondary"):
        h = hz.get(key) or {}
        if not h.get("closed_weeks"):
            continue
        g = lambda k: num(h["ic"][k], lang, 2, sign=True) if h["ic"].get(k) is not None else "–"
        evals.append(f'<li>{e(ct("eval_row", h=h["weeks"], k=h["closed_weeks"], c=num(h["claude_coef_pts"], lang, 2, sign=True) if h.get("claude_coef_pts") is not None else "–", t=num(h["claude_t"], lang, 1) if h.get("claude_t") is not None else "–", ic1=g("claude"), ic2=g("momentum"), ic3=g("record")))}</li>')
    ev = f'<h3>{ct("blind_eval")}</h3><ul class="watch small">{"".join(evals)}</ul>' if evals else ""
    return (f'<div class="card"><h2>{ct("blind_title")}</h2><p class="note">{e(ct("blind_intro", w=w, v=v))}</p>'
            f'<div style="display:flex;gap:16pt">{tab("blind_top", rows[:8])}{tab("blind_bottom", rows[-8:][::-1])}</div>{ev}</div>')


def render_cards(f: dict, out_dir: Path) -> dict:
    """Separate PDF with the full thesis cards (the attachment), in English. Returns {"en": path}; empty when there are no cards."""
    from weasyprint import HTML
    th = f.get("theses") or {}
    cards = th.get("cards") or []
    bl = th.get("blind") or {}
    if not cards and not bl.get("this_week"):
        return {}
    res = {}
    for lang in ("en",):  # owner 2026-12-14: the reasoning attachment is in English (Claude's own words); the report stays NL + EN
        ct = lambda key_, **kw: CARD_T[key_][lang].format(**kw)
        blocks = []
        for c in cards:
            trig, priced, fals, counter = c["trigger"], c["priced_in"], c["falsified_if"], c["counter"]
            chain = [f'{x.get("step", "")}: {x.get("mechanism", "")}' + (f' ({x["precedent"]})' if x.get("precedent") else "") for x in c["chain"]]
            stage = {"active": TH_T["active"], "idea": TH_T["idea"], "no_room": TH_T["no_room"]}.get(c["status"], TH_T["rejected"])[lang]
            br = f'{round(c["base_rate"] * 100)}%' if c.get("base_rate") is not None else "–"
            src = "".join(f'<li><b>{e(x.get("nid") or x.get("did"))}</b> {e(x.get("title") or x.get("what", ""))}'
                          + (f' <span class="sub">({e(x.get("source", ""))}, {e(x.get("date", ""))})</span>' if x.get("nid") else "") + "</li>" for x in c.get("sources") or [])
            hist = " → ".join(f'{num(p_ * 100, lang, 0)}%' for _, p_ in (c.get("history") or []))
            rt = (ct("rt", m=round(c["probability_redteam"] * 100), r=" / ".join(f"{round(x * 100)}" for x in c.get("redteam_runs") or []))
                  if c.get("probability_redteam") is not None else "–")
            if c.get("record_shrunk") is not None:
                br = ct("rec", raw=round(c["record_raw"] * 100), s=round(c["record_shrunk"] * 100))
            sup = c.get("support") or {}
            sup_html = (f'<h3>{ct("support")}</h3><p class="small">' + " · ".join(f"{e(k)}: {e(v)}" for k, v in sorted(sup.items())) + "</p>") if sup else ""
            why = f'<h3>{ct("why")}</h3><p>{e(c["why_not"])}</p>' if c.get("why_not") else ""
            blocks.append(f'''<div class="card"><div class="sub">{e(c["id"])} · {ct("meta", st=stage, f=e(c["fund"]), h=tht(c["horizon"], lang), p=round(c["probability"] * 100),
pp=round((c.get("probability_proposed") or c["probability"]) * 100), rt=rt, b=br, l=e(c.get("lens_nl" if lang == "nl" else "lens") or c.get("lens") or "–"))}</div>
<h2>{e(c["title_" + lang])}</h2>
<h3>{ct("trigger")}</h3><p>{e(trig)}</p>
<h3>{ct("chain")}</h3><ol class="how">{"".join(f"<li>{e(x)}</li>" for x in chain)}</ol>
<h3>{ct("priced")}</h3><p>{e(priced)}</p>
<h3>{ct("falsified")}</h3><ul class="watch">{"".join(f"<li>{e(x)}</li>" for x in fals)}</ul>
<h3>{ct("counter")}</h3><p>{e(counter)}</p>{sup_html}{why}
{f'<h3>{ct("path")}</h3><p>{hist}</p>' if hist and len(c.get("history") or []) > 1 else ""}
<h3>{ct("sources")}</h3><ul class="watch small">{src}</ul></div>''')
        css = CSS.replace("var(--footer)", f'"{T["footer"][lang]}"') + ".card {{ border-top: 2px solid #1d1d1b; margin-top: 12pt; padding-top: 4pt; }} .card h2 {{ border: 0; margin-top: 4pt; padding-top: 0; }}".replace("{{", "{").replace("}}", "}")
        doc = (f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8"><style>{css}</style></head><body>'
               f'<div class="mast"><div><div class="brand">{ct("title")}</div><div class="subbrand">{t("title", lang)}</div></div><div class="date">{long_date(f["report_date"], lang)}</div></div>'
               f'<p class="note">{e(ct("intro"))}</p>{scores_html(th, lang, ct)}{"".join(blocks)}{blind_html(th, lang, ct)}</body></html>')
        path = out_dir / f"kansenradar_{lang}_{f['report_date'].replace('-', '')}.pdf"
        HTML(string=doc).write_pdf(path)
        res[lang] = path
    return res

CSS = f"""
@font-face {{ font-family: Inter; src: url('{(FONTS / "Inter-Regular.otf").as_uri()}'); font-weight: 400; }}
@font-face {{ font-family: Inter; src: url('{(FONTS / "Inter-Medium.otf").as_uri()}'); font-weight: 500; }}
@font-face {{ font-family: Inter; src: url('{(FONTS / "Inter-SemiBold.otf").as_uri()}'); font-weight: 600; }}
@font-face {{ font-family: Inter; src: url('{(FONTS / "Inter-Bold.otf").as_uri()}'); font-weight: 700; }}
@font-face {{ font-family: InterDisplay; src: url('{(FONTS / "InterDisplay-SemiBold.otf").as_uri()}'); font-weight: 600; }}
@page {{ size: A4; margin: 16mm 15mm 16mm 15mm;
  @bottom-left {{ content: var(--footer); font: 7.5pt Inter; color: #8a8882; }}
  @bottom-right {{ content: counter(page) " / " counter(pages); font: 7.5pt Inter; color: #8a8882; }} }}
html {{ font-family: Inter, sans-serif; font-size: 9pt; color: #1d1d1b; line-height: 1.45; }}
.page {{ page-break-after: always; }} .page:last-child, .page.flow {{ page-break-after: auto; }}
.mast {{ display: flex; justify-content: space-between; align-items: flex-end; border-bottom: 2px solid #1d1d1b; padding-bottom: 6pt; margin-bottom: 14pt; }}
.brand {{ font: 600 17pt InterDisplay, Inter; letter-spacing: -0.2pt; white-space: nowrap; }}
.subbrand {{ font-size: 8.5pt; color: #6b6a66; }}
.date {{ font-weight: 500; font-size: 9.5pt; }}
h1 {{ font: 600 19pt/1.2 InterDisplay, Inter; margin: 0 0 8pt; letter-spacing: -0.3pt; }}
h2 {{ font: 600 11.5pt InterDisplay, Inter; margin: 16pt 0 6pt; padding-top: 6pt; border-top: 1px solid #e6e4df; }}
h3 {{ font-size: 9pt; font-weight: 600; margin: 10pt 0 4pt; color: #52514e; text-transform: uppercase; letter-spacing: 0.4pt; }}
.lead {{ font-size: 10.5pt; color: #2e2d2a; margin: 0 0 12pt; }}
.kpis {{ display: flex; gap: 8pt; margin-bottom: 4pt; }}
.kpi {{ flex: 1; background: #f6f5f2; border-radius: 4pt; padding: 8pt 9pt; }}
.k-label {{ font-size: 7.5pt; color: #6b6a66; text-transform: uppercase; letter-spacing: 0.3pt; }}
.k-main {{ font: 600 15pt InterDisplay, Inter; margin: 2pt 0; }}
.k-sub {{ font-size: 8pt; color: #6b6a66; }}
.pos {{ color: #1a7f37; }} .neg {{ color: #b42318; }}
table {{ width: 100%; border-collapse: collapse; font-size: 8.3pt; }}
th {{ text-align: left; font-weight: 600; color: #6b6a66; font-size: 7.5pt; text-transform: uppercase; letter-spacing: 0.3pt; border-bottom: 1px solid #1d1d1b; padding: 3pt 4pt; }}
td {{ padding: 4pt 4pt; border-bottom: 1px solid #ecebe7; vertical-align: top; }}
.num {{ text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }}
.sub {{ font-size: 7.3pt; color: #6b6a66; }} .sub-inline {{ font-size: 7.3pt; color: #8a8882; }}
.muted td {{ color: #6b6a66; }}
.tag {{ display: inline-block; font-size: 7pt; font-weight: 600; text-transform: uppercase; letter-spacing: 0.3pt; padding: 1.5pt 5pt; border-radius: 3pt; }}
.tag.buy {{ background: #e3f1e7; color: #1a7f37; }} .tag.sell {{ background: #fbe7e5; color: #b42318; }} .tag.planned {{ background: #efeee9; color: #52514e; }}
.tag.pos-bg {{ background: #e3f1e7; color: #1a7f37; }} .tag.neg-bg {{ background: #fbe7e5; color: #b42318; }}
.dec td:last-child {{ width: 60%; }}
.pill {{ font-size: 6.5pt; font-weight: 600; color: #52514e; background: #efeee9; border-radius: 6pt; padding: 0.5pt 4pt; margin-left: 2pt; }}
.pill.new {{ color: #1c5cab; background: #e6eefb; }}
.bar {{ display: inline-block; width: 34pt; height: 4pt; background: #efeee9; border-radius: 2pt; margin-left: 4pt; vertical-align: middle; }}
.bar span {{ display: block; height: 4pt; background: {BLUE}; border-radius: 2pt; }}
.state {{ display: flex; gap: 8pt; align-items: center; font-size: 8.5pt; margin-bottom: 4pt; }}
.note {{ color: #6b6a66; font-size: 8pt; margin: 2pt 0 6pt; }}
.chart-head {{ display: flex; justify-content: space-between; font-size: 8pt; color: #52514e; margin-bottom: 2pt; }}
.legend i {{ display: inline-block; width: 10pt; height: 2pt; vertical-align: middle; margin: 0 3pt 0 8pt; border-radius: 1pt; }}
table.gap {{ margin-top: 10pt; }} h2, h3 {{ break-after: avoid; }} tr, li {{ break-inside: avoid; }} h2.top {{ margin-top: 0; }}
b {{ font-feature-settings: "zero" 1; }}
ul.watch, ol.how {{ margin: 0; padding-left: 14pt; }} ul.watch li {{ margin-bottom: 4pt; }}
ol.how li {{ margin-bottom: 2.5pt; font-size: 8.5pt; }}
td.nw {{ white-space: nowrap; }} table.scan td {{ padding: 2.5pt 4pt; }} table.scan .sub {{ display: inline; margin-left: 3pt; }}
.small {{ font-size: 7.8pt; color: #3a3936; margin: 0 0 4pt; }}
.kpis {{ margin-bottom: 12pt; }}
.story {{ display: flex; gap: 16pt; margin-top: 8pt; border-top: 1px solid #e6e4df; padding-top: 4pt; }}
.narr {{ flex: 1.45; }} .narr p {{ margin: 0 0 4pt; font-size: 9.3pt; color: #2e2d2a; }}
.att {{ flex: 1; padding-top: 10pt; }}
.att-title {{ font-weight: 600; font-size: 9pt; }} .att-sub {{ font-size: 7.5pt; color: #6b6a66; margin-bottom: 4pt; }}
.att-total {{ font-size: 8pt; color: #52514e; border-top: 1px solid #e6e4df; margin-top: 3pt; padding-top: 3pt; }}
"""


def render_html(f: dict, c: dict, lang: str, ai: bool = False) -> str:
    css = CSS.replace("var(--footer)", f'"{T["footer"][lang]}"')
    body = page_summary(f, c, lang) + page_performance(f, c, lang) + page_scan(f, c, lang, method=page_method(f, lang, ai=ai))
    return f'<!DOCTYPE html><html lang="{lang}"><head><meta charset="utf-8"><title>{t("title", lang)} {f["report_date"]}</title><style>{css}</style></head><body>{body}</body></html>'


def layout_problems(html_text: str, pdf_pages: int) -> list[str]:
    """Hard problems only (they block delivery). Length is not one: see layout_warnings."""
    probs = []
    text = re.sub(r"<style>.*?</style>", "", html_text, flags=re.S)
    text = re.sub(r"<[^>]+>", " ", text)
    for bad in ("/tmp", "/home/", r"\bNone\b", r"\bnan\b", r"\bnull\b"):
        if re.search(bad, text):
            probs.append(f"forbidden text: {bad}")
    ids = WHY_DROP.findall(text)
    if ids:
        probs.append(f"internal identifiers in text: {sorted(set(ids))[:5]}")
    return probs


def layout_warnings(pdf_pages: int) -> list[str]:
    """Soft problems: the report is still correct, so it is sent, with a warning to the owner."""
    return [f"page count {pdf_pages} outside 3–5"] if not 3 <= pdf_pages <= 5 else []


def render(f: dict, c: dict, out_dir: Path) -> dict:
    from weasyprint import HTML
    out_dir.mkdir(parents=True, exist_ok=True)
    result = {}
    for lang in ("nl", "en"):
        h = render_html(f, c[lang], lang, ai=str(c.get("source", {}).get(lang, "")).startswith("ai:"))
        stem = f"weekly_etf_review_{'nl_' if lang == 'nl' else ''}{f['report_date'].replace('-', '')}"
        (out_dir / f"{stem}.html").write_text(h, encoding="utf-8")
        doc = HTML(string=h, base_url=str(ROOT)).render()
        doc.write_pdf(out_dir / f"{stem}.pdf")
        result[lang] = {"pdf": str(out_dir / f"{stem}.pdf"), "pages": len(doc.pages), "problems": layout_problems(h, len(doc.pages)), "warnings": layout_warnings(len(doc.pages))}
    return result
