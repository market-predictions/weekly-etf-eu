"""Alpha research: do four pre-registered improvements beat a passive mix of equal risk?

Design (fixed before looking at results, 2026-11-15):
  * One continuous weekly run 2016-01-06 → latest Wednesday, from €100k cash.
    Metrics are split into a design period (2016–2021) and a test period (2022–2026).
    Parameters are not tuned; the values below were set a priori.
  * Long-history stand-ins: core equity / trend reference IWDA, core bonds EUNH
    (VWCE and EUNA do not exist before 2017–2019).
  * Yardstick: a weekly-rebalanced IWDA/EUNH mix with the SAME volatility as the
    variant over the same period. Alpha = variant return − that mix's return.
  * HICP is used only after publication: month m becomes known on the 20th of m+1.
  * Criterion: an improvement is kept only if it adds alpha in BOTH periods.

Variants:
  base  – current rules
  V1    – core equity share scaled to 15% world-equity volatility (30–100% of core)
  V2    – momentum skips the latest month (21 trading days)
  V3    – inflation ≥ 3% and rising → core bonds in short euro govt (IBGS)
  V4    – a theme may enter only if its 12-month return beats world equity
  ALL   – V1+V2+V3+V4
"""
from __future__ import annotations

import copy
import csv
import json
import math
from datetime import date, timedelta
from pathlib import Path

import yaml

from v2.engine import Prices, apply, decide, scan

ROOT = Path(__file__).resolve().parent
SPLIT = "2022-01-01"


def wednesdays(start: date, end: date) -> list[str]:
    d = start + timedelta(days=(2 - start.weekday()) % 7)
    out = []
    while d <= end:
        out.append(d.isoformat())
        d += timedelta(days=7)
    return out


def hicp_known(hicp: list[tuple[str, float]], d: str) -> tuple[float | None, float | None]:
    """Latest HICP y/y published by date d (month m known from the 20th of m+1), and 3 months earlier."""
    dd = date.fromisoformat(d)
    known = []
    for m, v in hicp:
        y, mo = int(m[:4]), int(m[5:7])
        pub = date(y + (mo == 12), mo % 12 + 1, 20)
        if pub <= dd:
            known.append(v)
    return (known[-1] if known else None, known[-4] if len(known) >= 4 else None)


def run(pol: dict, prices: Prices, uni: list[dict], hicp, dates: list[str]) -> list[dict]:
    hold, cash, weeks, changes = {}, 100000.0, [], 0
    for d in dates:
        p = copy.deepcopy(pol)
        h, h3 = hicp_known(hicp, d)
        p["_runtime"] = {"hicp": h, "hicp_3m_ago": h3}
        sc = scan(prices, uni, p, d)
        dec = decide(d, hold, cash, prices, uni, p, sc)
        before = set(hold)
        hold, cash = apply(hold, cash, dec)
        changes += len(set(hold) ^ before)
        nav = cash + sum(sh * prices.close(i, d) for i, sh in hold.items())
        weeks.append({"date": d, "nav": nav, "changes": changes, "notes": dec.notes})
    return weeks


def stats(series: list[float], dates: list[str]) -> dict:
    rets = [series[i] / series[i - 1] - 1 for i in range(1, len(series))]
    m = sum(rets) / len(rets)
    vol = math.sqrt(sum((r - m) ** 2 for r in rets) / (len(rets) - 1)) * math.sqrt(52)
    yrs = (date.fromisoformat(dates[-1]) - date.fromisoformat(dates[0])).days / 365.25
    ann = (series[-1] / series[0]) ** (1 / yrs) - 1
    peak, mdd = series[0], 0.0
    for v in series:
        peak = max(peak, v)
        mdd = min(mdd, v / peak - 1)
    return {"ann": ann, "vol": vol, "mdd": mdd, "yrs": yrs}


def mix_series(prices: Prices, dates: list[str], eq: float) -> list[float]:
    v = [1.0]
    for a, b in zip(dates, dates[1:]):
        r = eq * (prices.close("IWDA", b) / prices.close("IWDA", a) - 1) + (1 - eq) * (prices.close("EUNH", b) / prices.close("EUNH", a) - 1)
        v.append(v[-1] * (1 + r))
    return v


