"""Acceptance: does the product meet OUTCOME.md? Offline, deterministic, a few minutes.

Each check names the concrete failure it prevents. Run: python -m v2.acceptance
"""
from __future__ import annotations

import contextlib
import csv
import io
import json
import tempfile
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent
REPO = ROOT.parent
failures: list[str] = []


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what)
    if not ok:
        failures.append(what)


def history_reconciles() -> None:
    """Prevents: a report whose portfolio value does not equal its holdings plus cash."""
    hist = list(csv.DictReader((ROOT / "state" / "history.csv").open()))
    vals = defaultdict(float)
    for v in csv.DictReader((ROOT / "state" / "valuations.csv").open()):
        vals[v["date"]] += round(float(v["shares"]) * float(v["close"]), 2)
    bad = [h["date"] for h in hist if abs(float(h["cash_eur"]) + vals[h["date"]] - float(h["nav_eur"])) > 0.02]
    check(not bad, f"every saved week reconciles to the cent ({len(hist)} weeks){' — off: ' + ', '.join(bad) if bad else ''}")


def report_renders() -> None:
    """Prevents: a broken, too long or internally-worded report; invented numbers in the text."""
    from v2 import narrate as N
    from v2 import render as R
    from v2.facts import build
    d = json.loads((ROOT / "state" / "portfolio.json").read_text())["as_of"]
    facts = full_macro(build(d, with_macro=False))
    full_theses(facts)  # an open thesis list at its fullest is the normal state once the pilot runs
    commentary = N.narrate(facts)  # fallback text without a key; raises if it fails the number check
    check(commentary["source"]["nl"] in ("fallback",) or commentary["source"]["nl"].startswith("ai:"), "commentary produced (NL)")
    over = [p for lang in ("nl", "en") for p in N.length_problems(commentary[lang])]
    check(not over, f"commentary within the length budget the page test assumes{' — ' + '; '.join(over) if over else ''}")
    with tempfile.TemporaryDirectory() as tmp:
        res = R.render(facts, commentary, Path(tmp))
    for lang, r in res.items():
        check(r["pages"] <= 4 and not r["problems"], f"report {lang.upper()} ≤ 4 pages, no layout problems ({r['pages']} pages{'; ' + '; '.join(r['problems']) if r['problems'] else ''})")
    wf, wc = worst_week(facts, commentary)
    with tempfile.TemporaryDirectory() as tmp:
        res = R.render(wf, wc, Path(tmp))
    for lang, r in res.items():
        # A normal week must stay at 4 pages (above); the busiest week may use a fifth (render allows 3–5). Owner decision 2026-12-14.
        check(r["pages"] <= 5 and not r["problems"], f"busiest plausible week, report {lang.upper()} ≤ 5 pages ({r['pages']} pages{'; ' + '; '.join(r['problems']) if r['problems'] else ''})")


def worst_week(facts: dict, commentary: dict) -> tuple[dict, dict]:
    """The busiest week the rules allow, on top of the current state.

    Prevents: a quiet week passing the page test while a busy one breaks it (weekly-etf US, 26-11-2026).
    Sizes: 10 trades (2 fund changes = 4 trades, plus a resize of every other holding), 5 deferred
    changes, a full radar, and commentary at the longest length narrate accepts (narrate.LIMITS).
    """
    import copy
    from v2.narrate import LIMITS
    f, c = copy.deepcopy(facts), copy.deepcopy(commentary)
    pos = f["positions"] or [{"id": "VWCE", "name": "Vanguard FTSE All-World UCITS ETF Acc"}]
    f["trades"] = [{"side": "sell" if k % 2 else "buy", "id": pos[k % len(pos)]["id"], "name": pos[k % len(pos)]["name"], "amount_eur": 12345,
                    "kind": "resize", "why": "resize", "detail": "resize"} for k in range(10)]
    f["deferred"] = [{"id": pos[k % len(pos)]["id"], "name": pos[k % len(pos)]["name"], "kind": "exit" if k % 2 else "entry"} for k in range(5)]
    busiest_radar(f)
    full_theses(f)
    filler = ("De portefeuille daalde deze week licht terwijl de benchmark steeg, vooral door de zwakke satellieten in "
              "halfgeleiders en grondstoffen; de kern van aandelen en obligaties hield goed stand.").split()
    words = lambda n: " ".join((filler * 5)[:n])  # natural Dutch text at exactly the longest length narrate accepts
    for lang in ("en", "nl"):
        s = c[lang]
        s["headline"] = words(LIMITS["headline"])
        for k in ("what_happened", "why", "what_we_do", "markets"):
            s[k] = words(LIMITS[k])
        s["watch"] = [words(LIMITS["watch_item"])] * LIMITS["watch_items"]
        s["trades"] = [{"id": tr["id"], "text": words(LIMITS["trade"])} for tr in f["trades"]]
    return f, c


