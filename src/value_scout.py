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
def universe(market):
    if market == "US":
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
        if not 490<=len(tickers)<=510:
            raise RuntimeError(f"Invalid US universe: {len(tickers)}")
        return tickers,source
    from pykrx import stock
    day=dt.date.today()
    for offset in range(10):
        date=(day-dt.timedelta(days=offset)).strftime("%Y%m%d")
        try:
            codes=stock.get_index_portfolio_deposit_file("1028",date)
            if 190<=len(set(codes))<=210:
                return [(str(c)+".KS",str(c),"KR") for c in sorted(set(codes))], "KRX index 1028 "+date
        except Exception as e:
            print("KRX attempt:",date,str(e)[:120],flush=True)
    # ETF holdings are a proxy, not certified index membership. Fail closed if incomplete.
    from io import StringIO
    url="https://finance.naver.com/sise/entryJongmok.naver"
    codes={}
    for page in range(1,26):
        response=requests.get(url,params={"type":"KPI200","page":page},headers={"User-Agent":"Mozilla/5.0"},timeout=20)
        response.raise_for_status()
        from bs4 import BeautifulSoup
        soup=BeautifulSoup(response.content,"html.parser")
        for link in soup.select('table.type_1 a[href*="code="]'):
            import re
            match=re.search(r"code=(\d{6})(?:&|$)",link.get("href",""))
            if match: codes[match.group(1)]=link.get_text(strip=True)
        if len(codes)>=200: break
    if not 190<=len(codes)<=210:
        raise RuntimeError(f"Invalid KR fallback coverage: {len(codes)}")
    return [(c+".KS",n,"KR") for c,n in sorted(codes.items())],"Naver KOSPI200 secondary list"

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
    import argparse
    p=argparse.ArgumentParser()
    p.add_argument("--market",required=True,choices=["US","KR"])
    market=p.parse_args().market
    out=OUT/market
    out.mkdir(parents=True,exist_ok=True)
    meta={"market":market,"run_utc":dt.datetime.now(dt.timezone.utc).isoformat(),
          "status":"failed","shortlist":[],"verified_buy_candidates":[],
          "limitations":["Current constituents only","Snapshot financials, not historical filings",
                         "No DCF or historical score","Financial sector excluded","Research only"]}
    try:
        items,source=universe(market)
        meta.update(universe=len(items),universe_source=source)
        with cf.ThreadPoolExecutor(max_workers=4) as ex:
            rows=list(ex.map(inspect,items))
        eligible=sorted([r for r in rows if r.get("score80") is not None],
                        key=lambda r:(-r["score80"],r["ticker"]))
        priced=sum(bool(r.get("price")) for r in rows)
        meta.update(priced=priced,eligible=len(eligible))
        pd.DataFrame(rows).to_csv(out/"universe.csv",index=False)
        if priced<.8*len(items):
            raise RuntimeError("Insufficient quote coverage")
        meta.update(status="screen_only",shortlist=eligible[:10])
    except Exception as e:
        meta["error"]=str(e)[:500]
        raise
    finally:
        (out/"screen.json").write_text(json.dumps(meta,ensure_ascii=False,indent=2,allow_nan=False))
        print(json.dumps(meta,ensure_ascii=False,indent=2),flush=True)
if __name__=="__main__": main()
