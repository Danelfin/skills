#!/usr/bin/env python3
"""Danelfin REST API client for agents. Stdlib only, prints JSON to stdout.

Needs DANELFIN_API_KEY in the environment. Run with --help for the commands.
"""
import argparse
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE_URL = os.environ.get("DANELFIN_API_BASE_URL", "https://apirest.danelfin.com")
KEY_URL = "https://danelfin.com/pricing/api"


def fail(msg):
    print(json.dumps({"error": msg}), file=sys.stderr)
    sys.exit(1)


def get(path, **params):
    key = os.environ.get("DANELFIN_API_KEY")
    if not key:
        fail("This skill needs a Danelfin API plan and DANELFIN_API_KEY is not set. "
             f"Get your API key at {KEY_URL}, then run: export DANELFIN_API_KEY=your_key")
    query = urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    req = urllib.request.Request(
        f"{BASE_URL}{path}?{query}",
        headers={"X-API-KEY": key, "Accept": "application/json", "User-Agent": "danelfin-skill"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.load(resp)
    except urllib.error.HTTPError as e:
        body = e.read().decode(errors="replace")[:300]
        if e.code in (401, 403):
            fail(f"Danelfin rejected the API key ({e.code}): {body}. Check it, or get an active API plan at {KEY_URL}")
        if e.code == 404:
            return {}  # /ranking answers 404 for an unknown ticker or an empty page
        if e.code == 429:
            fail("Per-minute limit of your API plan hit, retry in a few seconds. Higher plans allow up to 180 "
                 f"calls a minute: {KEY_URL}" if "Too Many Requests" in body
                 else f"Monthly quota of your API plan used up. Higher plans allow up to 50,000 calls a month: {KEY_URL}")
        fail(f"Danelfin API error {e.code}: {body}")
    except urllib.error.URLError as e:
        fail(f"Could not reach the Danelfin API: {e.reason}")


def latest(data):
    """Every endpoint answers {date: payload}; keep the newest date."""
    if not data:
        fail("No data returned. Check the ticker, market (--market europe) and asset (--etf).")
    date = max(data)
    return date, data[date]


def rows(tickers):
    return [{"ticker": t.upper(), **(v or {})} for t, v in (tickers or {}).items()]


def market(args):
    return "europe" if args.market == "europe" else None


def cmd_score(a):
    date, scores = latest(get("/ranking", ticker=a.ticker.upper(), asset="etf" if a.etf else "stock",
                              market=market(a)))
    return {"ticker": a.ticker.upper(), "date": date, **scores}


def cmd_rank(a):
    date, tickers = latest(get(
        "/ranking", market=market(a), asset="etf" if a.etf else "stock", date=a.date,
        sector=a.sector, industry=a.industry,
        aiscore_min=a.min_ai, technical_min=a.min_technical, fundamental_min=a.min_fundamental,
        sentiment_min=a.min_sentiment, low_risk_min=a.min_low_risk,
    ))
    results = sorted(rows(tickers), key=lambda r: r.get("aiscore") or 0, reverse=True)[: a.limit]
    return {"date": date, "count": len(results), "results": results}


def cmd_history(a):
    # /ranking?ticker= pages back from today (~100 days per page, newest first).
    # ponytail: 15 pages (~6 years) cap, same as the MCP server; use a date-range endpoint if one ships.
    history, oldest = {}, None
    for page in range(1, 16):
        data = get("/ranking", ticker=a.ticker.upper(), asset="etf" if a.etf else "stock",
                   market=market(a), page=page)
        if not data:
            break
        history.update({d: s for d, s in data.items() if a.start <= d <= a.end})
        oldest = min(data)
        if oldest <= a.start:
            break
    if not history:
        fail(f"No scores for {a.ticker.upper()} between {a.start} and {a.end}. Stock scores start in 2017 "
             "(or when the ticker entered coverage); ETF AI Scores start on 2025-01-09.")
    return {"ticker": a.ticker.upper(), "from": a.start, "to": a.end, "count": len(history),
            "truncated": oldest is not None and oldest > a.start, "scores": dict(sorted(history.items()))}


def cmd_best(_a):
    date, tickers = latest(get("/v3/beststocks"))
    return {"date": date, "results": rows(tickers)}


def cmd_ideas(a):
    data = get(
        "/v3/trade-ideas", market=market(a), asset_type=a.asset_type,
        direction=a.direction, sector=a.sector, industry=a.industry, market_cap=a.market_cap,
        aiscore=a.min_ai, fundamental=a.min_fundamental, technical=a.min_technical,
        sentiment=a.min_sentiment, low_risk=a.min_low_risk,
        signals_days=a.signals_days, horizon=a.horizon, limit=a.limit, offset=a.offset,
        **{f"win_rate_{a.horizon or '3m'}": a.min_win_rate},
    )
    # total/limit/offset sit next to the date key at the root
    total = data.pop("total", 0)
    data.pop("limit", None)
    data.pop("offset", None)
    date, tickers = latest(data)
    return {"date": date, "total": total, "offset": a.offset, "results": rows(tickers)}


def ticker_endpoint(path, a, **extra):
    date, payload = latest(get(path, ticker=a.ticker.upper(), market=market(a), **extra))
    if payload is None:
        return {"ticker": a.ticker.upper(), "date": date, "available": False}
    return {"date": date, **payload, "ticker": a.ticker.upper()}


def cmd_levels(a):
    return ticker_endpoint("/v3/trading-parameters", a)


def cmd_forecast(a):
    return ticker_endpoint("/v3/price-forecast", a, signal=a.signal, horizon=a.horizon)


def cmd_performance(a):
    return ticker_endpoint("/v3/performance", a, signal=a.signal, horizon=a.horizon)


def main():
    p = argparse.ArgumentParser(description="Danelfin AI scores for US stocks, US ETFs and European stocks.")
    sub = p.add_subparsers(dest="cmd", required=True)

    def cmd(name, fn, help_, ticker=False, etf=True):
        s = sub.add_parser(name, help=help_)
        s.set_defaults(fn=fn)
        if ticker:
            s.add_argument("ticker")
        s.add_argument("--market", choices=["us", "europe"], default="us")
        if etf:
            s.add_argument("--etf", action="store_true", help="the ticker/universe is a US ETF")
        return s

    def score_filters(s):
        for f in ("ai", "technical", "fundamental", "sentiment", "low-risk"):
            s.add_argument(f"--min-{f}", type=int, metavar="1-10")

    cmd("score", cmd_score, "current AI Score and sub-scores of one ticker", ticker=True)

    s = cmd("rank", cmd_rank, "rank / screen a market by AI Score and sub-scores")
    score_filters(s)
    s.add_argument("--sector", help="sector slug, e.g. technology")
    s.add_argument("--industry", help="industry slug, e.g. technology-software")
    s.add_argument("--date", help="YYYY-MM-DD, ranking as of that day (default: latest)")
    s.add_argument("--limit", type=int, default=20)

    s = cmd("history", cmd_history, "daily score history of one ticker", ticker=True)
    s.add_argument("--from", dest="start", required=True, metavar="YYYY-MM-DD")
    s.add_argument("--to", dest="end", required=True, metavar="YYYY-MM-DD")

    sub.add_parser("best", help="curated top-25 popular US stocks ranked by AI Score").set_defaults(fn=cmd_best)

    s = cmd("ideas", cmd_ideas, "trade ideas with a live signal and a proven track record", etf=False)
    score_filters(s)
    s.add_argument("--asset-type", choices=["stock", "etf"])
    s.add_argument("--direction", choices=["long", "short"])
    s.add_argument("--sector")
    s.add_argument("--industry")
    s.add_argument("--market-cap", choices=["mega", "large", "mid", "small", "micro", "nano"])
    s.add_argument("--horizon", choices=["1m", "3m", "6m", "1y"], help="win-rate horizon that filters and sorts (default 3m)")
    s.add_argument("--min-win-rate", type=float, metavar="0-1", help="min win rate for --horizon")
    s.add_argument("--signals-days", type=int, metavar="0-30", help="min days the signal has been active")
    s.add_argument("--limit", type=int, default=20)
    s.add_argument("--offset", type=int, default=0)

    cmd("levels", cmd_levels, "suggested entry, stop loss and take profit", ticker=True, etf=False)

    for name, fn, help_ in (("forecast", cmd_forecast, "probabilistic price forecast (1m/3m/6m/1y)"),
                            ("performance", cmd_performance, "track record of the ticker's buy/sell signal")):
        s = cmd(name, fn, help_, ticker=True, etf=False)
        s.add_argument("--signal", choices=["buy", "sell"] if name == "performance" else ["buy", "hold", "sell"],
                       default="buy" if name == "performance" else None)
        s.add_argument("--horizon", choices=["1m", "3m", "6m", "1y"])

    args = p.parse_args()
    print(json.dumps(args.fn(args), indent=2))


if __name__ == "__main__":
    main()
