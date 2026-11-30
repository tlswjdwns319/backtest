"""적정주가 계산기. 모든 입력은 해당 시점 이전 공시(filed)만 사용(미래 정보 차단)."""
import numpy as np
import pandas as pd

from . import config as C


def split_factor(splits, when):
    """when 이후 발생한 분할 비율의 곱 = 당시 주당 값을 '현재 기준'으로 환산하는 계수."""
    s = splits[splits > 0]
    s = s[s.index > when]
    return float(s.prod()) if len(s) else 1.0


def _cagr(s, n=5):
    idx = pd.Series(s.index, index=s.index)
    span = (idx - idx.shift(n)).dt.days / 365.25
    prev = s.shift(n)
    ok = (s > 0) & (prev > 0) & ((span - n).abs() < 0.4)
    out = pd.Series(np.nan, index=s.index)
    out[ok] = (s[ok] / prev[ok]) ** (1 / span[ok]) - 1
    return out


def build_annual(raw, ticker, splits):
    """SEC 추출값 -> 연간 표(공시일 포함) + 시점별 모델 입력."""
    ends = sorted(set().union(*[set(df.index) for df in raw.values() if len(df)]))
    ann = pd.DataFrame(index=pd.DatetimeIndex(ends))
    filed = pd.DataFrame(index=ann.index)
    for k, df in raw.items():
        ann[k] = df["val"].reindex(ann.index) if len(df) else np.nan
        filed[k] = df["filed"].reindex(ann.index) if len(df) else pd.NaT
    key_cols = [c for c in ["ni", "eps", "equity"] if c in filed]
    ann["filed"] = filed[key_cols].max(axis=1)
    ann = ann[ann["filed"].notna()].sort_index()
    k = C.CLASS_RATIO.get(ticker, 1.0)
    F = ann["filed"].apply(lambda f: split_factor(splits, f))
    sh = ann["shares"] * k * F
    ann["sh_adj"] = sh
    ann["eps_ps"] = (ann["eps"] / k / F).fillna(ann["ni"] / sh)
    ann["fcf"] = ann["ocf"] - ann["capex"].abs()
    ann["fcf_ps"] = ann["fcf"] / sh
    ann["bv_ps"] = ann["equity"] / sh
    ann["div_ps"] = ann["divps"] / k / F
    ann["roe"] = (ann["ni"] / ann["equity"]).clip(-1, 1)
    # 데이터 품질: 보고 EPS vs 순이익/주식수
    ann["eps_check"] = ((ann["eps"] / k / F) - ann["ni"] / sh).abs() / (ann["eps"] / k / F).abs()
    ann["eps_cagr5"] = _cagr(ann["eps_ps"])
    ann["fcf_cagr5"] = _cagr(ann["fcf_ps"])
    ann["eps3"] = ann["eps_ps"].rolling(3, min_periods=2).mean()
    ann["fcf3"] = ann["fcf_ps"].rolling(3, min_periods=2).mean()
    for q in (25, 50, 75):
        ann[f"roe_q{q}"] = ann["roe"].rolling(10, min_periods=3).quantile(q / 100)
    return ann


def month_ends(idx):
    s = pd.Series(idx, index=idx)
    return pd.DatetimeIndex(s.groupby([idx.year, idx.month]).max().values)


def _g0(raw_g, scale):
    if raw_g is None or not np.isfinite(raw_g):
        raw_g = C.G_TERM  # 성장 이력 부족 시 영구성장률로 대체(플래그 표시)
    g = float(np.clip(raw_g, *C.G0_CLIP)) * scale
    return float(min(g, C.G_CAP))


def dcf_value(cf0, g0, r, roe=None):
    if not (np.isfinite(cf0) and cf0 > 0 and np.isfinite(g0)):
        return np.nan
    if roe is not None:
        roe = float(np.clip(roe, C.FIN_G + 0.01, C.FIN_ROE_CAP))
    n = C.FADE_YEARS
    cf, pv = cf0, 0.0
    for t in range(1, n + 1):
        g = g0 + (C.G_TERM - g0) * (t - 1) / (n - 1)
        cf *= 1 + g
        pay = cf * (1 - g / roe) if roe else cf
        pv += pay / (1 + r) ** t
    pay_t = cf * (1 + C.G_TERM) * ((1 - C.G_TERM / roe) if roe else 1.0)
    tv = pay_t / (r - C.G_TERM)
    return pv + tv / (1 + r) ** n


