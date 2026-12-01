"""전체 파이프라인: 수집 -> 적정가 -> 백테스트 -> 적립식 비교 -> 결과 저장.
AI API 호출 없음. 순수 Python 계산."""
import argparse
import json
import os
import sys
import traceback
from datetime import datetime, timezone

import numpy as np
import pandas as pd

from . import config as C
from . import backtest as B
from . import valuation as V
from . import report as R
from . import robustness as RB

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def load_live(cache):
    from . import sec, prices
    meta = {"sources": {"filings": "SEC EDGAR companyfacts (data.sec.gov), 10-K 최초 공시값",
                        "prices": "Yahoo Finance via yfinance (수정주가=배당·분할 반영)",
                        "forward": "Yahoo Finance info (애널리스트 컨센서스, 감사 안 된 보조 지표)"}}
    ciks = sec.cik_map()
    px, raw, info, errs = {}, {}, {}, {}
    names = C.TICKERS + C.ETFS + [C.BENCH]
    for t in names:
        try:
            px[t] = prices.load_price(t, os.path.join(cache, "px"))
        except Exception as e:  # noqa: BLE001
            errs[t] = f"price: {e}"
    cache_raw = {}
    for t in C.TICKERS:
        ck = C.COMPANY_KEY.get(t, t)
        try:
            if ck not in cache_raw:
                cik = ciks.get(ck.upper()) or ciks.get(ck.replace("-", ".").upper())
                if cik is None:
                    raise RuntimeError("CIK 매핑 실패")
                cache_raw[ck] = sec.extract(sec.fetch_facts(cik, os.path.join(cache, "sec")))
            raw[t] = cache_raw[ck]
        except Exception as e:  # noqa: BLE001
            errs[t] = errs.get(t, "") + f" sec: {e}"
        info[t] = prices.load_info(t)
    return dict(px=px, raw=raw, info=info, errors=errs, meta=meta)


