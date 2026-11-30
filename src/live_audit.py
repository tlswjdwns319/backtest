"""Prospective model signals; never orders. Entry is next available trading close."""
import json, math, os
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
from . import prices

ROOT=Path("research_history/live")
def save(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(x,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False)+"\n")
def main():
    now=pd.Timestamp.now(tz="UTC")
    rows=json.loads(Path("results/current_valuation.json").read_text())
    for r in rows:
        ticker=r["ticker"]
        mos=r.get("mos")
        if mos is None or not math.isfinite(mos): continue
        p=ROOT/"signals"/f"{now.date()}_{ticker}.json"
        if not p.exists():
            save(p,{"ticker":ticker,"observed_utc":now.isoformat(),"price_date":r["price_date"],"observed_price":r["price"],"fair_base":r["fair_base"],"mos":mos,"hypothesis": "discount_ge_20" if mos>=20 else "control","source_commit":os.getenv("GITHUB_SHA")})
    signals=[json.loads(p.read_text()) for p in sorted((ROOT/"signals").glob("*.json"))]
    cache="data/raw/px"
    histories={}
    for t in sorted({"SPY"}|{s["ticker"] for s in signals}):
        try: histories[t]=prices.load_price(t,cache)["Adj Close"]
        except Exception as e: print(t,str(e))
    out=[]
    for s in signals:
        t=s["ticker"]
        if t not in histories or "SPY" not in histories: continue
        joint=pd.concat([histories[t],histories["SPY"]],axis=1,join="inner").dropna()
        after=pd.Timestamp(s["observed_utc"]).tz_convert("America/New_York").tz_localize(None).normalize()
        eligible=joint.loc[joint.index>after]
        for days in (30,90,365,1095):
            row=dict(signal=s["observed_utc"],ticker=t,hypothesis=s["hypothesis"],days=days,status="pending")
            if len(eligible):
                entry=eligible.index[0]
                row["entry"]=str(entry.date())
                end=eligible.loc[eligible.index>=entry+pd.Timedelta(days=days)]
                if len(end):
                    ratio=end.iloc[0].to_numpy()/eligible.iloc[0].to_numpy()-1
                    row.update(status="matured",end=str(end.index[0].date()),ret=float(ratio[0]),benchmark=float(ratio[1]),excess=float(ratio[0]-ratio[1]))
            out.append(row)
    save(ROOT/"outcomes.json",out)
    print("signals",len(signals),"matured",sum(x["status"]=="matured" for x in out))
if __name__=="__main__": main()