def justified_pb(roe, r):
    if not np.isfinite(roe) or roe <= C.FIN_G:
        return np.nan
    roe = min(roe, C.FIN_ROE_CAP)
    return (roe - C.FIN_G) / (r - C.FIN_G)


def pit_panel(ann, dates):
    """각 date 시점에서 공시일<=date 인 최신 연간 행을 붙인다(dtype 단위 통일)."""
    right = ann.reset_index(names="end")
    right["filed"] = pd.to_datetime(right["filed"]).astype("datetime64[ns]")
    right["end"] = pd.to_datetime(right["end"]).astype("datetime64[ns]")
    right = right.sort_values(["filed", "end"])
    left = pd.DataFrame({"date": pd.DatetimeIndex(dates).astype("datetime64[ns]")})
    return pd.merge_asof(left, right, left_on="date", right_on="filed").set_index("date")


def monthly_valuation(ann, close, dates, fin):
    """각 날짜(d)에서 '공시일<=d'인 최신 연간값만으로 적정주가(보수/기준/낙관) 계산.
    close: 분할조정 종가(현재 기준 주당) Series. 반환: DataFrame(index=dates)."""
    dates = pd.DatetimeIndex(dates)
    m = pit_panel(ann, dates)
    m["close"] = close.reindex(pd.DatetimeIndex(dates)).values
    base = m["bv_ps"] if fin else m["eps_ps"]
    mult = m["close"] / base.where(base > 0)
    band = {}
    for w in C.BAND_WINDOWS:
        for s, p in C.SCEN.items():
            q = mult.rolling(w, min_periods=C.BAND_MIN).quantile(p["q"])
            band[(w, s)] = base * q
    res = pd.DataFrame(index=dates)
    res["close"] = m["close"]
    res["n_hist"] = mult.rolling(120, min_periods=1).count()
    for s, p in C.SCEN.items():
        b = pd.concat([band[(w, s)] for w in C.BAND_WINDOWS], axis=1).mean(axis=1, skipna=True)
        dcf, rel = [], []
        for d, row in m.iterrows():
            if fin:
                g_raw = row.get("eps_cagr5")
                roe_b = row.get("roe_q50")
                g0 = _g0(g_raw, p["gscale"])
                dcf.append(dcf_value(row.get("eps3", np.nan), g0, p["r"], roe=roe_b))
                roe_s = row.get(f"roe_q{int(p['q'] * 100)}")
                pb = justified_pb(roe_s, p["r"])
                rel.append(row.get("bv_ps", np.nan) * pb if np.isfinite(pb) else np.nan)
            else:
                g_raw = row.get("fcf_cagr5")
                if not np.isfinite(g_raw if g_raw is not None else np.nan):
                    g_raw = row.get("eps_cagr5")
                dcf.append(dcf_value(row.get("fcf3", np.nan), _g0(g_raw, p["gscale"]), p["r"]))
                ge = _g0(row.get("eps_cagr5"), p["gscale"])
                eps = row.get("eps_ps", np.nan)
                rel.append(eps * (8.5 + 2 * ge * 100) if np.isfinite(eps) and eps > 0 else np.nan)
        mat = np.column_stack([b.values, np.array(dcf, float), np.array(rel, float)])
        mat[mat <= 0] = np.nan
        nvalid = np.isfinite(mat).sum(axis=1)
        with np.errstate(all="ignore"):
            med = np.nanmedian(mat, axis=1)
        med[nvalid < C.MIN_MODELS] = np.nan
        res[f"fair_{s}"] = med
        res[f"band_{s}"] = mat[:, 0]
        res[f"dcf_{s}"] = mat[:, 1]
        res[f"rel_{s}"] = mat[:, 2]
        if s == "base":
            res["n_models"] = nvalid
    res["mos"] = (res["fair_base"] - res["close"]) / res["fair_base"] * 100
    res["upside"] = (res["fair_base"] / res["close"] - 1) * 100
    return res