def full_macro(facts: dict) -> dict:
    """The offline check has no macro data; the live report has a row per series. Fill them so the page count is honest."""
    from v2 import macro as M
    facts["macro"] = {sid: {"label_en": en, "label_nl": nl, "unit": unit, "source": src, "series": key, "available": True, "stale": False,
                            "date": facts["report_date"], "value": 3.1234, "value_1m_ago": 3.0123, "value_1y_ago": 2.9012, "value_3m_ago": 3.0}
                      for sid, (src, key, en, nl, unit, _age) in M.SERIES.items()}
    return facts


def themes_fit() -> None:
    """Prevents: a theme thesis (owner text) too long for the page budget the busiest-week test assumes."""
    from v2 import radar as RD
    cfg = RD.config()
    n, lim = len(cfg["themes"]), cfg["parameters"]
    long = [t["name_en"] for t in cfg["themes"] if max(len(t["thesis_en"].split()), len(t["thesis_nl"].split())) > lim["thesis_max_words"]]
    check(n <= lim["max_themes"] and not long, f"≤ {lim['max_themes']} themes, thesis ≤ {lim['thesis_max_words']} words ({n} themes{'; too long: ' + ', '.join(long) if long else ''})")


def busiest_radar(f: dict) -> None:
    """Radar at its fullest: 5 rows each missing several conditions, every theme with a long thesis."""
    from v2 import radar as RD
    cfg = RD.config()
    rd = f["radar"]
    base = (rd["items"] or [{"id": "SPY", "name": "SPDR S&P 500 ETF Trust", "rank": 6, "rank_before": 9, "score": 80, "score_before": 70,
                             "return_12m_pct": 12.3, "trend": "up", "stage": "watch", "missing": []}])
    rd["items"] = [dict(base[k % len(base)], stage="watch", missing=["top_two_weeks", "beats_reference", "improving"]) for k in range(cfg["parameters"]["show"])]
    long = " ".join(("Datacenters, elektrificatie en terughalen van productie vragen grote investeringen in het stroomnet voor jaren".split() * 2)[: cfg["parameters"]["thesis_max_words"]])
    rd["themes"] = [dict(name_en="Power grid and electrification", name_nl="Stroomnet en elektrificatie", thesis_en=long, thesis_nl=long, approved=False,
                         review_due=True, best=base[0]["id"], held=True, rank=12, trend="up", return_12m_pct=12.3, status="partly", funds=[base[0]["id"]], as_of="2026-01-01")
                    for _ in range(cfg["parameters"]["max_themes"])]

def full_theses(f: dict) -> None:
    """Thesis section at its fullest: max_open theses with titles at the longest length thesis.py accepts."""
    from v2 import thesis as TH
    p = TH.config()["parameters"]
    long = " ".join(("Hogere defensie-uitgaven in Europa geven Europese defensiebedrijven jarenlang meer orders en betere marges".split() * 2)[: p["card_max_words"]])
    f["theses"] = {"available": True, "source": "none", "problems": [], "regime": {"key": "growth_up_inflation_up", "label_en": "Reflation", "label_nl": "Reflatie"},
                   "open": [{"id": f"T{k:03d}", "fund": "DFEN", "title_en": long, "title_nl": long, "probability_pct": 62, "horizon": "3m",
                             "stage": "active" if k % 2 else "idea", "created": f["report_date"], "review": f["report_date"]} for k in range(p["max_open"])],
                   "new_this_week": 2, "score": {"closed": 123, "hits": 67, "brier": 0.231, "evaluation_start": "2026-12-16", "review_after_weeks": 26, "min_closed": 30},
                   "shadow": {"since": "2026-12-16", "shadow_pct": -12.34, "radar_pct": 12.34, "vwce_pct": -12.34, "n_active": 5},
                   "brier_parts": {"brier_analyst": 0.251, "brier_redteam": 0.249, "brier_record": 0.248, "brier": 0.247, "brier_naive": 0.2475}, "mean_excess_pts": -1.23,
                   "blind": {"weeks_logged": 52, "mean_spread": 0.04, "this_week": [{"fund": f"F{k:02d}", "probability": 0.62 - k * 0.003, "spread": 0.05} for k in range(64)],
                             "horizons": {h: {"weeks": w, "closed_weeks": 48, "claude_coef_pts": -0.123, "claude_t": -12.3, "ic": {"claude": -0.12, "momentum": 0.08, "record": -0.01}}
                                          for h, w in (("primary", 4), ("secondary", 13))}}}
    f["theses"]["open"][-1]["stage"] = "no_room"