def run(data, outdir):
    os.makedirs(outdir, exist_ok=True)
    px, raw, info = data["px"], data["raw"], data.get("info", {})
    errors = dict(data.get("errors", {}))
    if C.BENCH not in px:
        raise RuntimeError("SPY 가격이 없어 백테스트 불가")
    spy = px[C.BENCH]["Adj Close"]
    last_date = spy.index[-1]
    cur_rows, fw_all, strat_all, flows_all, metrics_rows, band_rows = [], [], [], {}, [], []
    val_store = {}

    for t in C.TICKERS:
        if t not in px or t not in raw:
            errors.setdefault(t, "데이터 없음")
            continue
        try:
            p = px[t]
            split_src = C.COMPANY_KEY.get(t, t)
            splits = px[split_src]["Stock Splits"] if split_src in px else p["Stock Splits"]
            splits = splits[splits > 0]
            ann = V.build_annual(raw[t], t, splits)
            dates = V.month_ends(p.index)
            if dates[-1] != p.index[-1]:
                dates = dates.append(pd.DatetimeIndex([p.index[-1]]))
            fin = t in C.FINANCIALS
            val = V.monthly_valuation(ann, p["Close"], dates, fin)
            val_store[t] = val
            hist = val.iloc[:-1] if len(val) > 1 else val
            fw = B.forward_table(t, hist, p["Adj Close"], spy)
            fw_all.append(fw)
            sdf, flows = B.strategy_table(t, hist, p["Adj Close"], spy)
            if len(sdf):
                strat_all.append(sdf)
                flows_all[t] = flows
            cur = val.iloc[-1]
            if cur["n_models"] < 3:
                last = ann.iloc[-1]
                errors[t + "_진단"] = f"유효 모델 {int(cur['n_models'])}/3, 최근 연간 행 결측 컬럼: " + ", ".join(
                    [c for c in ["eps_ps", "bv_ps", "fcf_ps", "eps3", "fcf3", "roe", "roe_q50", "eps_cagr5", "sh_adj", "shares", "equity", "ni", "eps"] if c in ann and not np.isfinite(last[c])])
            cur_rows.append(R.current_row(t, cur, ann, p, info.get(t, {})))
            metrics_rows.append(R.metrics_row(t, cur, ann, p, info.get(t, {})))
            band_rows.extend(R.band_stats(t, ann, p))
        except Exception as e:  # noqa: BLE001
            errors[t] = f"{e}\n{traceback.format_exc(limit=3)}"

    cur_df = pd.DataFrame(cur_rows)
    met_df = pd.DataFrame(metrics_rows)
    fw_df = pd.concat([f for f in fw_all if len(f)], ignore_index=True) if any(len(f) for f in fw_all) else pd.DataFrame()
    summ = B.summarize(fw_df, last_date) if len(fw_df) else pd.DataFrame()
    strat = pd.concat(strat_all, ignore_index=True) if strat_all else pd.DataFrame()
    agg = B.aggregate_strategies(flows_all) if flows_all else pd.DataFrame()
    etf = R.etf_table(px)
    rank = R.make_ranking(cur_df, summ)

    sig_cols = ["close", "fair_cons", "fair_base", "fair_opt", "mos", "n_models"]
    sigs = pd.concat([v[sig_cols].assign(ticker=t) for t, v in val_store.items()]).reset_index(names="date") \
        if val_store else pd.DataFrame()

    def save(df, name):
        if len(df):
            df.to_csv(os.path.join(outdir, name + ".csv"), index=False, float_format="%.6g")
            df.to_json(os.path.join(outdir, name + ".json"), orient="records", force_ascii=False,
                       date_format="iso", indent=1)
    save(rank, "ranking")
    save(cur_df, "current_valuation")
    save(met_df, "current_metrics")
    save(summ, "backtest_summary")
    save(fw_df, "backtest_signals_forward")
    save(sigs, "monthly_fair_value")
    save(strat, "strategy_compare")
    save(agg, "strategy_compare_pooled")
    try:
        rob = RB.run(fw_df, C.THRESHOLDS, C.HORIZONS)
    except Exception as e:  # noqa: BLE001
        rob = pd.DataFrame()
        errors["robustness"] = f"{e}"
    save(rob, "robustness")
    save(etf, "etf_compare")
    save(pd.DataFrame(band_rows), "valuation_bands")

    meta = dict(data.get("meta", {}))
    meta.update(run_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                price_date=str(last_date.date()), errors=errors,
                signal_range=[str(sigs.loc[sigs["mos"].notna(), "date"].min().date()), str(sigs["date"].max().date())] if len(sigs) and sigs["mos"].notna().any() else None,
                n_tickers_ok=len(cur_df), config={k: getattr(C, k) for k in
                                                  ["SCEN", "G_TERM", "G0_CLIP", "G_CAP", "FADE_YEARS", "FIN_G",
                                                   "BAND_WINDOWS", "BAND_MIN", "MIN_MODELS", "THRESHOLDS",
                                                   "HORIZONS", "GATE"]})
    with open(os.path.join(outdir, "run_meta.json"), "w") as f:
        json.dump(meta, f, ensure_ascii=False, indent=1, default=str)
    with open(os.path.join(outdir, "REPORT.md"), "w") as f:
        f.write(R.build_report(rank, cur_df, summ, strat, agg, etf, meta))
        f.write("\n" + RB.markdown(rob))
    return meta


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=os.path.join(ROOT, "results"))
    ap.add_argument("--cache", default=os.path.join(ROOT, "data", "raw"))
    a = ap.parse_args()
    data = load_live(a.cache)
    # Fingerprint actual loaded inputs, code, and numerical dependencies.
    import hashlib
    from pathlib import Path
    h = hashlib.sha256()
    for path in sorted(Path(__file__).parent.glob("*.py")):
        h.update(path.name.encode()); h.update(path.read_bytes())
    h.update((pd.__version__ + np.__version__).encode())
    for key in ("px", "raw"):
        for ticker, obj in sorted(data[key].items()):
            h.update((key+ticker).encode())
            for name, frame in sorted(obj.items()) if isinstance(obj, dict) else [("frame", obj)]:
                h.update(name.encode()); h.update(frame.to_csv().encode())
    h.update(json.dumps(data.get("info", {}), sort_keys=True, default=str).encode())
    h.update(json.dumps(data.get("errors", {}), sort_keys=True, default=str).encode())
    fingerprint = h.hexdigest()
    manifest = Path(a.out) / "calculation_cache.json"
    outputs = ["current_valuation.csv", "current_metrics.csv", "backtest_summary.csv", "backtest_signals_forward.csv", "monthly_fair_value.csv", "strategy_compare.csv", "robustness.csv", "ranking.csv", "REPORT.md", "run_meta.json"]
    def filehash(name):
        return hashlib.sha256((Path(a.out)/name).read_bytes()).hexdigest()
    reuse = False
    if manifest.exists() and os.getenv("FORCE_RECALC") != "1":
        m = json.loads(manifest.read_text())
        reuse = m.get("key")==fingerprint and set(m.get("outputs",{}))==set(outputs) and all((Path(a.out)/n).exists() and filehash(n)==m["outputs"][n] for n in outputs)
    if reuse:
        meta = json.loads((Path(a.out)/"run_meta.json").read_text())
        print("Identical inputs: reusing verified calculation")
    else:
        meta = run(data, a.out)
        if meta["n_tickers_ok"] >= 10 and all((Path(a.out)/n).exists() for n in outputs):
            manifest.write_text(json.dumps({"key":fingerprint,"outputs":{n:filehash(n) for n in outputs}},indent=2))
    print(json.dumps({k: meta[k] for k in ["price_date", "n_tickers_ok", "signal_range", "errors"]},
                     ensure_ascii=False, indent=1, default=str))
    if meta["n_tickers_ok"] < 10:
        sys.exit("정상 계산된 종목이 10개 미만: 실패 처리")


if __name__ == "__main__":
    main()