def equal_risk_mix(prices: Prices, dates: list[str], target_vol: float) -> dict:
    lo, hi = 0.0, 1.0
    for _ in range(40):  # bisection on equity weight (vol rises with equity weight here)
        mid = (lo + hi) / 2
        if stats(mix_series(prices, dates, mid), dates)["vol"] < target_vol:
            lo = mid
        else:
            hi = mid
    eq = (lo + hi) / 2
    s = stats(mix_series(prices, dates, eq), dates)
    return {"eq": eq, **s}


def _setup(prices_file: Path | None = None):
    prices = Prices(list(csv.DictReader((prices_file or ROOT / "state" / "prices_long.csv").open())))
    hicp = [(r["month"], float(r["hicp_yoy"])) for r in csv.DictReader((ROOT / "state" / "hicp_long.csv").open())]
    uni = [i for i in yaml.safe_load((ROOT / "universe.yml").read_text())["instruments"] if i.get("status") == "verified"]
    base = yaml.safe_load((ROOT / "policy.yml").read_text())
    base["trend_reference"] = "IWDA"
    base["core"]["equity"], base["core"]["bonds"] = "IWDA", "EUNH"
    for i in uni:  # long-history stand-ins take the core role; the real core funds become satellites-in-waiting
        if i["id"] in ("IWDA", "EUNH", "VWCE", "EUNA"):
            i["sleeve"] = "reference"
    return prices, hicp, uni, base


def _measure(weeks: list[dict], prices: Prices) -> dict:
    out = {}
    for per, sel in (("design 2016-21", [w for w in weeks if w["date"] < SPLIT]), ("test 2022-26", [w for w in weeks if w["date"] >= SPLIT])):
        ds = [w["date"] for w in sel]
        s = stats([w["nav"] for w in sel], ds)
        mix = equal_risk_mix(prices, ds, s["vol"])
        ch = (sel[-1]["changes"] - sel[0]["changes"]) / s["yrs"]
        out[per] = {"ann": round(s["ann"] * 100, 2), "vol": round(s["vol"] * 100, 2), "mdd": round(s["mdd"] * 100, 1),
                    "mix_eq": round(mix["eq"] * 100), "mix_ann": round(mix["ann"] * 100, 2), "mix_mdd": round(mix["mdd"] * 100, 1),
                    "alpha": round((s["ann"] - mix["ann"]) * 100, 2), "changes_per_year": round(ch, 1)}
    return out


MARGIN_DESIGN = """Faster switching: does a lower replacement margin add alpha? (fixed 2026-12-14, before any result)

Question (owner, 2026-12-14): switch satellites faster. Today a newcomer must beat the weakest holding by 25 score
points, which with a top holding near 90-100 means swaps happen almost only on a trend break.
Variants (only the switching rules change; everything else is policy.yml as merged on 2026-12-14):
  M25        current: margin 25, a holding stays while in the top 15
  M20, M15, M10, M5   margin 20 / 15 / 10 / 5, top 15
  M15-top10  margin 15 and a holding stays only while in the top 10 (hold_buffer_rank_multiple 2)
Same method as research.py: one weekly run from 2016-01-06, EUR 100k cash, 0.10% cost per trade, max 2 fund changes a week;
design period 2016-2021, test period 2022-2026; alpha = return minus an IWDA/EUNH mix with the same volatility.
Decision rule: a variant replaces M25 only if its alpha is higher than M25's in BOTH periods and its largest fall is
at most 2 points worse in both. Among those, the one with the highest design-period alpha is chosen; the test period
is reported for every variant, chosen or not. If none qualifies, the margin stays at 25.
Caveat: the universe was chosen in November 2026 and many theme funds exist only since 2018-2021 (hindsight bias).
"""


def margin_study(prices_file: Path | None = None) -> dict:
    prices, hicp, uni, base = _setup(prices_file)
    variants = {"M25": (25, 3), "M20": (20, 3), "M15": (15, 3), "M10": (10, 3), "M5": (5, 3), "M15-top10": (15, 2)}
    dates = wednesdays(date(2016, 1, 6), date.fromisoformat(max(prices.dates["IWDA"])))
    res = {}
    for name, (margin, buf) in variants.items():
        pol = copy.deepcopy(base)
        pol["satellites"]["replacement_margin_pts"] = margin
        pol["satellites"]["hold_buffer_rank_multiple"] = buf
        res[name] = _measure(run(pol, prices, uni, hicp, dates), prices)
        print("RES " + name + " " + json.dumps(res[name]), flush=True)
    b = res["M25"]
    ok = [n for n in res if n != "M25" and all(res[n][p]["alpha"] > b[p]["alpha"] and res[n][p]["mdd"] >= b[p]["mdd"] - 2 for p in b)]
    chosen = max(ok, key=lambda n: res[n]["design 2016-21"]["alpha"]) if ok else "M25"
    out = {"design": MARGIN_DESIGN, "results": res, "qualifying": ok, "chosen": chosen}
    (ROOT / "evidence" / "research_margin_20261214.json").write_text(json.dumps(out, indent=1))
    print("CHOSEN " + chosen)
    return out


