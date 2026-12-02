import io,json
from pathlib import Path
import pandas as pd,numpy as np,requests,yfinance as yf
def get(t):
    d=yf.Ticker(t).history(start="1999-12-01",end="2026-01-01",auto_adjust=False,actions=True)
    d.index=d.index.tz_localize(None).normalize()
    if d.empty or d.index.has_duplicates: raise ValueError(t)
    return d
p={t:get(t) for t in ["SPY","QQQ","IWD","DVY","SCHD","BRK-B","VOO"]}
dates=p["SPY"].loc["2000":"2025"].index
assert len(dates)==6539
fx=pd.to_numeric(pd.read_csv("https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXKOUS&cosd=1999-12-01&coed=2025-12-31",index_col=0,parse_dates=True)["DEXKOUS"],errors="coerce").dropna().sort_index()
ix=fx.index.get_indexer(dates,method="pad")
assert (ix>=0).all() and ((dates-fx.index[ix]).days<=7).all()
fx=fx.reindex(dates,method="ffill")
bx=None
cc_model="50% BXM monthly overlay"
try:
    r=requests.get("https://cdn.cboe.com/api/global/us_indices/daily_prices/BXM_History.csv",timeout=25);r.raise_for_status()
    z=pd.read_csv(io.StringIO(r.text));z.columns=[x.strip().upper() for x in z.columns]
    z["DATE"]=pd.to_datetime(z.DATE);z=z.set_index("DATE").sort_index()
    bx=z[[x for x in z.columns if x in ("BXM","CLOSE")][0]].astype(float).reindex(dates)
    if bx.isna().any(): raise ValueError("incomplete BXM")
except Exception as e:
    print("BXM unavailable:",repr(e),flush=True)
    bx=None
    cc_model="assumed 7% annual USD total return, 10% distribution"
# Daily total returns and cash distribution fractions, linked without jumps.
names=["SPY","QQQ","DIV","BRK","VOO"]
ret=pd.DataFrame(0.,index=dates,columns=names);dist=ret.copy()
switches={}
for i,d in enumerate(dates):
    if i==0: continue
    prev=dates[i-1]
    div=next(t for t in ["SCHD","DVY","IWD","SPY"] if prev in p[t].index and d in p[t].index)
    voo="VOO" if prev in p["VOO"].index and d in p["VOO"].index else "SPY"
    for name,t in zip(names,["SPY","QQQ",div,"BRK-B",voo]):
        z=p[t]
        ret.loc[d,name]=z.loc[d,"Adj Close"]/z.loc[prev,"Adj Close"]-1
        dist.loc[d,name]=z.loc[d,"Dividends"]/z.loc[prev,"Close"]
    if div!=switches.get("current"):
        switches[str(d.date())]=div;switches["current"]=div
# Approximate a partial overwrite using 50% monthly BXM overlay. Not actual daily target strategy.
if bx is not None:
    br=bx.pct_change().fillna(0)
    overlay=.5*(br-ret.SPY)
    ret["CC_SP"]=ret.SPY+overlay
    ret["CC_DIV"]=ret.DIV+overlay
else:
    ret["CC_SP"]=(1.07)**(1/252)-1
    ret["CC_DIV"]=ret["CC_SP"]
    ret.iloc[0,ret.columns.get_loc("CC_SP")]=0
    ret.iloc[0,ret.columns.get_loc("CC_DIV")]=0
# Additional fund expenses; US proxy ETF fees already embedded.
ret[["SPY","QQQ","DIV"]]-=.0003/252
ret[["CC_SP","CC_DIV"]]-=.0025/252
assert np.isfinite(ret.to_numpy()).all() and (ret>-1).all().all()
months=pd.Series(dates,index=dates).groupby(dates.to_period("M"))
buy=set(g.index[0] for _,g in months)
ends=set(g.index[-1] for _,g in months)
years=set(pd.Series(dates,index=dates).groupby(dates.year).last())
isa=np.zeros(5);direct=np.zeros(3);w=np.array([.4,.4,.2]);principal=0.;annual_principal=0.;paid=np.zeros(5);accrued=0.;annual=[];cum=np.zeros(5);prevtotal=0.;nav=peak=1.;mdd=0.;last_year_value=0.
for i,d in enumerate(dates):
    row=ret.loc[d];di=dist.loc[d];f=fx.loc[d]
    # ISA distributions from underlying proxies accrued in USD, quarterly modeled payout; total return already includes them.
    accrued+=float(isa[:3]@di[["SPY","QQQ","DIV"]].to_numpy())
    dd=direct*di[["BRK","VOO","QQQ"]].to_numpy()
    paid[3]+=float(dd.sum())*f
    isa*=1+row[["SPY","QQQ","DIV","CC_SP","CC_DIV"]].to_numpy()
    direct*=1+row[["BRK","VOO","QQQ"]].to_numpy()
    if d in ends:
        # modeled target distribution is carved out of total return, not added to it
        c=isa[3:]*.10/12
        isa[3:]-=c;isa[:3]+=c.sum()*w
        paid[1:3]+=c*f
        if d.month in [1,4,7,10]:
            q=min(accrued,isa[:3].sum())
            # 3-index distribution reinvested into same sleeve; total return unchanged
            paid[0]+=q*f;accrued=0.
    before=(isa.sum()+direct.sum())*f
    if prevtotal>0:
        nav*=before/prevtotal;peak=max(peak,nav);mdd=min(mdd,nav/peak-1)
    flow=12*f
    direct+=np.array([10.,1.,1.])
    if d in buy:
        isa+=np.array([600000,600000,300000,50000,50000])/f;flow+=1600000
    principal+=flow;annual_principal+=flow
    if d in years:
        isa[:3]=isa[:3].sum()*w
        total=(isa.sum()+direct.sum())*f
        cum+=paid
        annual.append({"year":d.year,"principal":round(principal),"annual_contribution":round(annual_principal),"value":round(total),"isa":round(isa.sum()*f),"direct":round(direct.sum()*f),"annual_distributions":round(paid[:4].sum()),"isa_three_div":round(paid[0]),"covered_call_div":round(paid[1:3].sum()),"direct_div":round(paid[3]),"profit_pct":round((total/principal-1)*100,2),"annual_profit":round(total-last_year_value-annual_principal),"flow_adjusted_mdd_pct":round(mdd*100,2),"positions":dict(zip(["three_index","cc_sp","cc_div","brk","voo","qqq"],[round(isa[:3].sum()*f),round(isa[3]*f),round(isa[4]*f),*map(lambda x:round(x*f),direct)]))})
        last_year_value=total;annual_principal=0.;paid[:]=0
    prevtotal=(isa.sum()+direct.sum())*f
out={"covered_call_model":cc_model,"annual":annual,"final":annual[-1],"cumulative_distributions":round(cum[:4].sum()),"switches":switches,"assumptions":"first US trading date of each month, USD12 each US trading day, year end rebalance core 40/40/20, distributions reinvested into core, direct reinvested, FX FRED, dividend proxy SPY/IWD/DVY/SCHD; VOO proxy SPY before inception; covered call model identified separately, modeled 10% distributions annually, not actual target daily strategy; pre-tax, extra expense 0.03% core and 0.25% CC; daily close; no transaction costs or ISA cap; core payout approximated underlying dividends quarterly"}
dest=Path("results/isa_direct_firstday");dest.mkdir(parents=True,exist_ok=True);(dest/"report.json").write_text(json.dumps(out,indent=2));print(json.dumps(out))
