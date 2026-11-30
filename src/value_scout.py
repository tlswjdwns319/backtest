"""Current-universe quality/value discovery, not a point-in-time universe backtest."""
import concurrent.futures as cf
import datetime as dt
import json
import math
import time
from pathlib import Path
import pandas as pd
import yfinance as yf
import requests

OUT=Path("results/value_scout")
def universe():
    # Current constituents only; never label this a historical universe.
    from io import StringIO
    try:
        response=requests.get("https://en.wikipedia.org/wiki/List_of_S%26P_500_companies",headers={"User-Agent":"ValueScoutResearch/1.0 (public index research)"},timeout=30)
        response.raise_for_status()
        us=pd.read_html(StringIO(response.text))[0]
        source="Wikipedia S&P500 list"
    except Exception:
        response=requests.get("https://raw.githubusercontent.com/datasets/s-and-p-500-companies/main/data/constituents.csv",timeout=30)
        response.raise_for_status()
        us=pd.read_csv(StringIO(response.text))
        source="datasets/s-and-p-500-companies (secondary current constituents)"
    print("US universe source:",source,flush=True)
    tickers=[(str(r.Symbol).replace(".","-"),str(r.Security),"US") for r in us.itertuples()]
    from pykrx import stock
    day=dt.date.today()
    kr=[]
    for offset in range(10):
        date=(day-dt.timedelta(days=offset)).strftime("%Y%m%d")
        try:
            codes=stock.get_index_portfolio_deposit_file("1028",date)
            if len(codes)>=190:
                kr=[(str(c)+".KS",str(c),"KR") for c in codes]
                break
        except Exception:
            pass
    if not 490<=len(tickers)<=510 or not 190<=len(kr)<=210:
        raise RuntimeError(f"Universe coverage invalid: US={len(tickers)}, KR={len(kr)}")
    return tickers+kr

def number(v):
    try:
        x=float(v)
        return x if math.isfinite(x) else None
    except (TypeError,ValueError):
        return None

def score(row):
    pe,roe,g,de,fcf=[row[k] for k in ("pe","roe","growth","de","fcf_yield")]
    if any(x is None for x in (pe,roe,g,de,fcf)) or pe<=0 or fcf<=0 or roe<=0 or g<0:
        return None
    # Preliminary 80-point nonfinancial score. Historical evidence is NOT awarded here.
    return round(30*max(0,min(1,(25-pe)/15))+
                 20*max(0,min(1,roe/.20))+
                 15*max(0,min(1,g/.15))+
                 15*max(0,min(1,(200-de)/150)),2)

def inspect(item):
    symbol,name,market=item
    try:
        t=yf.Ticker(symbol)
        i=t.info
        price=number(i.get("regularMarketPrice") or i.get("currentPrice"))
        cap=number(i.get("marketCap")); fcf=number(i.get("freeCashflow"))
        row=dict(ticker=symbol,name=i.get("longName") or name,market=market,
                 currency=i.get("currency"),price=price,sector=i.get("sector"),
                 pe=number(i.get("trailingPE")),pb=number(i.get("priceToBook")),
                 roe=number(i.get("returnOnEquity")),growth=number(i.get("revenueGrowth")),
                 de=number(i.get("debtToEquity")),fcf_yield=fcf/cap if cap and fcf is not None else None,
                 financial_date=i.get("mostRecentQuarter"),quote_epoch=i.get("regularMarketTime"),
                 source="Yahoo Finance snapshot",status="screen_only")
        if not price or row["currency"]!=("USD" if market=="US" else "KRW"):
            raise ValueError("missing quote or incorrect currency")
        if row["sector"] in ("Financial Services","Financials","Real Estate") or not row["sector"]:
            row.update(score80=None,status="sector_model_required")
        else:
            row["score80"]=score(row)
            if row["score80"] is None: row["status"]="quality_or_data_gate_failed"
        return row
    except Exception as e:
        return dict(ticker=symbol,name=name,market=market,status="data_error",error=str(e)[:300])

def main():
    OUT.mkdir(parents=True,exist_ok=True)
    items=universe()
    with cf.ThreadPoolExecutor(max_workers=4) as ex:
        rows=list(ex.map(inspect,items))
    results={}
    for market in ("US","KR"):
        subset=[r for r in rows if r["market"]==market]
        eligible=sorted([r for r in subset if r.get("score80") is not None],key=lambda r:r["score80"],reverse=True)
        results[market]={"universe":len(subset),"priced":sum(bool(r.get("price")) for r in subset),
            "eligible":len(eligible),"shortlist":eligible[:10],
            "verified_buy_candidates":[]}
    meta={"run_utc":dt.datetime.now(dt.timezone.utc).isoformat(),"markets":results,
          "limitations":["Current constituents only","Snapshot financials are not point-in-time historical data",
           "No DCF or 20-point backtest score yet","Financials and real estate require sector models",
           "Shortlist is research only, not a buy signal"]}
    (OUT/"screen.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2,allow_nan=False))
    pd.DataFrame(rows).to_csv(OUT/"universe.csv",index=False)
    print(json.dumps(meta,ensure_ascii=False,indent=2))
    if any(m["priced"]<.8*m["universe"] for m in results.values()):
        raise RuntimeError("Insufficient market coverage; do not use shortlist")
if __name__=="__main__": main()