def thesis_rules() -> None:
    """Prevents: an ungrounded thesis (unknown source, fund outside the universe, no causal chain) reaching the report or the log."""
    from v2 import thesis as TH
    cfg = TH.config()
    ev = cfg.get("evaluation") or {}
    check(all(ev.get(k) for k in ("start", "review_after_weeks", "min_closed", "success_if")), "thesis pilot has its evaluation fixed in advance (thesis.yml)")
    good = {"title": "Hogere defensie-uitgaven helpen Europese defensiebedrijven", "fund": "DFEN", "horizon": "3m", "probability": 0.6, "trigger": "NATO budgets",
            "evidence": ["N01", "D02"], "chain": [{"step": "a", "mechanism": "b"}, {"step": "c", "mechanism": "d"}], "priced_in": "partly", "falsified_if": ["x"], "counter": "y"}
    ids, funds, held, allowed = {"N01", "D02"}, {"DFEN", "L0CK"}, {"L0CK"}, {5.0, 7.3, 14.0}
    good = dict(good, priced_in="Rank 14, up 7.3% over three months; as in 2022 budgets rose.")
    bad = [dict(good, evidence=["N99"]), dict(good, fund="SPY"), dict(good, chain=good["chain"][:1]), dict(good, probability=0.99),
           dict(good, title="Stijgt 20% in 3 maanden"), dict(good, fund="L0CK"), dict(good, priced_in="Defence stocks rose 41% last year.")]
    v = lambda c: TH.validate(c, ids, funds, cfg, held=held, allowed=allowed)
    check(not v(good) and all(v(b) for b in bad),
          "thesis check accepts a grounded card and rejects unknown sources, funds outside the universe, held funds, a missing chain, overconfidence, numbers in titles and numbers not in the inputs")


