"""Offline check of the response unwrapping and the params sent. Run: python3 -m unittest discover tests"""
import io
import json
import os
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, str(Path(__file__).parent.parent / "skills/danelfin/scripts"))
import danelfin  # noqa: E402


def run(argv, payload):
    calls = []

    def fake_urlopen(req, timeout):
        calls.append(req)
        return io.BytesIO(json.dumps(payload).encode())

    out = io.StringIO()
    with mock.patch.object(sys, "argv", ["danelfin.py", *argv]), \
            mock.patch.dict(os.environ, {"DANELFIN_API_KEY": "k"}), \
            mock.patch("urllib.request.urlopen", fake_urlopen), redirect_stdout(out):
        danelfin.main()
    url = urlparse(calls[0].full_url)
    return json.loads(out.getvalue()), url.path, {k: v[0] for k, v in parse_qs(url.query).items()}, calls[0]


class Test(unittest.TestCase):
    def test_score_keeps_latest_date_and_sends_key(self):
        out, path, q, req = run(["score", "nvda"], {"2025-01-01": {"aiscore": 5}, "2025-01-02": {"aiscore": 9}})
        self.assertEqual(out, {"ticker": "NVDA", "date": "2025-01-02", "aiscore": 9})
        self.assertEqual((path, q), ("/ranking", {"ticker": "NVDA", "asset": "stock"}))
        self.assertEqual(req.get_header("X-api-key"), "k")

    def test_rank_sorts_limits_and_maps_filters(self):
        payload = {"2025-01-02": {"A": {"aiscore": 7}, "B": {"aiscore": 10}, "C": {"aiscore": 8}}}
        out, _, q, _ = run(["rank", "--etf", "--market", "europe", "--min-low-risk", "7", "--limit", "2"], payload)
        self.assertEqual([r["ticker"] for r in out["results"]], ["B", "C"])
        self.assertEqual(q, {"market": "europe", "asset": "etf", "low_risk_min": "7"})

    def test_ideas_strips_pagination_keys_and_maps_win_rate_to_horizon(self):
        payload = {"total": 1, "limit": 20, "offset": 0, "2025-01-02": {"aapl": {"aiscore": 9}}}
        out, path, q, _ = run(["ideas", "--horizon", "6m", "--min-win-rate", "0.7"], payload)
        self.assertEqual(out, {"date": "2025-01-02", "total": 1, "offset": 0,
                               "results": [{"ticker": "AAPL", "aiscore": 9}]})
        self.assertEqual(q, {"horizon": "6m", "win_rate_6m": "0.7", "limit": "20", "offset": "0"})

    def test_unknown_ticker_on_v3_is_unavailable(self):
        out, path, _, _ = run(["levels", "ZZZZ"], {"2025-01-02": None})
        self.assertEqual((path, out["available"]), ("/v3/trading-parameters", False))


if __name__ == "__main__":
    unittest.main()
