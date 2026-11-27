# Danelfin Agent Skills

Agent skills that let AI coding agents (Claude Code, Cursor, Codex, Gemini CLI and others) analyze US stocks, US ETFs and European stocks with [Danelfin](https://danelfin.com)'s AI Score.

## Install

```bash
npx skills add Danelfin/skills
```

Then set your API key. The free plan includes 500 calls a month:

```bash
export DANELFIN_API_KEY=your_key   # get one at https://danelfin.com/pricing/api/annual
```

Requires Python 3 (standard library only).

## What you can ask

- "What's the Danelfin AI Score for NVDA?"
- "Top 10 US ETFs by AI Score right now"
- "European stocks with AI Score ≥ 8 and Low Risk ≥ 7"
- "Tech trade ideas with a 6-month win rate above 70%"
- "Where would Danelfin put the stop loss on AAPL?"
- "How has the AI Score of TSLA evolved this year?"

## Skills

| Skill | What it does |
|---|---|
| [`danelfin`](skills/danelfin/SKILL.md) | AI Score and sub-scores, rankings and screens, score history, Best Stocks picks, trade ideas, trading levels, price forecasts and signal track record |

Prefer a connector over a skill? Danelfin also runs an MCP server at `https://mcp.danelfin.com/mcp`, which adds price/score alerts. Setup: https://mcp.danelfin.com/docs/en.html

## Development

```bash
python3 -m unittest discover tests            # offline, no API key needed
DANELFIN_API_KEY=... python3 skills/danelfin/scripts/danelfin.py score AAPL
```

API reference: https://danelfin.com/docs/api

---

Danelfin scores are statistical signals, not investment advice. Past performance does not guarantee future results.
