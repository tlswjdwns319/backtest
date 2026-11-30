"""Monthly end-close DCA, historical proxies disclosed. No personal amounts."""
import io, zipfile, urllib.request, json, hashlib, os, sys
from pathlib import Path
import pandas as pd
import numpy as np
import yfinance as yf
from scipy.optimize import brentq

START="1995-12-01"
END="2026-01-01"
def prices(ticker):
    x=yf.download(ticker,start=START,end=END,auto_adjust=True,progress=False)["Close"]
    if isinstance(x,pd.DataFrame): x=x.iloc[:,0]
    return x.dropna().resample("ME").last().to_period("M")
def fred(name):
    u=f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={name}&cosd={START}&coed=2025-12-31"
    x=pd.read_csv(u,index_col=0,parse_dates=True)[name]
    return pd.to_numeric(x,errors="coerce").dropna().resample("ME").last().to_period("M")
def dividend_proxy():
    url="https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/Portfolios_Formed_on_D-P_CSV.zip"
    req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"})
    with zipfile.ZipFile(io.BytesIO(urllib.request.urlopen(req,timeout=60).read())) as z:
        lines=z.read(z.namelist()[0]).decode("latin1").splitlines()
    start=next(i for i,l in enumerate(lines) if "Value Weight" in l and "Monthly" in l)
    head=next(i for i in range(start+1,len(lines)) if "Hi 30" in lines[i] or "High" in lines[i])
    cols=[s.strip() for s in lines[head].split(",")]
    j=next(i for i,s in enumerate(cols) if s in ("Hi 30","High","High 30"))
    out={}
    for line in lines[head+1:]:
        parts=line.split(",")
        if not parts[0].strip().isdigit() or len(parts[0].strip())!=6: break
        out[pd.Period(parts[0].strip(),freq="M")]=float(parts[j])/100
    return pd.Series(out)
idx=pd.period_range("1996-01","2025-12",freq="M")
sp=prices("SPY").pct_change(fill_method=None)
ndp=fred("NASDAQ100").pct_change(fill_method=None)
ndtr=fred("NASDAQXNDX").pct_change(fill_method=None)
schd=prices("SCHD").pct_change(fill_method=None)
fx=fred("DEXKOUS").pct_change(fill_method=None)
dp=dividend_proxy()
r=pd.DataFrame({"sp":sp,"nd":ndtr.combine_first(ndp),"div":schd.combine_first(dp),"fx":fx}).reindex(idx)
assert len(r)==360 and not r.isna().any().any(), r.isna().sum()
out=Path("results/index_mix");out.mkdir(parents=True,exist_ok=True)
r.assign(nasdaq_proxy=ndtr.reindex(idx).isna(),div_proxy=schd.reindex(idx).isna()).to_csv(out/"monthly_inputs.csv")
# Cache identity includes full input, calculation code and numerical-library versions.
key=hashlib.sha256((hashlib.sha256((out/"monthly_inputs.csv").read_bytes()).hexdigest()+hashlib.sha256(Path(__file__).read_bytes()).hexdigest()+pd.__version__+np.__version__+__import__("scipy").__version__).encode()).hexdigest()
manifest=out/"calculation_cache.json"
if manifest.exists() and os.getenv("FORCE_RECALC")!="1":
    m=json.loads(manifest.read_text())
    if m.get("key")==key and all((out/n).exists() and hashlib.sha256((out/n).read_bytes()).hexdigest()==h for n,h in m.get("outputs",{}).items()) and set(m.get("outputs",{}))=={"annual.csv","annual.json"}:
        print("Identical input and code: reusing verified output")
        sys.exit(0)
rows=[]
for name,w in {"active":[.4,.4,.2],"existing":[.6067,.2145,.1788],"sp500":[1,0,0]}.items():
    for currency in ("KRW","USD"):
        for start in ("1996-01","2012-01"):
            for rebalance in (True,False):
                w=np.array(w); holdings=np.zeros(3); unit=1.; peak=1.; mdd=0.; prev=0.; annual_mdd=0.; count=0
                for p,row in r.loc[start:].iterrows():
                    rr=row[["sp","nd","div"]].to_numpy(dtype=float)
                    if currency=="KRW": rr=(1+rr)*(1+row.fx)-1
                    prior=holdings.sum()
                    if prior>0:
                        unit*=1+float(np.dot(holdings/prior,rr))
                    else: unit*=1+float(np.dot(w,rr))
                    peak=max(peak,unit);mdd=min(mdd,unit/peak-1)
                    holdings=holdings*(1+rr)+100*w
                    if rebalance and p.month==12: holdings=holdings.sum()*w
                    count+=1
                    if p.month==12:
                        val=holdings.sum()
                        def npv(rate):
                            return sum(-100/(1+rate)**(k/12) for k in range(1,count+1))+val/(1+rate)**(count/12)
                        irr=brentq(npv,-.95,10)
                        rows.append(dict(strategy=name,currency=currency,start=start,rebalance=rebalance,year=p.year,months=count,principal=count*100,value=val,annual_gain=val-prev-1200,cumulative_return=val/(count*100)-1,irr=irr,twr=unit-1,mdd=mdd))
                        prev=val
pd.DataFrame(rows).to_csv(out/"annual.csv",index=False)
pd.DataFrame(rows).to_json(out/"annual.json",orient="records")
print(pd.DataFrame(rows).query("year==2025 and rebalance==True").to_string(index=False))

manifest.write_text(json.dumps({"key":key,"outputs":{n:hashlib.sha256((out/n).read_bytes()).hexdigest() for n in ("annual.csv","annual.json")}},indent=2)+"\n")