def thesis_pilot3() -> None:
    """Prevents: the review's findings coming back (anchored prompts, a red team that sees the analyst's number, a blind
    score that sees prices, a model fallback, no-room mixed with rejected) and an evaluation that cannot find a real signal."""
    import random
    from v2 import thesis as TH
    from v2.engine import Prices, scan
    from v2.facts import build
    cfg = TH.config()
    check("0.55-0.65" not in TH.PROPOSE and "expected range" in TH.PROPOSE and "not shown the analyst's probability" in TH.REVIEW,
          "no anchors in the prompts: no expected probability range, the red team is told it does not see the analyst's number")
    check(cfg["parameters"].get("fallback_model") in (None, "") and cfg.get("pilot") == 3 and (cfg.get("second_voice") or {}).get("enabled") is False,
          "pilot 3: no model fallback; second model present but off (owner 2026-12-14)")
    rec = TH.combine_reviews([{"verdict": "keep", "probability": 0.6, "support": {"N01": "yes"}}, {"verdict": "drop", "probability": 0.5, "support": {"N01": "no"}},
                              {"verdict": "keep", "probability": 0.56, "support": {"N01": "no"}}], {"N01"})
    data_only = TH.combine_reviews([{"verdict": "keep", "probability": 0.6, "support": {"N01": "yes", "D09": "no"}}] * 3, {"N01"}, {"N01", "D09"})
    tie = TH.combine_reviews([{"verdict": "keep", "probability": 0.6}, {"verdict": "drop", "probability": 0.5}], set())
    check(rec["probability"] == 0.56 and rec["verdict"] == "keep" and rec["unsupported"] and rec["spread"] > 0.04 and tie["verdict"] == "drop" and not data_only["unsupported"],
          "red-team runs combine to the median, a majority verdict (tie = drop), a spread, and a majority source check on cited news (not data)")

    # A full weekly step offline, with Claude replaced by a stub that records what it was shown.
    rows = list(csv.DictReader((ROOT / "state" / "prices.csv").open()))
    prices = Prices(rows)
    uni_all = yaml.safe_load((ROOT / "universe.yml").read_text())["instruments"]
    uni = [i for i in uni_all if i.get("status") == "verified"]
    pol = yaml.safe_load((ROOT / "policy.yml").read_text())
    d = json.loads((ROOT / "state" / "portfolio.json").read_text())["as_of"]
    sc = scan(prices, uni, pol, d)
    facts = build(d, with_macro=False)
    pool = [r["id"] for r in sc["ranked"] + TH.radar_pool(sc) if r["id"] not in {x["id"] for x in facts["positions"]}]
    seen: dict[str, list] = {"blind": [], "review": [], "propose": 0}

    def stub(system, payload, c):
        if system.startswith("You score funds"):
            seen["blind"].append(payload)
            return {"scores": [{"fund": f["fund"], "probability": 0.5 + 0.01 * (k % 7)} for k, f in enumerate(payload["funds"])]}, "stub"
        if system.startswith("You are the red team"):
            seen["review"].append(payload["review"])
            return {"reviews": [{"key": x["key"], "verdict": "keep", "probability": 0.62, "counter": "c", "evidence": ["D01"], "support": {},
                                 "title_en": "European defence orders keep rising", "title_nl": "Europese defensieorders blijven stijgen"} for x in payload["review"]]}, "stub"
        seen["propose"] += 1
        base = {"horizon": "3m", "probability": 0.6, "trigger": "t", "evidence": ["D01"], "chain": [{"step": "a", "mechanism": "b"}, {"step": "c", "mechanism": "d"}],
                "priced_in": "partly", "falsified_if": ["x"], "counter": "y", "title": "Orders keep rising"}
        return {"theses": [dict(base, fund=pool[(seen["propose"] - 1) * 2 + j]) for j in range(2)]}, "stub"

    old = (TH.call_claude, TH.fetch_news)
    TH.call_claude, TH.fetch_news = stub, (lambda cfg, d: [])
    try:
        with tempfile.TemporaryDirectory() as tmp:
            sec = TH.run(d, facts, prices, sc, {i["id"]: i for i in uni_all}, Path(tmp), use_claude=True)
            blind_rows = list(csv.DictReader((Path(tmp) / "blind_scores.csv").open()))
            th = json.loads((Path(tmp) / "theses.json").read_text())["theses"]
    finally:
        TH.call_claude, TH.fetch_news = old
    bp = seen["blind"][0] if seen["blind"] else {}
    leak = {k for f in bp.get("funds", []) for k in f} - {"fund", "name", "tag"}
    check(len(seen["blind"]) == cfg["blind"]["runs"] and not leak and not any("return_3m_pct" in x for x in bp.get("macro", []))
          and len(blind_rows) >= len(bp.get("funds", [])) > 30,
          f"blind score: {cfg['blind']['runs']} runs, every fund scored, no prices, returns, ranks or trends in its input ({len(blind_rows)} funds)")
    rv = [x for run in seen["review"] for x in run]
    check(len(seen["review"]) == cfg["parameters"]["review_runs"] and rv and not any(k in x for x in rv for k in ("probability", "mean_probability", "record", "base_rate")),
          f"red team runs {cfg['parameters']['review_runs']} times and never sees the analyst's probability or the record")
    st = {t["status"] for t in th}
    ok_parts = all(t.get("probability_redteam") == 0.62 and t.get("record_shrunk") is not None and t.get("redteam_runs") for t in th)
    blend = all(abs(t["probability"] - round(0.5 * ((t["probability_proposed"] + 0.62) / 2) + 0.5 * t["record_shrunk"], 3)) < 0.002 for t in th)
    check({"idea", "no_room"} <= st | {"idea"} and "no_room" in st and ok_parts and blend and sec.get("blind", {}).get("weeks_logged") == 1,
          f"passed theses beyond the weekly room are 'no room', not 'rejected'; final chance = fixed blend of analyst, red team and shrunk record ({sorted(st)})")
    r = TH.record(prices, "DFEN", 26, d, cfg)
    check(r["raw"] is None or abs(r["shrunk"] - 0.5) < abs(r["raw"] - 0.5), f"recent record is shrunk to 50% by its effective sample (DFEN 6m: {r})")

    # The evaluation finds a planted signal and does not invent one.
    class P:
        def __init__(self, px):
            self.px = px
        def close(self, i, day, max_stale_days=5):
            return self.px.get((i, day))
    def world(signal: float, seed: int):
        rnd, px, out = random.Random(seed), {}, []
        start = date(2026, 1, 7)
        funds = [f"F{k:02d}" for k in range(40)]
        days = [(start + timedelta(weeks=w)).isoformat() for w in range(34)]
        level = {f: 100.0 for f in funds + ["VWCE"]}
        score = {}
        for w, day in enumerate(days):
            for f in funds + ["VWCE"]:
                px[(f, day)] = level[f]
            if w < 30:
                for f in funds:
                    score[(f, day)] = rnd.random()
                    out.append({"date": day, "fund": f, "model": "x", "probability": round(0.4 + 0.2 * score[(f, day)], 3), "spread": 0.01, "runs": "", "second": "",
                                "return_12m_pct": round(rnd.gauss(0, 10), 1), "trend_up": 1, "record_raw": "", "record_shrunk": "",
                                "beta": round(rnd.uniform(0.2, 1.4), 2)})
            for f in funds:  # next week's return: a little of the scores of the last 4 weeks plus noise
                drift = sum(score.get((f, days[w - j]), 0.5) - 0.5 for j in range(4) if w - j >= 0) / 4
                level[f] *= 1 + signal * drift / 4 + rnd.gauss(0, 0.02)
            level["VWCE"] *= 1 + rnd.gauss(0, 0.01)
        return P(px), out, days[-1]
    res = {}
    for name, sig in (("signal", 0.4), ("null", 0.0)):
        px, out, last = world(sig, 7)
        with tempfile.TemporaryDirectory() as tmp:
            TH._append(Path(tmp) / "blind_scores.csv", TH.BLIND_FIELDS, out)
            res[name] = TH.evaluate_blind(Path(tmp), px, cfg, last)["horizons"]["primary"]
    s, n = res["signal"], res["null"]
    check(s["closed_weeks"] >= 25 and s["claude_coef_pts"] > 0 and (s["claude_t"] or 0) >= 2 and abs(n["claude_t"] or 0) < 2,
          f"blind evaluation finds a planted signal (t {s['claude_t']}) and none in pure noise (t {n['claude_t']})")


