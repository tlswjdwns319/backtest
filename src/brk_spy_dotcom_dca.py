import io,json
import pandas as pd
import numpy as np
import requests
import yfinance as yf
from pathlib import Path
start,end="2000-01-01","2026-01-01"
def price(t):
    s=yf.download(t,start=start,end=end,auto_adjust=True,progress=False,threads=False)["Close"].squeeze().dropna()
    s.index=pd.DatetimeIndex(s.index).tz_localize(None)
    if len(s)<6500 or s.index.has_duplicates or (s<=0).any(): raise ValueError(t+" incomplete")
    return s
b,s=price("BRK-B"),price("SPY")
if not b.index.equals(s.index) or s.index[-1]!=pd.Timestamp("2025-12-31"): raise ValueError("calendar mismatch")
r=requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXKOUS&cosd=1999-12-01&coed=2025-12-31",timeout=40);r.raise_for_status()
fx=pd.read_csv(io.StringIO(r.text),index_col=0,parse_dates=True)["DEXKOUS"]
fx=pd.to_numeric(fx,errors="coerce").dropna().sort_index()
ix=fx.index.get_indexer(s.index,method="pad")
if (ix<0).any() or ((s.index-fx.index[ix]).days>7).any(): raise ValueError("FX gap")
p=pd.DataFrame({"BRK-B":b,"SPY":s}).mul(fx.reindex(s.index,method="ffill"),axis=0)
if not np.isfinite(p.to_numpy()).all() or (p<=0).any().any(): raise ValueError("invalid data")
units=(10000/p).cumsum()
v=units*p
principal=pd.Series(np.arange(1,len(p)+1)*10000,index=p.index)
def report(group):
    d=group.index[-1]; invested=int(principal.loc[d])
    return {"date":str(d.date()),"principal":invested,**{t:{"value":round(float(v.loc[d,t])),"profit":round(float(v.loc[d,t]-invested)),"return_pct":round(float((v.loc[d,t]/invested-1)*100),4)} for t in p}}
annual=[report(g) for _,g in p.groupby(p.index.year)]
monthly=[report(g) for _,g in p.groupby(p.index.to_period("M"))]
year_only=[]
for y,g in p.groupby(p.index.year):
    val=(10000/g).sum()*g.iloc[-1]
    cost=len(g)*10000
    year_only.append({"year":int(y),"days":len(g),"principal":cost,**{t:{"value":round(float(val[t])),"return_pct":round(float((val[t]/cost-1)*100),4)} for t in p}})
out={"year_only":year_only,"days":len(p),"annual":annual,"monthly":monthly,"final":annual[-1],"annual_dca_value_wins":{t:sum(x[t]["value"]>x[other]["value"] for x in annual) for t,other in [("BRK-B","SPY"),("SPY","BRK-B")]},"sources":["Yahoo adjusted closes","FRED DEXKOUS"],"assumptions":"10000 KRW per US trading day at adjusted close, fractional units, dividend reinvestment proxy, previous available FX, no tax or fees"}
Path("results/brk_spy_dotcom_dca").mkdir(parents=True,exist_ok=True)
Path("results/brk_spy_dotcom_dca/report.json").write_text(json.dumps(out,indent=2))
p.to_csv("results/brk_spy_dotcom_dca/krw_prices.csv")
print(json.dumps({"final":out["final"],"annual":annual},indent=2))
