"""결과 자동 검산 + 한 장짜리 요약(results/STATUS.md). 사람이/AI가 로그나 긴 CSV를 읽지 않아도 되게 한다."""
import json
import os
import sys

import numpy as np
import pandas as pd

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main(res=os.path.join(ROOT, "results")):
    fails, warns = [], []
    meta = json.load(open(os.path.join(res, "run_meta.json")))
    rank = pd.read_csv(os.path.join(res, "ranking.csv"))
    summ = pd.read_csv(os.path.join(res, "backtest_summary.csv"))
    if meta.get("errors"):
        warns.append(f"수집/계산 오류 종목: {', '.join(meta['errors'])}")
    # 불변식 검산
    mos = (rank["fair_base"] - rank["price"]) / rank["fair_base"] * 100
    if ((mos - rank["mos"]).abs() > 1e-4 * (1 + rank["mos"].abs())).any():
        fails.append("안전마진 공식 불일치")
    up = (rank["fair_base"] / rank["price"] - 1) * 100
    if ((up - rank["upside"]).abs() > 1e-4 * (1 + rank["upside"].abs())).any():
        fails.append("상승여력 공식 불일치")
    inv = rank[(rank["fair_cons"] > rank["fair_base"]) | (rank["fair_base"] > rank["fair_opt"])]
    if len(inv):
        warns.append("보수>기준 또는 기준>낙관 역전: " + ", ".join(inv["ticker"]))
    if (rank["price"] <= 0).any() or (rank["fair_base"] <= 0).any():
        fails.append("0 이하 가격/적정가 존재")
    ex = rank[rank["mos"].abs() > 150]
    if len(ex):
        warns.append("안전마진 절대값 150% 초과(데이터 점검): " + ", ".join(ex["ticker"]))
    if len(rank) < 10:
        fails.append("정상 종목 10개 미만")
    pool = summ[(summ.scope == "POOL") & (summ.window == "max") & (summ.horizon == 3)]
    L = [f"# STATUS (자동 생성)", f"- 가격 기준일 {meta.get('price_date')} / 실행 UTC {meta.get('run_utc')}",
         f"- 정상 종목 {len(rank)}/{meta.get('n_tickers_ok')} / 신호 구간 {meta.get('signal_range')}",
         f"- 검산: {'실패 ' + '; '.join(fails) if fails else '통과'}"]
    L += [f"- 경고: {w}" for w in warns]
    L.append("\n## 순위(안전마진 높은 순)")
    for _, r in rank.iterrows():
        L.append(f"{int(r['rank']):>2}. {r['ticker']:<6} 현재 {r['price']:.2f} 기준적정 {r['fair_base']:.2f} "
                 f"안전마진 {r['mos']:.1f}% | {r['verdict']}")
    L.append("\n## 풀링 백테스트 3년 보유(구간별 신호수 / 초과확률 / 초과수익중앙)")
    for _, r in pool.iterrows():
        lab = "전체(필터없음)" if int(r["mos_thr"]) == -999 else f"MOS>={int(r['mos_thr'])}%"
        L.append(f"{lab}: n={int(r['n_signals'])} 초과확률="
                 f"{r.get('excess_prob', np.nan):.0%} 초과중앙={r.get('median_excess', np.nan):.1%}")
    open(os.path.join(res, "STATUS.md"), "w").write("\n".join(L) + "\n")
    print("\n".join(L[:4]))
    if fails:
        sys.exit("검산 실패: " + "; ".join(fails))


if __name__ == "__main__":
    main(*sys.argv[1:])