def thesis_cards_render() -> None:
    """Prevents: a weekly run whose reasoning attachment fails to build (it is mailed with the report)."""
    from v2 import render as R
    from v2.facts import build
    d = json.loads((ROOT / "state" / "portfolio.json").read_text())["as_of"]
    f = build(d, with_macro=False)
    full_theses(f)
    card = {"id": "T001", "status": "active", "fund": "DFEN", "horizon": "3m", "probability": 0.58, "probability_proposed": 0.6, "agreement": 2, "base_rate": 0.48,
            "lens": "geopolitics", "title_en": "Defence", "title_nl": "Defensie", "trigger": "N01 & <b>", "chain": [{"step": "a", "mechanism": "b", "precedent": "2022"}] * 3,
            "priced_in": "partly", "falsified_if": ["x", "y"], "counter": "z",
            "sources": [{"nid": "N01", "title": "<script>x</script>", "source": "s", "date": d}], "created": d, "history": [[d, 0.6], [d, 0.58]]}
    card.update(probability_redteam=0.55, redteam_runs=[0.5, 0.55, 0.6], record_raw=0.72, record_shrunk=0.584, why_not="red team: drop",
                support={"N01": "yes", "N02": "no"})
    f["theses"]["cards"] = [card, dict(card, status="rejected"), dict(card, status="no_room", why_not="")] * 2
    with tempfile.TemporaryDirectory() as tmp:
        res = R.render_cards(f, Path(tmp))
        ok = set(res) == {"en"} and all(p.exists() and p.stat().st_size > 1000 for p in res.values())
        html_ok = "<script>" not in Path(tmp).joinpath("x").as_posix()
    check(ok and html_ok, "thesis reasoning attachment renders (English)")


