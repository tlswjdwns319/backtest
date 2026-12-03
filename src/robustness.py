"""신호 통계의 신뢰도 점검. 적정가 가정(config)은 건드리지 않고, 이미 나온 선행수익표만 다시 평가한다.
- 겹치는 신호 제거: 같은 종목에서 보유기간만큼 떨어진 신호만 독립 표본으로 인정
- 종목 단위 부트스트랩: 종목을 복원추출해 초과확률/초과수익 중앙값의 신뢰구간 산출
- 한 종목 빼기: 한 종목을 뺄 때마다 결과가 얼마나 흔들리는지
- 승자 종목 제외: 이미 크게 오른 종목을 빼도 남는지(생존편향 점검)
- 국면 분할: 2020 이전/이후
수치는 모두 입력 표에서 계산하고, 표본이 부족하면 N/A로 둔다."""
import numpy as np
import pandas as pd

MEGA_WINNERS = {"NVDA", "AAPL", "MSFT", "AMZN", "GOOG", "GOOGL"}
MIN_INDEPENDENT = 30
BOOT_N = 2000
SEED = 20261201


def independent(fw, h):
    """종목별로 신호 시점을 h년 이상 띄운 부분집합(탐욕 선택)."""
    keep = []
    for _, g in fw[fw["h"] == h].sort_values("date").groupby("ticker"):
        last = None
        for i, d in zip(g.index, g["date"]):
            if last is None or d >= last + pd.DateOffset(years=h):
                keep.append(i)
                last = d
    return fw.loc[keep]


def _stats(s):
    if len(s) == 0:
        return dict(n=0, excess_prob=np.nan, median_excess=np.nan)
    return dict(n=len(s), excess_prob=float((s["excess"] > 0).mean()), median_excess=float(s["excess"].median()))


def boot_ci(s, n_boot=BOOT_N, seed=SEED):
    """종목 단위 클러스터 부트스트랩. 종목이 3개 미만이면 N/A."""
    tick = s["ticker"].unique()
    if len(tick) < 3:
        return dict(prob_lo=np.nan, prob_hi=np.nan, med_lo=np.nan, med_hi=np.nan)
    rng = np.random.default_rng(seed)
    groups = {t: g["excess"].to_numpy() for t, g in s.groupby("ticker")}
    probs, meds = [], []
    for _ in range(n_boot):
        pick = rng.choice(tick, size=len(tick), replace=True)
        x = np.concatenate([groups[t] for t in pick])
        probs.append((x > 0).mean())
        meds.append(np.median(x))
    return dict(prob_lo=float(np.quantile(probs, .05)), prob_hi=float(np.quantile(probs, .95)),
                med_lo=float(np.quantile(meds, .05)), med_hi=float(np.quantile(meds, .95)))


def evaluate(fw, thr, h, exclude=frozenset({"GOOG"})):
    """threshold 이상 안전마진 신호에 대한 견고성 지표 한 줄."""
    base = fw[(~fw["ticker"].isin(exclude)) & (fw["mos"] >= thr) & (fw["h"] == h)]
    row = dict(mos_thr=thr, horizon=h, **{f"all_{k}": v for k, v in _stats(base).items()})
    ind = independent(base.assign(h=h), h) if len(base) else base
    row.update({f"indep_{k}": v for k, v in _stats(ind).items()})
    row.update(boot_ci(ind))
    # 한 종목 빼기 (독립 표본 기준)
    loo = [_stats(ind[ind["ticker"] != t])["excess_prob"] for t in ind["ticker"].unique()] if len(ind) else []
    loo = [x for x in loo if np.isfinite(x)]
    row["loo_prob_min"] = float(min(loo)) if loo else np.nan
    row["loo_prob_max"] = float(max(loo)) if loo else np.nan
    nw = ind[~ind["ticker"].isin(MEGA_WINNERS)]
    row.update({f"nowinners_{k}": v for k, v in _stats(nw).items()})
    for name, part in (("pre2020", ind[ind["date"] < "2020-01-01"]), ("post2020", ind[ind["date"] >= "2020-01-01"])):
        row.update({f"{name}_{k}": v for k, v in _stats(part).items()})
    row["n_tickers_indep"] = int(ind["ticker"].nunique()) if len(ind) else 0
    # 판정: 독립 표본 충분 + 신뢰구간 하한이 50% 초과 + 승자 제외해도 50% 초과 + 초과수익 중앙값 양수
    ok = (row["indep_n"] >= MIN_INDEPENDENT and np.isfinite(row["prob_lo"]) and row["prob_lo"] > 0.5
          and np.isfinite(row["nowinners_excess_prob"]) and row["nowinners_n"] >= 15
          and row["nowinners_excess_prob"] > 0.5 and row["indep_median_excess"] > 0)
    row["robust_pass"] = bool(ok)
    row["reason"] = "통과" if ok else _why(row)
    return row


def _why(r):
    why = []
    if r["indep_n"] < MIN_INDEPENDENT:
        why.append(f"독립 표본 {r['indep_n']}개(기준 {MIN_INDEPENDENT})")
    if not (np.isfinite(r["prob_lo"]) and r["prob_lo"] > 0.5):
        why.append("종목 부트스트랩 하한이 50% 이하 또는 계산 불가")
    if not (np.isfinite(r["nowinners_excess_prob"]) and r["nowinners_n"] >= 15 and r["nowinners_excess_prob"] > 0.5):
        why.append("승자 종목 제외 시 우위 없음 또는 표본 부족")
    if not r["indep_median_excess"] > 0:
        why.append("초과수익 중앙값이 양수 아님")
    return "; ".join(why) or "기준 미달"


def run(fw, thresholds, horizons):
    if fw is None or len(fw) == 0:
        return pd.DataFrame()
    return pd.DataFrame([evaluate(fw, t, h) for t in thresholds for h in horizons])


def markdown(df):
    if df is None or len(df) == 0:
        return "## 견고성 점검\n\n입력 없음(N/A)\n"
    d = df[df["horizon"] == 3]
    L = ["## 견고성 점검 (3년 보유, 종목 단위 부트스트랩 90% 구간)", "",
         "전체 표본은 신호가 월마다 겹쳐서 독립이 아니다. 아래는 종목별로 3년 이상 떨어진 신호만 센 값이다.",
         "종목 목록이 현재 보유 종목이라 생존편향이 남아 있다. 이 표를 통과해도 매수 지시가 아니라 참고용이다.", "",
         "| 안전마진 | 전체 신호 | 독립 표본 | 독립 초과확률 | 부트스트랩 구간 | 승자 제외 | 판정 |", "|---|---|---|---|---|---|---|"]
    f = lambda x: "N/A" if not np.isfinite(x) else f"{x:.0%}"
    for _, r in d.iterrows():
        L.append(f"| {int(r['mos_thr'])}% 이상 | {int(r['all_n'])} | {int(r['indep_n'])} | {f(r['indep_excess_prob'])} | "
                 f"{f(r['prob_lo'])}~{f(r['prob_hi'])} | {f(r['nowinners_excess_prob'])} (n={int(r['nowinners_n'])}) | "
                 f"{'통과' if r['robust_pass'] else '미달: ' + r['reason']} |")
    return "\n".join(L) + "\n"
