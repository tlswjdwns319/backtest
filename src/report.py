"""표/리포트 생성. 숫자는 모두 계산 결과에서만 가져온다(수기 입력 없음)."""
import numpy as np
import pandas as pd

from . import config as C
from . import valuation as V


def disp(t):
    return C.DISPLAY.get(t, t)


def _row_at(ann, upto=None):
    return ann.iloc[-1]


def current_row(t, cur, ann, p, info):
    last = ann.iloc[-1]
    flags = []
    if t in C.FINANCIALS:
        flags.append("금융/보험: 이익·장부가치 기반 모델(FCF 미사용)")
    if t == "BRK-B":
        flags.append("버크셔: 영업이익·보유자산 분해(SOTP) 미구현, 장부가치/이익 기반 근사 → 신뢰도 낮음")
    if t in ("CB", "PGR"):
        flags.append("합산비율·보험영업이익은 XBRL 표준 태그가 아니라 자동 수집 불가(미반영)")
    if np.isfinite(last.get("eps_check", np.nan)) and last["eps_check"] > 0.25:
        flags.append("보고 EPS와 순이익/주식수 불일치 25% 초과: 데이터 점검 필요")
    if cur["n_models"] < 3:
        flags.append(f"유효 모델 {int(cur['n_models'])}/3")
    return dict(
        ticker=disp(t), name=C.NAMES.get(t, t), price=cur["close"], price_date=str(cur.name.date()),
        price_source="Yahoo Finance(yfinance) 종가",
        fair_cons=cur["fair_cons"], fair_base=cur["fair_base"], fair_opt=cur["fair_opt"],
        mos=cur["mos"], upside=cur["upside"], n_models=int(cur["n_models"]),
        band_base=cur["band_base"], dcf_base=cur["dcf_base"], rel_base=cur["rel_base"],
        latest_fy_end=str(last.name.date()), latest_filed=str(pd.Timestamp(last["filed"]).date()),
        flags="; ".join(flags))


def _cagr_n(s, ends, n):
    s = s.dropna()
    if len(s) < 2:
        return np.nan
    e1 = s.index[-1]
    tgt = e1 - pd.DateOffset(years=n)
    cand = s.index[(abs((s.index - tgt).days) <= 90)]
    if not len(cand):
        return np.nan
    v0, v1 = s[cand[0]], s.iloc[-1]
    span = (e1 - cand[0]).days / 365.25
    return (v1 / v0) ** (1 / span) - 1 if v0 > 0 and v1 > 0 else np.nan


def metrics_row(t, cur, ann, p, info):
    a = ann.iloc[-1]
    price = cur["close"]
    mc = price * a["sh_adj"]
    divs = p["Dividends"]
    ttm = divs[divs.index > p.index[-1] - pd.Timedelta(days=365)].sum()
    tax = a["tax"] / a["pretax"] if np.isfinite(a.get("pretax", np.nan)) and a["pretax"] else np.nan
    ic = (a["equity"] + (a["debt"] if np.isfinite(a["debt"]) else np.nan) - (a["cash"] if np.isfinite(a["cash"]) else np.nan))
    sh5 = ann["sh_adj"].dropna()
    ebitda = a["opinc"] + a["da"] if np.isfinite(a["opinc"]) and np.isfinite(a["da"]) else np.nan
    ev = mc + (a["debt"] if np.isfinite(a["debt"]) else np.nan) - (a["cash"] if np.isfinite(a["cash"]) else np.nan)
    fwd = info.get("forwardPE")
    peg = info.get("trailingPegRatio") or info.get("pegRatio")
    return dict(
        ticker=disp(t), price=price, per=price / a["eps_ps"] if a["eps_ps"] > 0 else np.nan,
        fwd_per_yahoo=fwd, pbr=price / a["bv_ps"] if a["bv_ps"] > 0 else np.nan,
        psr=mc / a["rev"] if a["rev"] > 0 else np.nan, peg_yahoo=peg,
        ev_ebitda=ev / ebitda if np.isfinite(ev) and np.isfinite(ebitda) and ebitda > 0 else np.nan,
        p_fcf=mc / a["fcf"] if np.isfinite(a["fcf"]) and a["fcf"] > 0 else np.nan,
        fcf_yield=a["fcf"] / mc if np.isfinite(a["fcf"]) else np.nan,
        div_yield_ttm=ttm / price, buyback_yield=a["buyback"] / mc if np.isfinite(a["buyback"]) else np.nan,
        rev_cagr5=_cagr_n(ann["rev"], None, 5), rev_cagr10=_cagr_n(ann["rev"], None, 10),
        eps_cagr5=_cagr_n(ann["eps_ps"], None, 5), eps_cagr10=_cagr_n(ann["eps_ps"], None, 10),
        fcf_cagr5=_cagr_n(ann["fcf_ps"], None, 5), fcf_cagr10=_cagr_n(ann["fcf_ps"], None, 10),
        roe=a["roe"], roic=(a["opinc"] * (1 - tax) / ic) if np.isfinite(a["opinc"]) and np.isfinite(tax) and np.isfinite(ic) and ic > 0 else np.nan,
        op_margin=a["opinc"] / a["rev"] if np.isfinite(a["opinc"]) and a["rev"] else np.nan,
        net_margin=a["ni"] / a["rev"] if a["rev"] else np.nan,
        debt_to_equity=a["debt"] / a["equity"] if np.isfinite(a["debt"]) and a["equity"] else np.nan,
        interest_cover=a["opinc"] / a["intexp"] if np.isfinite(a["opinc"]) and np.isfinite(a["intexp"]) and a["intexp"] else np.nan,
        share_change_5y=_cagr_n(sh5, None, 5),
        div_growth_5y=_cagr_n(ann["div_ps"], None, 5),
        bvps_cagr5=_cagr_n(ann["bv_ps"], None, 5),
        basis="최근 회계연도(10-K) 기준, 현재가는 최신 종가 → 값이 최대 12개월 지연될 수 있음")