BROAD_DESIGN = """Broader universe: do more sectors and regions add alpha? (fixed 2026-12-14, before any price was fetched)

Question (owner, 2026-12-14): why so few funds; broaden with more sectors, themes and regions. Owner chose
"keep margin 25, broaden the universe with a test".
Additions (BROAD_ADD below), chosen as complete sets, not picked on past returns:
  sectors  all MSCI World sectors (Xtrackers, since 2016) except health care (CBUF already covers it), and the
           STOXX Europe 600 supersectors (iShares DE, since 2002) not already held; one satellite per sector
           (world and Europe line share a tag), European health care shares the health-care tag with CBUF
  regions  the country/region trackers verified for weekly-index on 2026-12-14 that ETF EU does not have yet
Variants (rules = policy.yml as merged; margin 25; only the universe changes):
  U0 current universe   U1 + sectors   U2 + regions   U3 + sectors + regions
A candidate enters only if its Xetra/Euronext line quotes in EUR on Yahoo, has more than 300 closes, and either the
reported fund name matches or Yahoo's ISIN search maps the ISIN to that line;
history before a fund existed is simply absent (it is ranked once it has 12 months).
Prices: total return (Yahoo adjusted close) for EVERY instrument in every variant, because many added funds
distribute dividends; so U0 here differs slightly from the price-only margin study.
Same method otherwise: weekly from 2016-01-06, EUR 100k cash, 0.10% cost, max 2 changes a week; design period
2016-2021, test period 2022-2026; alpha = return minus an IWDA/EUNH mix with the same volatility.
Decision rule: a variant replaces U0 only if its alpha is higher than U0's in BOTH periods and its largest fall is
at most 2 points worse in both; among those, the highest design-period alpha is chosen. Every variant's test
result is reported, chosen or not. Funds that fail the check are listed and stay out.
Caveats: the regions list was made in December 2026 (some hindsight); Korea/Taiwan/Brazil carry country risk; regions
overlap the weekly-index report, which the owner can decide on separately.
"""

