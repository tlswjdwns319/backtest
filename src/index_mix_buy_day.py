"""Daily purchase timing study. Actual ETF is new; use disclosed investable proxies."""
import calendar
import json
from pathlib import Path
import numpy as np
import pandas as pd
import yfinance as yf

OUT=Path("results/index_mix_buy_day")
W=np.array([.4,.4,.2])
# QQQ and SCHD include their own expenses; no synthetic daily dividend proxy.
def load(symbol,start,end):
    h=yf.Ticker(symbol).history(start=start,end=end,auto_adjust=True)
    x=h["Close"].dropna()
    x.index=x.index.tz_localize(None).normalize()
    if x.empty or x.index.has_duplicates or (x<=0).any():
        raise ValueError("Bad series: "+symbol)
    return x.rename(symbol)
def run(prices,start,end):
    x=prices.loc[start:end]
    dates=x.index
    months=pd.period_range(pd.Timestamp(start),pd.Timestamp(end),freq="M")
    # Complete calendar months only. All rules receive one equal deposit each month.
    schedules={}
    for day in range(1,31):
        buys=[]
        for m in months:
            target=m.start_time+pd.Timedelta(days=min(day,calendar.monthrange(m.year,m.month)[1])-1)
            i=dates.searchsorted(target)
            if i>=len(dates): i=len(dates)-1
            # Late-month weekends: next trading session, except common terminal liquidation.
            buys.append(dates[i])
        schedules[day]=pd.Series(buys).value_counts().to_dict()
    daily={}
    for m in months:
        sessions=dates[dates.to_period("M")==m]
        if not len(sessions): raise RuntimeError("No sessions in "+str(m))
        for d in sessions: daily[d]=1/len(sessions)
    schedules["daily"]=daily
    results=[]
    for day,buys in schedules.items():
        h=np.zeros(3); prev=None
        for d,row in x.iterrows():
            p=row.to_numpy(float)
            if prev is not None: h*=p/prev
            h+=buys.get(d,0)*100*W
            # All rules rebalance on same last US session of December.
            i=dates.get_loc(d)
            if d.month==12 and (i==len(dates)-1 or dates[i+1].year!=d.year):
                h=h.sum()*W
            prev=p
        principal=len(months)*100
        results.append(dict(day=day,months=len(months),principal=principal,final=float(h.sum()),return_pct=float((h.sum()/principal-1)*100)))
    return sorted(results,key=lambda a:(-a["final"],str(a["day"])))
def main():
    OUT.mkdir(parents=True,exist_ok=True)
    start="2011-12-01"; end="2026-01-01"
    p=pd.concat([load(s,start,end) for s in ["SPY","QQQ","SCHD"]],axis=1,join="inner")
    fx=load("KRW=X",start,end).reindex(p.index,method="ffill",tolerance=pd.Timedelta(days=5))
    if fx.isna().any(): raise RuntimeError("Missing FX")
    p=p.mul(fx,axis=0)
    if len(p)<3400: raise RuntimeError("Insufficient common daily data")
    p.to_csv(OUT/"daily_krw_inputs.csv",float_format="%.10g")
    windows={}
    for a,b in [("2012-01-01","2025-12-31"),("2012-01-01","2018-12-31"),("2019-01-01","2025-12-31"),("2020-01-01","2025-12-31")]:
        windows[a+"/"+b]=run(p,a,b)
    result={"sources":["Yahoo adjusted SPY","Yahoo adjusted QQQ","Yahoo adjusted SCHD","Yahoo USDKRW"],"weights":[.4,.4,.2],"purchase":"US close, next US trading day; nonexistent calendar dates clipped to month end; terminal orders clipped to last trading session","annual_rebalance":True,"limitations":["Proxy portfolio, not live Korean ETF","No tax or additional Korean ETF fees","FX close may not coincide with US equity close","No 30-year SCHD history; no invented daily proxies","Contribution dates differ; cash interest excluded"],"windows":windows}
    (OUT/"report.json").write_text(json.dumps(result,indent=2,allow_nan=False))
    print(json.dumps({k:v[:5] for k,v in windows.items()},indent=2))
if __name__=="__main__": main()
