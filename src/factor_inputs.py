"""Historical factor inputs; no today's ratios joined to past returns."""
import json
from pathlib import Path
import numpy as np
import pandas as pd
from . import sec, config as C, prices

def asof(raw,key,end,date):
    x=raw.get(key)
    if x is None or end not in x.index:return np.nan
    row=x.loc[end]
    return float(row.val) if row.filed<date else np.nan

def features(raw,dates,close,splits,ticker):
    out=[]
    for d in dates:
        eligible=raw["ni"][raw["ni"].filed<d]
        if eligible.empty:continue
        e=eligible.index.max()
        if (d-e).days>550:continue
        old=e-pd.DateOffset(years=1)
        prev=eligible.index[(abs(eligible.index-old).days<=45)]
        prev=prev.max() if len(prev) else None
        val=lambda key:asof(raw,key,e,d)
        before=lambda key:asof(raw,key,prev,d) if prev is not None else np.nan
        # Share denominators are adjusted to the same split basis as the saved prices.
        fac=float(splits[(splits.index>raw["ni"].loc[e,"filed"]) & (splits>0)].prod())
        sh=val("shares")*fac*C.CLASS_RATIO.get(ticker,1)
        px=close.get(d,np.nan); cap=px*sh
        ni=val("ni"); eq=val("equity"); debt=val("debt"); cash=val("cash")
        pretax=val("pretax"); tax=val("tax"); op=val("opinc")
        capital=eq+debt-cash
        avg=(capital+before("equity")+before("debt")-before("cash"))/2
        ratio=lambda a,b:a/b if np.isfinite(a) and np.isfinite(b) and b>0 else np.nan
        # Dividend/share split adjustment is based on each original filing date.
        def adjdiv(end):
            v=asof(raw,"divps",end,d)
            if not np.isfinite(v):return np.nan
            filed=raw["divps"].loc[end,"filed"]
            return v/float(splits[(splits.index>filed)&(splits>0)].prod())
        tr=ratio(tax,pretax)
        roic=ratio(op*(1-tr),avg) if 0<=tr<=.6 else np.nan
        out.append(dict(ticker=ticker,date=d,per=ratio(cap,ni),roic=roic if ticker not in C.FINANCIALS else np.nan,buyback_yield=ratio(val("buyback"),cap),div_growth=ratio(adjdiv(e),adjdiv(prev))-1 if prev is not None else np.nan,debt_growth=ratio(debt,before("debt"))-1))
    return out

def main():
    f=pd.read_csv("results/backtest_signals_forward.csv",parse_dates=["date"])
    m=pd.read_csv("results/monthly_fair_value.csv",parse_dates=["date"])
    ciks=sec.cik_map(); rows=[]; errors={}
    for t,g in f[(f.h==1)&(f.ticker!="GOOGL")].groupby("ticker"):
        try:
            # Multiple share classes make market-cap ratios unreliable; exclude.
            if t in ("BRK.B","BRK-B","GOOG","GOOGL"):raise ValueError("multi-class capitalization excluded")
            ck=C.COMPANY_KEY.get(t,t); cik=ciks.get(ck.upper()) or ciks.get(ck.replace("-",".").upper())
            if cik is None:raise ValueError("No CIK")
            raw=sec.extract(sec.fetch_facts(cik,"data/raw/sec"))
            p=prices.load_price(ck,"data/raw/px")
            dates=pd.DatetimeIndex(g.date.unique()).sort_values()
            close=m[m.ticker==t].set_index("date").close
            rows.extend(features(raw,dates,close,p["Stock Splits"],t))
        except Exception as e:errors[t]=str(e)
    if not rows: raise RuntimeError('No historical factor observations; preserve previous results')
    out=Path("results/advanced_research");out.mkdir(parents=True,exist_ok=True)
    cols=["ticker","date","per","roic","buyback_yield","div_growth","debt_growth"]
    frame=pd.DataFrame(rows,columns=cols)
    if frame.duplicated(["ticker","date"]).any(): raise RuntimeError("Duplicate factor inputs")
    frame=frame.sort_values(["ticker","date"])
    frame.to_csv(out/"factor_inputs.csv",index=False,float_format="%.10g")
    (out/"factor_coverage.json").write_text(json.dumps({"rows":len(rows),"errors":errors,"method":"SEC first annual filings, each field filed strictly before signal, gross repurchases not net issuance, approximate ROIC excluding financials, long-term debt only"},indent=2))
    print("Factor observations",len(rows),"errors",errors)
if __name__=="__main__":main()