BROAD_ADD = [
    # MSCI World sectors (Xtrackers 1C, Xetra)
    {"id": "XDW0", "name": "Xtrackers MSCI World Energy UCITS ETF 1C", "isin": "IE00BM67HM91", "segment": "sector_energy", "group": "sector"},
    {"id": "XDWM", "name": "Xtrackers MSCI World Materials UCITS ETF 1C", "isin": "IE00BM67HS53", "segment": "sector_materials", "group": "sector"},
    {"id": "XDWI", "name": "Xtrackers MSCI World Industrials UCITS ETF 1C", "isin": "IE00BM67HV82", "segment": "sector_industrials", "group": "sector"},
    {"id": "XDWC", "name": "Xtrackers MSCI World Consumer Discretionary UCITS ETF 1C", "isin": "IE00BM67HP23", "segment": "sector_discretionary", "group": "sector"},
    {"id": "XDWS", "name": "Xtrackers MSCI World Consumer Staples UCITS ETF 1C", "isin": "IE00BM67HN09", "segment": "sector_staples", "group": "sector"},
    {"id": "XDWF", "name": "Xtrackers MSCI World Financials UCITS ETF 1C", "isin": "IE00BM67HL84", "segment": "sector_financials", "group": "sector"},
    {"id": "XDWT", "name": "Xtrackers MSCI World Information Technology UCITS ETF 1C", "isin": "IE00BM67HT60", "segment": "sector_technology", "group": "sector"},
    {"id": "XWTS", "name": "Xtrackers MSCI World Communication Services UCITS ETF 1C", "isin": "IE00BM67HR47", "segment": "sector_communication", "group": "sector"},
    {"id": "XDWU", "name": "Xtrackers MSCI World Utilities UCITS ETF 1C", "isin": "IE00BM67HQ30", "segment": "sector_utilities", "group": "sector"},
    # STOXX Europe 600 supersectors (iShares DE, Xetra)
    {"id": "EXH1", "name": "iShares STOXX Europe 600 Oil & Gas UCITS ETF (DE)", "isin": "DE000A0H08M3", "segment": "sector_energy", "group": "sector"},
    {"id": "EXV6", "name": "iShares STOXX Europe 600 Basic Resources UCITS ETF (DE)", "isin": "DE000A0F5UK5", "segment": "sector_materials", "group": "sector"},
    {"id": "EXH4", "name": "iShares STOXX Europe 600 Industrial Goods & Services UCITS ETF (DE)", "isin": "DE000A0H08J9", "segment": "sector_industrials", "group": "sector"},
    {"id": "EXV8", "name": "iShares STOXX Europe 600 Construction & Materials UCITS ETF (DE)", "isin": "DE000A0H08F7", "segment": "sector_construction", "group": "sector"},
    {"id": "EXV5", "name": "iShares STOXX Europe 600 Automobiles & Parts UCITS ETF (DE)", "isin": "DE000A0Q4R28", "segment": "sector_discretionary", "group": "sector"},
    {"id": "EXV9", "name": "iShares STOXX Europe 600 Travel & Leisure UCITS ETF (DE)", "isin": "DE000A0H08S0", "segment": "sector_travel", "group": "sector"},
    {"id": "EXH3", "name": "iShares STOXX Europe 600 Food & Beverage UCITS ETF (DE)", "isin": "DE000A0H08H3", "segment": "sector_staples", "group": "sector"},
    {"id": "EXH5", "name": "iShares STOXX Europe 600 Insurance UCITS ETF (DE)", "isin": "DE000A0H08K7", "segment": "sector_insurance", "group": "sector"},
    {"id": "EXV3", "name": "iShares STOXX Europe 600 Technology UCITS ETF (DE)", "isin": "DE000A0H08Q4", "segment": "sector_technology", "group": "sector"},
    {"id": "EXV2", "name": "iShares STOXX Europe 600 Telecommunications UCITS ETF (DE)", "isin": "DE000A0H08R2", "segment": "sector_communication", "group": "sector"},
    {"id": "EXH9", "name": "iShares STOXX Europe 600 Utilities UCITS ETF (DE)", "isin": "DE000A0Q4R02", "segment": "sector_utilities", "group": "sector"},
    {"id": "EXV4", "name": "iShares STOXX Europe 600 Health Care UCITS ETF (DE)", "isin": "DE000A0Q4R36", "theme": "healthcare", "group": "sector"},
    # Countries / regions (verified for weekly-index, 2026-12-14)
    {"id": "ZPRR", "name": "SPDR Russell 2000 US Small Cap UCITS ETF", "isin": "IE00BJ38QD84", "region": "us_small", "group": "region"},
    {"id": "XDEW", "name": "Xtrackers S&P 500 Equal Weight UCITS ETF 1C", "isin": "IE00BLNMYC90", "region": "us_equal_weight", "group": "region"},
    {"id": "SXRT", "name": "iShares Core EURO STOXX 50 UCITS ETF Acc", "isin": "IE00B53L3W79", "region": "eurozone", "group": "region"},
    {"id": "EXS1", "name": "iShares Core DAX UCITS ETF (DE)", "isin": "DE0005933931", "region": "germany", "group": "region"},
    {"id": "IAEX", "name": "iShares AEX UCITS ETF", "isin": "IE00B0M62Y33", "region": "netherlands", "group": "region", "exchange": "Euronext Amsterdam"},
    {"id": "XSMI", "name": "Xtrackers Switzerland UCITS ETF 1D", "isin": "LU0274221281", "region": "switzerland", "group": "region"},
    {"id": "XDUK", "name": "Xtrackers FTSE 100 UCITS ETF 1C", "isin": "LU0838780707", "region": "uk", "group": "region"},
    {"id": "SXR1", "name": "iShares Core MSCI Pacific ex Japan UCITS ETF", "isin": "IE00B52MJY50", "region": "pacific_ex_japan", "group": "region"},
    {"id": "DBX5", "name": "Xtrackers MSCI Taiwan UCITS ETF 1C", "isin": "LU0292109187", "region": "taiwan", "group": "region"},
    {"id": "DBX8", "name": "Xtrackers MSCI Korea UCITS ETF 1C", "isin": "LU0292100046", "region": "korea", "group": "region"},
    {"id": "IQQB", "name": "iShares MSCI Brazil UCITS ETF (Dist)", "isin": "IE00B0M63516", "region": "brazil", "group": "region"},
]


