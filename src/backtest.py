"""백테스트 엔진: 신호 후 선행 총수익률, S&P500(SPY) 대비 초과, 적립식 전략 비교."""
import numpy as np
import pandas as pd
from scipy.optimize import brentq

from . import config as C


def _pos(idx, d, tol_days=7):
    i = idx.searchsorted(d)
    if i >= len(idx) or (idx[i] - d).days > tol_days:
        return None
    return i


def forward(adj, d, h):
    """d 매수, h년 보유. adj=수정주가(배당 재투자 총수익). 데이터 부족이면 None."""
    i0 = _pos(adj.index, d, 5)
    if i0 is None:
        return None
    target = adj.index[i0] + pd.DateOffset(years=h)
    i1 = adj.index.searchsorted(target)
    if i1 >= len(adj) or (adj.index[i1] - target).days > 7:
        return None
    path = adj.values[i0:i1 + 1]
    ret = path[-1] / path[0] - 1
    peak = np.maximum.accumulate(path)
    mdd = float((path / peak - 1).min())
    below = np.where(path < path[0])[0]
    if len(below) == 0:
        rec = 0.0
    else:
        later = np.where(path[below[0]:] >= path[0])[0]
        rec = float((adj.index[i0 + below[0] + later[0]] - adj.index[i0 + below[0]]).days) if len(later) else np.nan
    return dict(ret=float(ret), mdd=mdd, rec_days=rec, end=adj.index[i1])


def forward_table(ticker, val, adj, spy):
    rows = []
    sig = val[val["mos"].notna()]
    for d, r in sig.iterrows():
        for h in C.HORIZONS:
            f = forward(adj, d, h)
            if f is None:
                continue
            b = forward(spy, d, h)
            if b is None:
                continue
            rows.append(dict(ticker=ticker, date=d, mos=r["mos"], h=h, ret=f["ret"], spy_ret=b["ret"],
                             excess=f["ret"] - b["ret"], mdd=f["mdd"], rec_days=f["rec_days"]))
    return pd.DataFrame(rows)


def summarize(fw, last_date):
    """fw: 모든 (종목, 날짜, h) 선행수익. scope=전체풀/종목별, 창(10y/max), 임계값별 통계."""
    out = []
    scopes = [("POOL", fw[~fw["ticker"].isin(C.POOL_EXCLUDE)])]
    scopes += [(t, g) for t, g in fw.groupby("ticker")]
    for scope, g in scopes:
        for wname, wy in C.WINDOWS.items():
            gw = g if wy is None else g[g["date"] >= last_date - pd.DateOffset(years=wy)]
            for thr in [C.BASELINE_THR] + C.THRESHOLDS:
                for h in C.HORIZONS:
                    s = gw[(gw["mos"] >= thr) & (gw["h"] == h)]
                    n = len(s)
                    row = dict(scope=scope, window=wname, mos_thr=thr, horizon=h, n_signals=n)
                    if n:
                        ann = (1 + s["ret"]) ** (1 / h) - 1
                        worst, best = s.loc[s["ret"].idxmin()], s.loc[s["ret"].idxmax()]
                        row.update(
                            mean_ret=s["ret"].mean(), median_ret=s["ret"].median(),
                            ann_median=ann.median(), ann_mean=ann.mean(),
                            win_prob=(s["ret"] > 0).mean(), excess_prob=(s["excess"] > 0).mean(),
                            mean_excess=s["excess"].mean(), median_excess=s["excess"].median(),
                            mdd_median=s["mdd"].median(), mdd_worst=s["mdd"].min(),
                            rec_days_median=s["rec_days"].median(),
                            unrecovered_share=s["rec_days"].isna().mean(),
                            worst_case=f"{worst['ticker']} {worst['date']:%Y-%m-%d} {worst['ret']:.1%}",
                            best_case=f"{best['ticker']} {best['date']:%Y-%m-%d} {best['ret']:.1%}",
                            n_tickers=s["ticker"].nunique(),
                            n_months=s["date"].dt.to_period("M").nunique())
                    out.append(row)
    return pd.DataFrame(out)


def xirr(dates, flows):
    t = np.array([(d - dates[0]).days / 365.0 for d in dates])
    f = np.array(flows, float)
    fn = lambda r: np.sum(f / (1 + r) ** t)  # noqa: E731
    try:
        return brentq(fn, -0.95, 10.0)
    except Exception:  # noqa: BLE001
        return np.nan


def dca_sim(adj, dates, mos, thr, amount=C.DCA_AMOUNT):
    """매월 amount 적립. mos>=thr이면 누적 현금 전액 매수, 아니면 현금 대기(무이자 가정)."""
    shares, cash = 0.0, 0.0
    flows, fdates = [], []
    invested_months = 0
    for d in dates:
        p = adj.iloc[adj.index.searchsorted(d)]
        cash += amount
        flows.append(-amount)
        fdates.append(d)
        if thr is None or (np.isfinite(mos.get(d, np.nan)) and mos[d] >= thr):
            shares += cash / p
            cash = 0.0
            invested_months += 1
    last = adj.iloc[-1]
    final = shares * last + cash
    fl = flows + [final]
    fd = fdates + [adj.index[-1]]
    return dict(contributed=amount * len(dates), final_value=final, cash_left=cash,
                irr=xirr(fd, fl), invested_months=invested_months, months=len(dates)), (fd, fl)


def strategy_table(ticker, val, adj, spy):
    sig = val[val["mos"].notna()]
    if sig.empty:
        return pd.DataFrame(), {}
    dates = list(sig.index)
    mos = sig["mos"]
    rows, flow_store = [], {}
    spec = [("S&P500 무조건 적립", None, "spy")] + [("개별주 무조건 적립", None, "stock")] + \
           [(f"안전마진 {t}% 이상 매수", t, "stock") for t in C.DCA_THRESHOLDS]
    for name, thr, kind in spec:
        r, fl = dca_sim(spy if kind == "spy" else adj, dates, mos, thr)
        r.update(ticker=ticker, strategy=name, start=dates[0], end=adj.index[-1])
        rows.append(r)
        flow_store[name] = fl
    df = pd.DataFrame(rows)
    base = df[df["strategy"] == "S&P500 무조건 적립"].iloc[0]
    df["final_vs_spy_dca"] = df["final_value"] / base["final_value"] - 1
    df["irr_minus_spy"] = df["irr"] - base["irr"]
    return df, flow_store


def aggregate_strategies(per_ticker_flows):
    """종목별 현금흐름을 합쳐 풀 전체 IRR/최종가치 산출(같은 적립 스케줄)."""
    names = set()
    for fl in per_ticker_flows.values():
        names |= set(fl)
    rows = []
    for nm in sorted(names):
        allf = []
        for t, fl in per_ticker_flows.items():
            if nm in fl and t not in C.POOL_EXCLUDE:
                allf += list(zip(*fl[nm]))
        if not allf:
            continue
        allf.sort(key=lambda x: x[0])
        d0 = [x[0] for x in allf]
        f0 = [x[1] for x in allf]
        contributed = -sum(f for f in f0 if f < 0)
        final = sum(f for f in f0 if f > 0)
        rows.append(dict(strategy=nm, contributed=contributed, final_value=final,
                         irr=xirr(d0, f0), tickers=len([t for t in per_ticker_flows if t not in C.POOL_EXCLUDE])))
    df = pd.DataFrame(rows)
    if len(df):
        b = df[df["strategy"] == "S&P500 무조건 적립"].iloc[0]
        df["final_vs_spy_dca"] = df["final_value"] / b["final_value"] - 1
        df["irr_minus_spy"] = df["irr"] - b["irr"]
    return df
