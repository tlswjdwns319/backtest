"""Independent research, no trading. Public output uses normalized units only."""
import argparse, hashlib, json, os
from pathlib import Path
import numpy as np
import pandas as pd

W=np.array([.4,.4,.2])
OUT=Path("results/advanced_research")
SOURCE=Path("results/index_mix/monthly_inputs.csv")
SEED=20261201

def load():
    d=pd.read_csv(SOURCE,index_col=0)
    d.index=pd.PeriodIndex(d.index,freq="M")
    if not d.index.equals(pd.period_range(d.index[0],d.index[-1],freq="M")):
        raise ValueError("Missing months")
    r=(1+d[["sp","nd","div"]]).mul(1+d.fx,axis=0)-1
    if not np.isfinite(r).all().all() or (r<=-1).any().any(): raise ValueError("Invalid returns")
    return r

def blocks(n,t,length,rng,block):
    starts=rng.integers(0,length,size=(n,(t+block-1)//block))
    return ((starts[:,:,None]+np.arange(block))%length).reshape(n,-1)[:,:t]

def stats(a):
    return {str(p):float(np.percentile(a,p)) for p in [5,10,25,50,75,90,95]}

def simulate(r,n=100000,block=12,years=30,seed=SEED,initial=100,monthly=1,withdraw=0,retire_years=30,inflation=.02,fee=.003):
    """Units: initial 100, monthly saving 1; withdrawals annual real units, monthly at end.
    Nominal contributions indexed by inflation; annual rebalance; no tax in market model."""
    rng=np.random.default_rng(seed)
    t=12*(years+retire_years)
    # Generate one block of indices at a time instead of retaining n*t indices.
    starts=None
    h=np.tile(initial*W,(n,1)); peak=np.full(n,initial,dtype=float); dd=np.zeros(n)
    first={k:np.full(n,-1) for k in [200,500,1000,2000]}
    snapshots={}; failed=np.zeros(n,dtype=bool); unit=np.ones(n); up=np.ones(n)
    for i in range(t):
        if i%block==0: starts=rng.integers(0,len(r),size=n)
        ret=1+r[(starts+i%block)%len(r)]
        gross=(h*ret).sum(axis=1)/np.maximum(h.sum(axis=1),1e-100)
        unit*=np.where(h.sum(axis=1)>0,gross*(1-fee)**(1/12),1)
        up=np.maximum(up,unit); dd=np.minimum(dd,unit/up-1)
        h*=ret*(1-fee)**(1/12)
        inf=(1+inflation)**((i+1)/12)
        if i<years*12:
            h+=monthly*inf*W
        else:
            need=withdraw/12*inf
            val=h.sum(axis=1)
            failed|=val+1e-9<need
            h*=np.maximum(0,1-need/np.maximum(val,1e-100))[:,None]
        if (i+1)%12==0: h=h.sum(axis=1)[:,None]*W
        real=h.sum(axis=1)/inf
        if i<years*12:
            for k,v in first.items(): v[(v<0)&(real>=k)]=i+1
            if (i+1)%12==0 and ((i+1)//12 in (1,5,10,15,20,25,30) or i+1==years*12):
                snapshots[str((i+1)//12)]={"real_assets":stats(real),"nominal_assets":stats(h.sum(axis=1))}
    return {"n":n,"block_months":block,"years":years,"retire_years":retire_years,"seed":seed,"initial":initial,"monthly_real":monthly,"annual_real_withdrawal":withdraw,"inflation":inflation,"annual_additional_fee":fee,"snapshots":snapshots,"milestones":{str(k):{"probability":float((v>=0).mean()),"median_month_if_hit":float(np.median(v[v>=0])) if (v>=0).any() else None} for k,v in first.items()},"time_weighted_mdd":stats(dd),"retirement_shortfall_probability":float(failed.mean()),"ending_real_assets":stats(real)}

def path(r,w=W,initial=100,monthly=0):
    h=np.array(w)*initial; vals=[float(initial)]
    for i,rr in enumerate(np.asarray(r)):
        h=h*(1+rr)+monthly*w
        if (i+1)%12==0: h=h.sum()*w
        vals.append(float(h.sum()))
    return np.array(vals)

def risk(v):
    v=np.asarray(v); peak=np.maximum.accumulate(v); d=v/peak-1; i=int(d.argmin()); p=int(v[:i+1].argmax())
    recovered=np.flatnonzero(v[i:]>=v[p])
    orig=np.flatnonzero(v[i:]>=v[0])
    rr=v[1:]/v[:-1]-1
    return {"terminal":float(v[-1]),"mdd":float(d[i]),"trough_month":i,"recovery_months_from_peak":int(i+recovered[0]-p) if len(recovered) else None,"original_principal_recovery_month":int(i+orig[0]) if len(orig) else None,"cagr":float((v[-1]/v[0])**(12/(len(v)-1))-1),"annual_vol":float(rr.std(ddof=1)*np.sqrt(12)) if len(rr)>1 else 0,"sharpe_zero_rf":float(rr.mean()/rr.std(ddof=1)*np.sqrt(12)) if len(rr)>1 and rr.std(ddof=1)>0 else None}

def stress(r):
    cases={}
    for name,a,b in [("dotcom","2000-09","2010-12"),("gfc","2007-11","2013-12"),("covid","2020-03","2021-12"),("2022","2022-01","2025-12"),("asian_fx","1997-01","1999-12")]:
        x=r.loc[a:b]
        if len(x): cases[name]={"kind":"historical_monthly","start_return_month":a,"end":b,**risk(path(x))}
    cases["synthetic_stagnation"]={"kind":"hypothetical_not_Japan_data",**risk(path(np.tile(np.array([-.02,-.03,-.01]),(12,1)).tolist()+np.tile(np.array([0.,0.,.001]),(108,1)).tolist()))}
    cases["synthetic_krw_strengthening_20pct"]={"kind":"one_time_fx_shock_flat_USD",**risk(path(np.tile([-.2,-.2,-.2],(1,1))))}
    x=r.loc["2000-09":"2025-12"]; base=path(x,initial=100,monthly=1)
    h=W*100
    for i,rr in enumerate(x.to_numpy()):
        h=h*(1+rr)+(0 if i<24 else 1)*W
        if (i+1)%12==0:h=h.sum()*W
    cases["contribution_pause"]={"months_skipped":24,"uninvested_units":24,"baseline_terminal":float(base[-1]),"paused_terminal":float(h.sum()),"difference":float(base[-1]-h.sum())}
    return cases

def optimize(r):
    train=r.loc[:"2010-12"]; test=r.loc["2011-01":]
    grid=[]
    for a in range(0,101,10):
        for b in range(0,101-a,10):
            w=np.array([a,b,100-a-b])/100
            grid.append({"weights":w.tolist(),"train":risk(path(train,w)),"test":risk(path(test,w))})
    chosen=max(grid,key=lambda z:z["train"]["sharpe_zero_rf"] if z["train"]["sharpe_zero_rf"] is not None else -np.inf)
    return {"criterion":"train Sharpe, zero risk-free rate, 10% grid; holdout not used to select","train_end":"2010-12","test_start":"2011-01","selected":chosen,"baseline":{"weights":W.tolist(),"train":risk(path(train)),"test":risk(path(test))},"grid":grid}

def lifecycle(r,c,n=10000):
    """User-supplied amounts are local only. All accounts use same return path.
    Taxes are explicit simplified effective rates, not Korean tax-law computation."""
    years=int(c["retire_age"]-c["age"]); retire=int(c["end_age"]-c["retire_age"])
    if years<1 or retire<1: raise ValueError("Invalid ages")
    accounts=c["accounts"]; names=list(accounts)
    bal=np.array([accounts[k]["balance"] for k in names],float)
    dep=np.array([accounts[k]["monthly"] for k in names],float)
    fee=np.array([accounts[k].get("annual_fee",0) for k in names],float)
    tax=np.array([accounts[k].get("withdrawal_tax",0) for k in names],float)
    unlock=np.array([accounts[k].get("unlock_age",c["retire_age"]) for k in names],float)
    if np.any(bal<0) or np.any(dep<0) or np.any((tax<0)|(tax>=1)) or np.any((fee<0)|(fee>=1)):raise ValueError("Invalid account")
    weights=np.array([accounts[k].get("weights",W.tolist()) for k in names],float)
    if weights.shape!=(len(names),3) or np.any(weights<0) or not np.allclose(weights.sum(axis=1),1):raise ValueError("Invalid weights")
    rng=np.random.default_rng(SEED); t=(years+retire)*12; ix=blocks(n,t,len(r),rng,12)
    h=np.broadcast_to(bal[:,None]*weights,(n,len(names),3)).copy(); failed=np.zeros(n,bool); snaps={}; fail_count=np.zeros(n,int)
    inflation=float(c["inflation"]); expense=float(c["monthly_expense"])
    for i in range(t):
        age=c["age"]+(i+1)/12; inf=(1+inflation)**((i+1)/12)
        h*=(1+r[ix[:,i],:])[:,None,:]*(1-fee[None,:,None])**(1/12)
        if i<years*12:h+=dep[None,:,None]*weights[None,:,:]*inf
        else:
            pension=sum(p["monthly_net"] for p in c.get("pensions",[]) if age>=p["start_age"])*inf
            if i==years*12:
                h[:,0,:]+=c.get("retirement_lump_net",0)*inf*weights[0]
            need=np.full(n,max(0,expense*inf-pension))
            for j in range(len(names)):
                if age<unlock[j]:continue
                avail=h[:,j,:].sum(axis=1); take=np.minimum(avail,need/(1-tax[j]))
                h[:,j,:]*=np.maximum(0,1-take/np.maximum(avail,1e-100))[:,None]
                need=np.maximum(0,need-take*(1-tax[j]))
            failed|=need>1e-7; fail_count+=need>1e-7
        if (i+1)%12==0:
            h=h.sum(axis=2)[:,:,None]*weights[None,:,:]
            if int(age)%5==0 or i+1 in (years*12,t):
                snaps[str(int(age))]={"real_total":stats(h.sum(axis=(1,2))/inf),"real_accounts":{k:stats(h[:,j,:].sum(axis=1)/inf) for j,k in enumerate(names)}}
    return {"paths":n,"shortfall_probability":float(failed.mean()),"shortfall_months":stats(fail_count),"snapshots":snaps,"account_withdrawal_order":names,"limitations":["Effective withdrawal taxes supplied by user, not statutory tax model","Real indexed pensions and contributions assumed","No contribution caps, means testing, mortality or health shocks","No automatic trading"]}

def factors(forward,features=None):
    """Existing forward returns; do not join today's ratios to past returns."""
    f=forward.copy(); f["date"]=pd.to_datetime(f.date); f=f[(f.h==1)&(f.ticker!="GOOGL")].dropna(subset=["excess","mos"])
    f=f.sort_values("date").groupby(["ticker",f.date.dt.year]).head(1)
    f["year"]=f.date.dt.year
    if features is not None:f=f.merge(features,on=["ticker","date"],how="left",validate="one_to_one")
    rules={"mos_ge_20":("mos",20,True),"per_le_15":("per",15,False),"roic_ge_15pct":("roic",.15,True),"buyback_yield_ge_2pct":("buyback_yield",.02,True),"div_growth_ge_5pct":("div_growth",.05,True),"debt_reduction":("debt_growth",0,False)}
    out={}
    for name,(col,cut,high) in rules.items():
        if col not in f:out[name]={"status":"unavailable_no_historical_point_in_time_inputs"};continue
        g=f.dropna(subset=[col]); g=g[np.isfinite(g[col])]
        groups={}
        for label,z in [("through_2018",g[g.year<=2018]),("2019_onward",g[g.year>=2019])]:
            mask=z[col]>=cut if high else z[col]<=cut
            arms={}
            for arm,s in [("signal",z[mask]),("control",z[~mask])]:
                arms[arm]={"n":len(s),"tickers":int(s.ticker.nunique()),"median_excess":float(s.excess.median()) if len(s) else None,"win_rate":float((s.excess>0).mean()) if len(s) else None}
            groups[label]=arms
        out[name]={"status":"descriptive" if len(g) else "unavailable","coverage":len(g),"groups":groups}
    return {"rules":out,"limitations":["Selected surviving companies, not historical universe","One observation per ticker/calendar year; adjacent years can still overlap","No sector adjustment, causal inference or significance claim","Existing forward return convention inherited; not a live executable signal"]}

def example():
    return {"age":30,"retire_age":60,"end_age":90,"inflation":.02,"monthly_expense":4,"accounts":{"taxable":{"balance":60,"monthly":1,"withdrawal_tax":.05},"ISA_like":{"balance":20,"monthly":.5,"withdrawal_tax":.03},"pension_like":{"balance":20,"monthly":.5,"withdrawal_tax":.055,"unlock_age":60}},"pensions":[{"start_age":65,"monthly_net":1}],"retirement_lump_net":20}

def main():
    ap=argparse.ArgumentParser();ap.add_argument("--paths",type=int,default=100000);ap.add_argument("--private-config");ap.add_argument("--private-output");a=ap.parse_args()
    r=load()
    if a.private_config:
        if not a.private_output:ap.error("private output required")
        dest=Path(a.private_output).resolve()
        if dest.is_relative_to(Path.cwd().resolve()):ap.error("Private output must be outside repository")
        dest.write_text(json.dumps(lifecycle(r.to_numpy(),json.loads(Path(a.private_config).read_text()),a.paths),indent=2,allow_nan=False));return
    OUT.mkdir(parents=True,exist_ok=True)
    f=pd.read_csv("results/backtest_signals_forward.csv")
    fp=OUT/"factor_inputs.csv"
    features=pd.read_csv(fp,parse_dates=["date"]) if fp.exists() else None
    # Fingerprint inputs, code, dependencies and run configuration.
    inputs=[SOURCE,Path("results/backtest_signals_forward.csv"),Path(__file__),Path("src/factor_inputs.py")]
    if fp.exists(): inputs.append(fp)
    key=hashlib.sha256(json.dumps({"files":{str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},"paths":a.paths,"numpy":np.__version__,"pandas":pd.__version__},sort_keys=True).encode()).hexdigest()
    target=OUT/"report.json"; manifest=OUT/"cache.json"
    if target.exists() and manifest.exists() and os.getenv("FORCE_RECALC")!="1":
        try:
            m=json.loads(manifest.read_text())
            if m=={"key":key,"sha256":hashlib.sha256(target.read_bytes()).hexdigest()}:
                print("Identical validated results; reuse");return
        except (ValueError,OSError): pass
    result={"inputs":{"monthly_sha256":hashlib.sha256(SOURCE.read_bytes()).hexdigest(),"forward_sha256":hashlib.sha256(Path("results/backtest_signals_forward.csv").read_bytes()).hexdigest(),"start":str(r.index[0]),"end":str(r.index[-1])},"monte_carlo":simulate(r.to_numpy(),a.paths,retire_years=0),"sensitivity":[simulate(r.to_numpy(),min(a.paths,10000),block=b,retire_years=0) for b in [3,36]],"stress":stress(r),"optimization":optimize(r),"lifecycle_example":lifecycle(r.to_numpy(),example(),min(a.paths,10000)),"factors":factors(f,features),"limitations":["Monthly historical proxy series, not actual new ETF","Historical bootstrap is conditional on sample, not true future probabilities","Circular blocks preserve within-block joint FX and equity returns but not structural regime changes","All public amounts are illustrative normalized units, no personal financial information"]}
    payload=json.dumps(result,indent=2,allow_nan=False)
    if len(payload.encode())>1024*1024: raise RuntimeError("Report exceeds 1 MiB")
    tmp=target.with_suffix(".tmp");tmp.write_text(payload);os.replace(tmp,target)
    tmp=manifest.with_suffix(".tmp");tmp.write_text(json.dumps({"key":key,"sha256":hashlib.sha256(target.read_bytes()).hexdigest()},sort_keys=True));os.replace(tmp,manifest)
    print("Advanced research complete",a.paths)
if __name__=="__main__":main()