def _broad_inst(c: dict) -> dict:
    inst = {k: v for k, v in c.items() if k != "group"}
    inst.setdefault("exchange", "Xetra")
    return {**inst, "currency": "EUR", "asset_class": "equity", "sleeve": "satellite", "status": "verified"}


def _yahoo_adjusted(sym: str, start: date, end: date) -> dict:
    """Daily adjusted closes (total return) plus meta for one Yahoo symbol."""
    from datetime import datetime, timezone
    from v2 import sources as S
    p1 = int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp())
    p2 = int(datetime(end.year, end.month, end.day, 23, 59, tzinfo=timezone.utc).timestamp())
    out = {"symbol": sym, "closes": {}, "adjusted": False, "error": None}
    for host in ("query1", "query2"):
        try:
            r = S._get(f"https://{host}.finance.yahoo.com/v8/finance/chart/{sym}", period1=p1, period2=p2, interval="1d", events="div,split")
            if r.status_code != 200:
                out["error"] = f"http_{r.status_code}"
                continue
            c = ((r.json().get("chart") or {}).get("result") or [None])[0]
            if not c:
                out["error"] = "no_result"
                continue
            meta = c.get("meta") or {}
            out.update(currency=meta.get("currency"), name=meta.get("longName") or meta.get("shortName"), error=None)
            ind = c.get("indicators") or {}
            adj = ((ind.get("adjclose") or [{}])[0] or {}).get("adjclose")
            raw = ((ind.get("quote") or [{}])[0] or {}).get("close") or []
            vals, out["adjusted"] = (adj, True) if adj else (raw, False)
            off = int(meta.get("gmtoffset") or 0)
            for t, v in zip(c.get("timestamp") or [], vals):
                if v is not None:
                    out["closes"][datetime.fromtimestamp(t + off, tz=timezone.utc).date().isoformat()] = float(v)
            return out
        except Exception as exc:  # network / parse
            out["error"] = type(exc).__name__
    return out


