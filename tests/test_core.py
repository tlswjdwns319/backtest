import os, sys, numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src import config as C, valuation as V, backtest as B, run_all
from tests.synth import make

def test_mos_formula():
    data = make()
    v = V.monthly_valuation(V.build_annual(data["raw"]["KO"], "KO", data["px"]["KO"]["Stock Splits"]),
                            data["px"]["KO"]["Close"], V.month_ends(data["px"]["KO"].index), False)
    x = v.dropna(subset=["mos"]).iloc[-1]
    assert abs(x.mos - (x.fair_base - x.close) / x.fair_base * 100) < 1e-9
    assert abs(x.upside - (x.fair_base / x.close - 1) * 100) < 1e-9

def test_no_lookahead():
    """공시일 이후 값을 바꿔도 그 이전 시점의 적정가는 불변."""
    d1, d2 = make(), make()
    cut = pd.Timestamp("2018-01-01")
    for k, df in d2["raw"]["KO"].items():
        late = df["filed"] > cut
        df.loc[late, "val"] = df.loc[late, "val"] * 7
    def run(d):
        a = V.build_annual(d["raw"]["KO"], "KO", d["px"]["KO"]["Stock Splits"])
        return V.monthly_valuation(a, d["px"]["KO"]["Close"], V.month_ends(d["px"]["KO"].index), False)
    a, b = run(d1), run(d2)
    pre = a.index < cut
    assert pre.sum() > 20
    pd.testing.assert_frame_equal(a[pre][["fair_base", "fair_cons", "fair_opt"]], b[pre][["fair_base", "fair_cons", "fair_opt"]])

def test_split_adjust():
    sp = pd.Series([4.0], index=[pd.Timestamp("2020-08-31")])
    assert V.split_factor(sp, pd.Timestamp("2019-01-01")) == 4.0
    assert V.split_factor(sp, pd.Timestamp("2021-01-01")) == 1.0

def test_forward_and_xirr():
    idx = pd.bdate_range("2010-01-01", periods=2000)
    adj = pd.Series(100 * 1.0003 ** np.arange(2000), index=idx)
    f = B.forward(adj, idx[0], 1)
    assert abs(f["ret"] - (adj.iloc[adj.index.searchsorted(idx[0] + pd.DateOffset(years=1))] / adj.iloc[0] - 1)) < 1e-12
    assert f["mdd"] == 0 and f["rec_days"] == 0
    r = B.xirr([pd.Timestamp("2020-01-01"), pd.Timestamp("2021-01-01")], [-100, 110])
    assert abs(r - 0.10) < 0.002

def test_pipeline(tmp_path):
    meta = run_all.run(make(), str(tmp_path))
    for f in ["ranking.csv", "backtest_summary.csv", "strategy_compare.csv", "REPORT.md", "run_meta.json"]:
        assert os.path.exists(tmp_path / f), f
    r = pd.read_csv(tmp_path / "ranking.csv")
    assert len(r) == len(C.TICKERS) and r["mos"].notna().all()
    s = pd.read_csv(tmp_path / "backtest_summary.csv")
    assert (s[s.scope == "POOL"].n_signals >= 0).all()
    assert not meta["errors"], meta["errors"]


def test_live_audit_consolidate(tmp_path):
    import json
    from src import live_audit as L
    d = tmp_path / "signals"; d.mkdir()
    for t in ("AAPL", "KO"):
        (d / f"2026-11-30_{t}.json").write_text(json.dumps({"ticker": t, "mos": 1.0, "observed_utc": "2026-11-30T16:00:00+00:00"}))
    before = L.load_signals(tmp_path)
    L.consolidate(tmp_path); L.consolidate(tmp_path)  # 반복 실행 안전
    after = L.load_signals(tmp_path)
    assert sorted(r["ticker"] for r in before) == sorted(r["ticker"] for r in after) == ["AAPL", "KO"]
    assert [p.name for p in d.glob("*.json")] == ["2026-11-30.json"]
    now = pd.Timestamp("2026-12-01T10:00:00", tz="UTC")
    rows = [{"ticker": "AAPL", "price_date": "2026-12-01", "price": 1.0, "fair_base": 2.0, "mos": 50.0},
            {"ticker": "KO", "price_date": "2026-12-01", "price": 1.0, "fair_base": 1.0, "mos": float("nan")}]
    L.record(rows, now, tmp_path); L.record(rows, now, tmp_path)  # 중복 기록 방지
    got = [r for r in L.load_signals(tmp_path) if r["observed_utc"].startswith("2026-12-01")]
    assert len(got) == 1 and got[0]["hypothesis"] == "discount_ge_20"
