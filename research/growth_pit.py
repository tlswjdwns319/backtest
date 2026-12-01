"""Evaluate a predeclared growth screen on externally audited point-in-time cohorts."""
import argparse
import json
from pathlib import Path
import pandas as pd
import numpy as np

FEATURES = ["revenue_growth", "gross_margin", "operating_margin", "fcf_margin", "sales_multiple"]
RULE = {"revenue_growth": .25, "gross_margin": .45, "operating_margin": .05, "fcf_margin": 0., "sales_multiple": 12.}
def screen(d):
    return ((d.revenue_growth >= .25) & (d.gross_margin >= .45) &
            (d.operating_margin >= .05) & (d.fcf_margin >= 0) &
            (d.sales_multiple > 0) & (d.sales_multiple <= 12))
def evaluate(d):
    return dict(n=len(d), two_x=float((d.total_multiple >= 2).mean()),
                five_x=float((d.total_multiple >= 5).mean()),
                ten_x=float((d.total_multiple >= 10).mean()),
                loss=float((d.total_multiple < 1).mean()),
                beat_spy=float((d.total_multiple > d.spy_multiple).mean()),
                median_multiple=float(d.total_multiple.median()))
def run(history, current, manifest, out):
    # A manifest is necessary provenance, not independent proof of completeness.
    m=json.loads(Path(manifest).read_text())
    for key in ["universe_source","returns_source","filings_source","coverage_audit"]:
        if not m.get(key): raise ValueError("missing provenance: "+key)
    if m.get("includes_delistings") is not True: raise ValueError("delisting coverage required")
    h=pd.read_csv(history,parse_dates=["signal_date","available_date","entry_date","end_date"])
    c=pd.read_csv(current,parse_dates=["signal_date","available_date"])
    for d in (h,c):
        if d.duplicated(["security_id","signal_date"]).any(): raise ValueError("duplicate security/date")
        if d[["signal_date","available_date"]].isna().any().any() or (d.available_date>d.signal_date).any(): raise ValueError("invalid information date")
        if not np.isfinite(d[FEATURES].to_numpy(dtype=float)).all(): raise ValueError("missing features; audit coverage rather than silently drop")
    if h[["entry_date","end_date","total_multiple","spy_multiple"]].isna().any().any(): raise ValueError("unresolved outcomes")
    if (h.entry_date<=h.signal_date).any() or (h.end_date<h.entry_date+pd.DateOffset(years=5)-pd.Timedelta(days=7)).any(): raise ValueError("invalid five-year window; terminal proceeds must be carried forward")
    if not np.isfinite(h[["total_multiple","spy_multiple"]]).all().all() or (h.total_multiple<0).any() or (h.spy_multiple<=0).any(): raise ValueError("invalid returns")
    train=h[h.end_date<pd.Timestamp("2016-01-01")]
    test=h[(h.signal_date>=pd.Timestamp("2016-01-01"))&(h.signal_date<pd.Timestamp("2021-01-01"))]
    if train.empty or test.empty: raise ValueError("missing separated cohorts")
    if not h.get("delisted_during_horizon",pd.Series(False,index=h.index)).astype(str).str.lower().isin(["true","1"]).any(): raise ValueError("no observed delisting cases")
    selected=test[screen(test)]
    if selected.empty: raise ValueError("no qualifying historical samples")
    base=evaluate(test); result=evaluate(selected)
    # Repeated security observations are not independent. Require distinct issuers.
    n=selected.security_id.nunique()
    gate=n>=100 and result["beat_spy"]>=.55 and result["ten_x"]>base["ten_x"] and result["median_multiple"]>base["median_multiple"]
    if c.signal_date.nunique()!=1 or c.signal_date.min()<=test.end_date.max(): raise ValueError("current cohort must postdate validation")
    candidates=c[screen(c)].copy()
    candidates["score"]=sum(candidates[f].rank(pct=True,ascending=(f!="sales_multiple")) for f in FEATURES)/len(FEATURES)
    candidates=candidates.sort_values(["score","security_id"],ascending=[False,True])
    report={"rule":RULE,"train":evaluate(train),"validation_baseline":base,"validation_screen":result,"unique_selected_securities":n,"screen_gate":bool(gate),"winner":candidates.iloc[0][["security_id","ticker","score"]].to_dict() if gate and not candidates.empty else None,"provenance":m,"warning":"Input universe completeness requires independent audit. Descriptive statistics, not independent-trial inference."}
    Path(out).parent.mkdir(parents=True,exist_ok=True)
    Path(out).write_text(json.dumps(report,indent=2,default=str))
    return report
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("history","current","manifest","out"): p.add_argument("--"+k,required=True)
    print(json.dumps(run(**vars(p.parse_args())),indent=2,default=str))