def band_stats(t, ann, p):
    """현재 시점 과거 5년/10년 PER(금융은 PBR) 밴드 최소/분위/중앙/최대."""
    dates = V.month_ends(p.index)
    m = V.pit_panel(ann, dates)
    base = m["bv_ps"] if t in C.FINANCIALS else m["eps_ps"]
    mult = (p["Close"].reindex(dates) / base.where(base > 0)).dropna()
    rows = []
    for w in C.BAND_WINDOWS:
        s = mult.iloc[-w:]
        if len(s) >= C.BAND_MIN:
            rows.append(dict(ticker=disp(t), multiple="PBR" if t in C.FINANCIALS else "PER", window_m=w,
                             n=len(s), min=s.min(), q25=s.quantile(.25), median=s.median(),
                             q75=s.quantile(.75), max=s.max(), current=mult.iloc[-1]))
    return rows


def _tr(adj, years):
    if years is None:
        i0 = 0
    else:
        tgt = adj.index[-1] - pd.DateOffset(years=years)
        if adj.index[0] > tgt + pd.Timedelta(days=7):
            return np.nan
        i0 = adj.index.searchsorted(tgt)
    span = (adj.index[-1] - adj.index[i0]).days / 365.25
    return (adj.iloc[-1] / adj.iloc[i0]) ** (1 / span) - 1 if span > 0.5 else np.nan


def etf_table(px):
    rows = []
    for t in C.ETFS + [C.BENCH]:
        if t not in px:
            continue
        p = px[t]
        d = p["Dividends"]
        ttm = d[d.index > p.index[-1] - pd.Timedelta(days=365)].sum()
        rows.append(dict(ticker=t, price=p["Close"].iloc[-1], price_date=str(p.index[-1].date()),
                         inception_in_data=str(p.index[0].date()), div_yield_ttm=ttm / p["Close"].iloc[-1],
                         tr_ann_1y=_tr(p["Adj Close"], 1), tr_ann_3y=_tr(p["Adj Close"], 3),
                         tr_ann_5y=_tr(p["Adj Close"], 5), tr_ann_since_inception=_tr(p["Adj Close"], None)))
    return pd.DataFrame(rows)


def gate_pass(summ):
    """풀링 백테스트(전체 가용기간, 3년 보유)에서 임계값별 통과 여부."""
    g = C.GATE
    if summ.empty:
        return {}
    s = summ[(summ.scope == "POOL") & (summ.window == "max") & (summ.horizon == g["horizon"])]
    base = s[s["mos_thr"] == C.BASELINE_THR]
    b_ep = base["excess_prob"].iloc[0] if len(base) else 0.0
    b_med = base["median_excess"].iloc[0] if len(base) else 0.0
    out = {}
    for _, r in s[s["mos_thr"] != C.BASELINE_THR].iterrows():
        # 신호 필터 없는 전체 매수(기준선)보다 나아야 "할인 신호가 도움이 됐다"고 인정
        ok = (r["n_signals"] >= g["min_n"] and r.get("excess_prob", 0) >= g["min_excess_prob"]
              and r.get("median_excess", -1) > g["min_median_excess"]
              and r.get("excess_prob", 0) > b_ep and r.get("median_excess", -1) > b_med)
        out[int(r["mos_thr"])] = bool(ok)
    return out


