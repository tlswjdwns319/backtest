import io,json
from pathlib import Path
import pandas as pd
import numpy as np
import requests,yfinance as yf
start,end="2000-01-01","2026-01-01"
def data(t):
    d=yf.Ticker(t).history(start=start,end=end,auto_adjust=False,actions=True)
    d.index=d.index.tz_localize(None).normalize()
    if len(d)<6500 or d.index.has_duplicates or d.Close.isna().any(): raise ValueError(t)
    return d
b,s=data("BRK-B"),data("SPY")
if not b.index.equals(s.index) or len(s)!=6539: raise ValueError("calendar")
r=requests.get("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXKOUS&cosd=1999-12-01&coed=2025-12-31",timeout=45);r.raise_for_status()
fx=pd.read_csv(io.StringIO(r.text),index_col=0,parse_dates=True)["DEXKOUS"]
fx=pd.to_numeric(fx,errors="coerce").dropna().sort_index()
ix=fx.index.get_indexer(s.index,method="pad")
if (ix<0).any() or ((s.index-fx.index[ix]).days>7).any(): raise ValueError("FX gap")
p=pd.DataFrame({"brk":b.Close,"spy":s.Close,"spy_adjusted":s["Adj Close"],"div":s.Dividends,"fx":fx.reindex(s.index,method="ffill")})
if not np.isfinite(p.to_numpy()).all() or (p[["brk","spy","spy_adjusted","fx"]]<=0).any().any(): raise ValueError("data")
def sim(g):
    cost=len(g)*10000
    bu=(10000/(g.brk*g.fx)).cumsum()
    su=(10000/(g.spy*g.fx)).cumsum()
    # Yahoo Close and dividends are split-adjusted; ex-date purchases do not earn distribution.
    div_usd=su.shift(1,fill_value=0)*g["div"]
    brk=bu.iloc[-1]*g.brk.iloc[-1]*g.fx.iloc[-1]
    spy=su.iloc[-1]*g.spy.iloc[-1]*g.fx.iloc[-1]
    cash_usd=div_usd.sum()
    cash_krw=cash_usd*g.fx.iloc[-1]
    cash_converted=(div_usd*g.fx).sum()
    reinvest=(10000/(g.spy_adjusted*g.fx)).sum()*g.spy_adjusted.iloc[-1]*g.fx.iloc[-1]
    values={"BRK":brk,"SPY_price_only":spy,"SPY_cash_USD":spy+cash_krw,"SPY_cash_KRW":spy+cash_converted,"SPY_reinvest":reinvest}
    return {"principal":cost,"days":len(g),"dividend_USD":round(float(cash_usd),2),"dividend_cash_KRW_at_end":round(float(cash_krw)),"dividend_cash_converted_KRW":round(float(cash_converted)),**{k:{"value":round(float(v)),"return_pct":round(float((v/cost-1)*100),4)} for k,v in values.items()}}
out={"final":sim(p),"year_only":[{"year":int(y),**sim(g)} for y,g in p.groupby(p.index.year)],"assumptions":"daily close fractional buy KRW 10000, SPY dividends credited ex-date to prior shares, no interest taxes or fees, USD cash valued at ending FX or KRW converted ex-date, Yahoo split-adjusted Close and dividend data, FRED DEXKOUS"}
dest=Path("results/brk_spy_no_reinvest");dest.mkdir(parents=True,exist_ok=True)
(dest/"report.json").write_text(json.dumps(out,indent=2))
p.to_csv(dest/"daily_inputs.csv")
print(json.dumps(out,indent=2))