def rules_hold() -> None:
    """Prevents: a rule change that silently breaks the agreed limits."""
    from v2 import simulate as sim
    from v2.engine import Prices
    pol = yaml.safe_load((ROOT / "policy.yml").read_text())
    uni = [i for i in yaml.safe_load((ROOT / "universe.yml").read_text())["instruments"] if i.get("status") == "verified"]
    prices = Prices(list(csv.DictReader((ROOT / "state" / "prices.csv").open())))
    port = json.loads((ROOT / "state" / "portfolio.json").read_text())
    hold = {"L0CK": 934, "DFEN": 207, "VWCE": 151, "EUNA": 1526, "SXR8": 10, "IQQQ": 149}
    last = date.fromisoformat(port["as_of"])
    with contextlib.redirect_stdout(io.StringIO()), tempfile.TemporaryDirectory() as tmp:
        sim.ROOT = Path(tmp)
        s = sim.run("acceptance", hold, 28101.01, "2026-08-14", sim.wednesdays(date(2026, 8, 19), last), prices, uni, pol)
        sim.ROOT = ROOT
    rc = s["rule_checks"]
    check(rc["max_changes_in_a_week"] <= pol["turnover"]["max_instrument_changes_per_week"] + 1,
          f"at most {pol['turnover']['max_instrument_changes_per_week']} fund changes a week (+1 for a bond-core switch): max {rc['max_changes_in_a_week']}")
    check(rc["max_satellite_weight_pct"] <= pol["satellites"]["max_weight_each"] * 100 + 0.5, f"satellite weight ≤ {pol['satellites']['max_weight_each']:.0%}: max {rc['max_satellite_weight_pct']}%")
    check(rc["max_satellites_held"] <= pol["satellites"]["count"]["risk_on"] + 1, f"satellites held ≤ {pol['satellites']['count']['risk_on']} (+1 in transition): max {rc['max_satellites_held']}")


def radar_pool_apart() -> None:
    """Prevents: radar-only funds (sleeve "radar") slipping into the momentum rules, or dropping out of the thesis pool."""
    from v2 import thesis as TH
    from v2.engine import Prices, decide, scan
    pol = yaml.safe_load((ROOT / "policy.yml").read_text())
    uni = [i for i in yaml.safe_load((ROOT / "universe.yml").read_text())["instruments"] if i.get("status") == "verified"]
    rows = list(csv.DictReader((ROOT / "state" / "prices.csv").open()))
    d = max(r["date"] for r in rows if r["id"] == "VWCE")
    sc0 = scan(Prices(rows), uni, pol, d)
    top = sc0["ranked"][0]["id"]  # a radar-only twin of this week's best fund must still never be ranked or bought
    twin = dict(next(i for i in uni if i["id"] == top), id="RADARTWIN", sleeve="radar")
    for k in ("theme", "segment", "region", "factor"):
        twin.pop(k, None)
    prices = Prices(rows + [dict(r, id="RADARTWIN") for r in rows if r["id"] == top])
    sc = scan(prices, uni + [twin], pol, d)
    dec = decide(d, {}, 100000.0, prices, uni + [twin], pol, sc)
    n_radar = sum(i["sleeve"] == "radar" for i in uni)
    check("RADARTWIN" not in {r["id"] for r in sc["ranked"]} and "RADARTWIN" not in dec.targets
          and "RADARTWIN" in {r["id"] for r in TH.radar_pool(sc)} and n_radar > 0,
          f"radar-only funds ({n_radar}) are in the thesis pool but never ranked or bought by the momentum rules")


def fresh_state() -> None:
    """Prevents: a report built on a portfolio that stopped being updated (the old 'frozen since August' failure)."""
    port = json.loads((ROOT / "state" / "portfolio.json").read_text())
    age = (date.today() - date.fromisoformat(port["as_of"])).days
    check(age <= 15, f"saved portfolio is at most 15 days old ({age} days)")


def size_budget() -> None:
    """Prevents: the document and workflow growth that buried v1 (577 control documents, 58 workflows)."""
    docs = [p for p in REPO.rglob("*.md") if ".git" not in p.parts and "evidence" not in p.parts]
    flows = list((REPO / ".github" / "workflows").glob("*.yml"))
    check(len(docs) <= 5, f"≤ 5 documentation files ({len(docs)}: {', '.join(sorted(str(p.relative_to(REPO)) for p in docs))})")
    check(len(flows) <= 5, f"≤ 5 workflows ({len(flows)})")


def main() -> None:
    for step in (themes_fit, thesis_rules, thesis_pilot3, thesis_cards_render, radar_pool_apart, history_reconciles, fresh_state, rules_hold, report_renders, size_budget):
        try:
            step()
        except Exception as exc:  # a crashing check is a failing check
            check(False, f"{step.__name__} crashed: {type(exc).__name__}: {exc}")
    print(f"\nACCEPTANCE {'OK' if not failures else 'FAILED'} ({len(failures)} failing)")
    if failures:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