def make_ranking(cur, summ):
    if cur.empty:
        return cur
    gp = gate_pass(summ)
    passed = sorted([t for t, ok in gp.items() if ok])
    gate_thr = passed[0] if passed else None
    df = cur.copy()
    df["gate_threshold"] = gate_thr if gate_thr is not None else np.nan
    for m in (10, 20, 30):
        df[f"buy_price_mos{m}"] = df["fair_base"] * (1 - m / 100)
        df[f"buy_price_mos{m}_cons"] = df["fair_cons"] * (1 - m / 100)
    df["recommended_buy_price"] = df["fair_base"] * (1 - gate_thr / 100) if gate_thr is not None else np.nan

    def verdict(r):
        if not np.isfinite(r["mos"]):
            return "판정불가(데이터 부족)"
        if gate_thr is not None and r["mos"] >= max(gate_thr, C.MIN_DISCOUNT_FOR_BUY):
            return "매수 후보(백테스트 지지 구간)"
        if r["mos"] >= 10:
            return "할인 신호 있으나 백테스트 미지지 → 추천 보류"
        if r["mos"] >= 0:
            return "적정 범위(할인 아님)"
        return "고평가(기준 적정가 초과)"
    df["verdict"] = df.apply(verdict, axis=1)
    df = df.sort_values("mos", ascending=False, na_position="last").reset_index(drop=True)
    df.insert(0, "rank", np.arange(1, len(df) + 1))
    return df


def _fmt(v, kind="f2"):
    if v is None or (isinstance(v, float) and not np.isfinite(v)):
        return "N/A"
    if kind == "pct":
        return f"{v * 100:.1f}%"
    if kind == "pct0":
        return f"{v:.1f}%"
    if kind == "usd":
        return f"${v:,.2f}"
    if kind == "int":
        return f"{int(v)}"
    return f"{v:.2f}"


def md_table(df, cols, fmts, headers):
    lines = ["| " + " | ".join(headers) + " |", "|" + "|".join(["---"] * len(headers)) + "|"]
    for _, r in df.iterrows():
        lines.append("| " + " | ".join(_fmt(r[c], f) if f != "s" else str(r[c]) for c, f in zip(cols, fmts)) + " |")
    return "\n".join(lines)