def broad_fetch() -> None:
    """GitHub-only (Yahoo is not reachable from the dev container): check the candidates, fetch total-return
    history for the current universe and the candidates, write v2/state/prices_broad.csv + probe evidence."""
    from v2 import sources as S
    from v2.probe import name_match
    end, start = date.today(), date(2014, 10, 1)
    cur = [i for i in yaml.safe_load((ROOT / "universe.yml").read_text())["instruments"] if i.get("status") == "verified"]
    rows, probe = [], []
    for inst in cur + [_broad_inst(c) for c in BROAD_ADD]:
        is_cand = inst["id"] in {c["id"] for c in BROAD_ADD}
        r = _yahoo_adjusted(S.symbol_for("yahoo", inst["id"], inst["exchange"]), start, end)
        rec = {"id": inst["id"], "candidate": is_cand, "symbol": r["symbol"], "currency": r.get("currency"), "yahoo_name": r.get("name"),
               "adjusted": r["adjusted"], "closes": len(r["closes"]), "first": min(r["closes"]) if r["closes"] else None,
               "last": max(r["closes"]) if r["closes"] else None, "error": r["error"]}
        if is_cand:
            isin_syms = [q["symbol"] for q in S.yahoo_isin_symbols(inst["isin"])]
            rec["isin_maps_to_symbol"] = r["symbol"] in isin_syms
            rec["name_match"] = bool(r.get("name")) and name_match(inst["name"], r["name"])
            rec["passed"] = r.get("currency") == "EUR" and (rec["name_match"] or rec["isin_maps_to_symbol"]) and len(r["closes"]) > 300
        if r.get("currency") == "EUR":
            rows += [{"date": d, "id": inst["id"], "close": round(v, 4)} for d, v in sorted(r["closes"].items())]
        probe.append(rec)
        print("PROBE " + json.dumps(rec), flush=True)
        S.pause(0.5)
    with (ROOT / "state" / "prices_broad.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["date", "id", "close"])
        w.writeheader()
        w.writerows(sorted(rows, key=lambda x: (x["date"], x["id"])))
    (ROOT / "evidence" / "probe_broad_20261214.json").write_text(json.dumps(probe, indent=1))


def broad_study(prices_file: Path) -> dict:
    prices, hicp, uni, base = _setup(prices_file)
    probe = {r["id"]: r for r in json.loads((ROOT / "evidence" / "probe_broad_20261214.json").read_text())}
    ok = [c for c in BROAD_ADD if (probe.get(c["id"]) or {}).get("passed")]
    add = {g: [_broad_inst(c) for c in ok if c["group"] == g] for g in ("sector", "region")}
    variants = {"U0 current": [], "U1 +sectors": add["sector"], "U2 +regions": add["region"], "U3 +sectors+regions": add["sector"] + add["region"]}
    dates = wednesdays(date(2016, 1, 6), date.fromisoformat(max(prices.dates["IWDA"])))
    res = {}
    for name, extra in variants.items():
        res[name] = _measure(run(copy.deepcopy(base), prices, uni + extra, hicp, dates), prices)
        print("RES " + name + " " + json.dumps(res[name]), flush=True)
    b = res["U0 current"]
    good = [n for n in res if n != "U0 current" and all(res[n][p]["alpha"] > b[p]["alpha"] and res[n][p]["mdd"] >= b[p]["mdd"] - 2 for p in b)]
    chosen = max(good, key=lambda n: res[n]["design 2016-21"]["alpha"]) if good else "U0 current"
    out = {"design": BROAD_DESIGN, "added": [c["id"] for c in ok], "failed_check": [c["id"] for c in BROAD_ADD if c not in ok],
           "results": res, "qualifying": good, "chosen": chosen}
    (ROOT / "evidence" / "research_broaden_20261214.json").write_text(json.dumps(out, indent=1))
    print("CHOSEN " + chosen)
    return out


def main() -> None:
    prices, hicp, uni, base = _setup()
    v = {
        "base": {},
        "V1 vol-target": {"core.vol_target": {"target_vol": 0.15, "min_share": 0.30, "max_share": 1.00}},
        "V2 skip-month": {"scoring.skip_days": 21},
        "V3 inflation": {"inflation_regime": {"threshold": 3.0, "alt_bonds": "IBGS"}},
        "V4 theme filter": {"satellites.theme_must_beat_reference": True},
    }
    v["ALL"] = {k: val for d in list(v.values())[1:] for k, val in d.items()}
    dates = wednesdays(date(2016, 1, 6), date.today())
    results = {}
    for name, changes in v.items():
        pol = copy.deepcopy(base)
        for k, val in changes.items():
            node = pol
            parts = k.split(".")
            for part in parts[:-1]:
                node = node[part]
            node[parts[-1]] = val
        weeks = run(pol, prices, uni, hicp, dates)
        out = {}
        for per, sel in (("design 2016-21", [w for w in weeks if w["date"] < SPLIT]), ("test 2022-26", [w for w in weeks if w["date"] >= SPLIT])):
            ds = [w["date"] for w in sel]
            s = stats([w["nav"] for w in sel], ds)
            mix = equal_risk_mix(prices, ds, s["vol"])
            ch = (sel[-1]["changes"] - sel[0]["changes"]) / s["yrs"]
            out[per] = {"ann": round(s["ann"] * 100, 2), "vol": round(s["vol"] * 100, 2), "mdd": round(s["mdd"] * 100, 1),
                        "mix_eq": round(mix["eq"] * 100), "mix_ann": round(mix["ann"] * 100, 2), "mix_mdd": round(mix["mdd"] * 100, 1),
                        "alpha": round((s["ann"] - mix["ann"]) * 100, 2), "changes_per_year": round(ch, 1)}
        results[name] = out
        print("RES " + name + " " + json.dumps(out), flush=True)
    (ROOT / "evidence" / "research_alpha_20261115.json").write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    import sys
    if sys.argv[1:2] == ["margin"]:
        margin_study(Path(sys.argv[2]) if len(sys.argv) > 2 else None)
    elif sys.argv[1:2] == ["broaden_fetch"]:
        broad_fetch()
    elif sys.argv[1:2] == ["broaden"]:
        broad_study(Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "state" / "prices_broad.csv")
    else:
        main()
