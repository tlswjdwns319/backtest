import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src import robustness as RB


def _fw(rows):
    return pd.DataFrame(rows, columns=["ticker", "date", "mos", "h", "excess"]).assign(date=lambda d: pd.to_datetime(d["date"]))


def test_independent_spacing():
    months = pd.date_range("2010-01-31", periods=96, freq="ME")
    fw = _fw([("AAA", d, 20, 3, 0.1) for d in months])
    ind = RB.independent(fw, 3)
    d = ind["date"].sort_values().reset_index(drop=True)
    assert len(ind) < len(fw) / 10
    assert all((b - a).days >= 365 * 3 - 2 for a, b in zip(d[:-1], d[1:]))


def test_boot_na_when_few_tickers():
    s = _fw([("A", "2010-01-31", 20, 3, .1)] * 5 + [("B", "2011-01-31", 20, 3, .1)] * 5)
    assert np.isnan(RB.boot_ci(s)["prob_lo"])


def test_fail_when_small_sample():
    r = RB.evaluate(_fw([("A", "2010-01-31", 20, 3, .2), ("B", "2014-01-31", 20, 3, .2)]), 10, 3)
    assert not r["robust_pass"] and "독립 표본" in r["reason"]


def test_pass_only_with_broad_edge_and_fail_when_only_winners():
    rng = np.random.default_rng(1)
    tick = [f"T{i}" for i in range(12)]
    rows = [(t, d, 20, 3, abs(rng.normal(.1, .05)) + .01) for t in tick for d in pd.date_range("2010-01-31", periods=5, freq="48ME")]
    assert RB.evaluate(_fw(rows), 10, 3)["robust_pass"]
    # 이득이 승자 종목에만 있으면 통과 불가
    w = ["NVDA", "AAPL", "MSFT"] * 4
    rows = [(t, d, 20, 3, .3) for t in w[:4] for d in pd.date_range("2010-01-31", periods=5, freq="48ME")]
    rows += [(t, d, 20, 3, -.1) for t in tick for d in pd.date_range("2010-01-31", periods=5, freq="48ME")]
    assert not RB.evaluate(_fw(rows), 10, 3)["robust_pass"]


def test_empty_input():
    assert len(RB.run(pd.DataFrame(), [0], [3])) == 0
    assert "N/A" in RB.markdown(pd.DataFrame())