def build_report(rank, cur, summ, strat, agg, etf, meta):
    L = []
    L.append("# 미국 주식 내재가치 평가 및 정량 백테스트 결과\n")
    L.append(f"- 현재가 기준일: {meta.get('price_date')} (출처: Yahoo Finance 종가), 실행(UTC): {meta.get('run_utc')}")
    L.append(f"- 재무: SEC EDGAR 10-K 최초 공시값(공시일 기준 point-in-time). 신호 가능 구간: {meta.get('signal_range')}")
    L.append("- 모든 수치는 Python 계산 결과이며 임의 입력값 없음. 투자 권유 아님.\n")
    if meta.get("errors"):
        L.append("## 데이터 오류/누락\n")
        for k, v in meta["errors"].items():
            L.append(f"- {k}: {str(v).splitlines()[0]}")
        L.append("")
    L.append("## 1. 현재 가격 기준 결과표\n")
    if len(rank):
        L.append(md_table(rank, ["ticker", "price", "fair_cons", "fair_base", "fair_opt", "mos", "upside", "verdict"],
                          ["s", "usd", "usd", "usd", "usd", "pct0", "pct0", "s"],
                          ["종목", "현재가", "보수적 적정가", "기준 적정가", "낙관적 적정가", "안전마진", "상승여력", "판정"]))
        L.append("\n안전마진 = (적정가-현재가)/적정가x100, 상승여력 = (적정가/현재가-1)x100 (서로 다른 값).\n")
    gp = gate_pass(summ)
    L.append("## 2. 매수 게이트(사전 고정 규칙)\n")
    L.append(f"풀링 백테스트(전 종목, 가용 전체기간, {C.GATE['horizon']}년 보유)에서 신호 {C.GATE['min_n']}회 이상, "
             f"S&P500 초과 확률 {C.GATE['min_excess_prob']:.0%} 이상, 초과수익 중앙값 > 0 인 최소 안전마진 구간만 '매수 후보' 근거로 인정.")
    L.append("통과 구간: " + (", ".join(f"{t}%" for t, ok in sorted(gp.items()) if ok) or "없음 → 억지 매수 추천 없음") + "\n")
    L.append("## 3. 매력도 순위와 권장 매수가\n")
    if len(rank):
        L.append(md_table(rank, ["rank", "ticker", "mos", "buy_price_mos10", "buy_price_mos20", "buy_price_mos30",
                                 "recommended_buy_price", "flags"],
                          ["int", "s", "pct0", "usd", "usd", "usd", "usd", "s"],
                          ["순위", "종목", "안전마진", "안전마진10% 가격", "20% 가격", "30% 가격", "권장 매수가(게이트 기준)", "주의"]))
    L.append("\n## 4. 과거 백테스트 (풀링=전 종목 합산, GOOG 중복 제외)\n")
    if len(summ):
        s = summ[(summ.window == "max") & (summ.scope == "POOL")]
        rows = []
        for thr in [C.BASELINE_THR] + C.THRESHOLDS:
            r = {"mos": "전체(필터없음)" if thr == C.BASELINE_THR else thr}
            for h in (1, 3, 5, 10):
                x = s[(s.mos_thr == thr) & (s.horizon == h)]
                x = x.iloc[0] if len(x) else None
                r[f"n{h}"] = x["n_signals"] if x is not None else 0
                r[f"m{h}"] = x.get("median_ret", np.nan) if x is not None else np.nan
                r[f"x{h}"] = x.get("excess_prob", np.nan) if x is not None else np.nan
                r[f"d{h}"] = x.get("mdd_median", np.nan) if x is not None else np.nan
            rows.append(r)
        t = pd.DataFrame(rows)
        L.append(md_table(t, ["mos", "n1", "m1", "m3", "m5", "m10", "x1", "x3", "x5", "d3"],
                          ["s", "int", "pct", "pct", "pct", "pct", "pct", "pct", "pct", "pct"],
                          ["매수 안전마진(이상)", "신호 횟수(1년)", "1년 중앙수익", "3년", "5년", "10년",
                           "S&P 초과확률 1년", "3년", "5년", "MDD 중앙(3년)"]))
        L.append("\n종목별/기간별 전체 통계(평균, 연환산, 수익확률, 초과수익률, MDD, 회복기간, 최악·최고 사례)는 `results/backtest_summary.csv`.\n")
    L.append("## 5. 적립식 전략 비교(동일 적립금, 배당 재투자, 대기 현금 무이자)\n")
    if len(agg):
        L.append(md_table(agg, ["strategy", "contributed", "final_value", "irr", "final_vs_spy_dca", "irr_minus_spy"],
                          ["s", "usd", "usd", "pct", "pct", "pct"],
                          ["전략", "누적 납입(가상단위)", "최종가치", "IRR", "최종가치 vs S&P500 적립", "IRR 차이"]))
    L.append("\n## 6. 비교용 ETF\n")
    if len(etf):
        L.append(md_table(etf, ["ticker", "price", "div_yield_ttm", "tr_ann_1y", "tr_ann_3y", "tr_ann_5y", "tr_ann_since_inception", "inception_in_data"],
                          ["s", "usd", "pct", "pct", "pct", "pct", "pct", "s"],
                          ["ETF", "현재가", "배당수익률(TTM)", "1년 연환산", "3년", "5년", "상장 후", "데이터 시작"]))
    L.append("""
## 7. 한계와 편향 (반드시 읽을 것)

- 생존편향/종목선택 편향: 분석 대상은 현재 보유 중인 종목이며, 과거에 탈락한 회사가 없다. 백테스트 수익률은 낙관적으로 편향돼 있다.
- 기간 한계: SEC XBRL 구조화 재무는 2009년경부터라 20년/30년 백테스트는 불가. 신호 구간은 5년 밴드 확보 이후부터이며 10년 보유 수익률 표본은 거의 없다.
- 표본 중복: 월별 신호가 겹치고 종목간 상관이 높아 독립 표본 수는 신호 횟수보다 훨씬 적다. 신호 횟수가 적은 종목은 신뢰도 낮음.
- 재무 지연: 연간(10-K) 값만 사용하므로 적정가가 최대 12개월 지연된 실적에 기반. 분기(TTM) 보정은 미구현.
- 가정은 사전 고정: 할인율 10/9/8%, 영구성장 2.5%, 성장 클립 0~10%(고정). 백테스트 결과를 보고 조정하지 않았다.
- 금융/보험/버크셔: FCF 모델 제외, 이익·장부가치 기반 근사. 합산비율, 보험영업이익, 버크셔 SOTP는 자동 수집 불가로 미반영.
- Forward PER, PEG는 Yahoo 컨센서스 값(감사되지 않음), 가용할 때만 표시.
- 생존편향이 결정적: 분석 대상은 지금 시점의 승자(애플, 엔비디아, 아마존 등)가 다수라 "개별주 무조건 적립"조차 S&P500을 크게 이겼다. 이 초과수익은 전략의 실력이 아니라 종목 선정 방식의 결과일 수 있다.
- 안전마진 필터의 가치는 "필터 없는 전체 매수(기준선)"와 비교해서만 판단한다(백테스트 표 첫 행). 절대 수익률로 판단하지 않는다.
- 수익률은 수정주가(배당 재투자, 분할 반영). S&P500 대용은 SPY 총수익률.
""")
    return "\n".join(L)
