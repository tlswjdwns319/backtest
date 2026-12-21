import numpy as np, pandas as pd, json, time, sys
from pathlib import Path
base=Path(__file__).parent
# Reproduction: python research/external_strategy_audit/run_spy.py
# Public source only; no broker, secrets, or orders. Downloads ~27 MB.
import csv, urllib.request, hashlib, io
URL="https://raw.githubusercontent.com/BrianWeiss1/StockList/main/5min_data_SPY_2015_to_2024.csv"
BLOB="cbdccf85f54d346a79c521575b2e8a09b25a61e6"
def load_source():
    raw=urllib.request.urlopen(URL,timeout=90).read()
    sha=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\x00"+raw).hexdigest()
    if sha!=BLOB: raise RuntimeError("Source changed: expected "+BLOB+", got "+sha)
    days={}; bad=set()
    for row in csv.reader(io.StringIO(raw.decode("utf-8-sig"))):
        if not row or len(row[0])<19: continue
        dt=row[0]; day=dt[:10]; clock=dt[11:16]
        if not "09:30"<=clock<"16:00": continue
        hh,mm=map(int,clock.split(":"))
        k,rem=divmod(hh*60+mm-570,5)
        if rem: continue
        b=tuple(map(float,row[1:5]))
        if not all(np.isfinite(x) and x>0 for x in b) or b[1]<max(b[0],b[2],b[3]) or b[2]>min(b[0],b[3]): continue
        slots=days.setdefault(day,{})
        if k in slots and slots[k]!=b: bad.add(day)
        slots.setdefault(k,b)
    ds=sorted(d for d,v in days.items() if len(v)==78 and d not in bad)
    aa=np.array([[days[d][i] for i in range(78)] for d in ds])
    if len(ds)!=2309 or ds[0]!="2015-01-05" or ds[-1]!="2024-04-30": raise RuntimeError("Unexpected sample")
    return ds, np.rint(aa*10000)/10000

dates,a=load_source()
# Source algorithm: per-slot resampled previous 59 complete sessions; independently implement vectorized 10,000 paths.
ratio=a[:,1:,:]/a[:,:-1,3,None]
rng=np.random.default_rng(19)
def mc(i,k,e,s,target):
    slots=np.arange(k+1,78)
    if not len(slots): return 0.0
    n=10000; r=e-s
    sample_days=rng.integers(i-59,i,size=(n,len(slots)),dtype=np.int32)
    j=np.clip(slots+rng.integers(-2,3,size=(n,len(slots)),dtype=np.int8),1,77)-1
    samples=ratio[sample_days,j]
    closes=e*np.cumprod(samples[:,:,3],axis=1)
    prev=np.concatenate([np.full((n,1),e),closes[:,:-1]],axis=1)
    st=prev*samples[:,:,2]<=s
    tp=prev*samples[:,:,1]>=target
    hit=st|tp
    any_hit=hit.any(axis=1)
    first=hit.argmax(axis=1)
    stop=st[np.arange(n),first]
    return float(np.where(any_hit,np.where(stop,-1.0,(target-e)/r),(closes[:,-1]-e)/r).mean())
def actual(D,k,e,s,t,next_open):
    # If both barriers on one bar, stop first. Adverse gap uses open for real fill.
    for o,h,l,c in D[k+(0 if next_open else 1):]:
        if l<=s:return min(o,s) if next_open else s
        if h>=t:return t
    return D[-1,3]
records=[]
for i,D in enumerate(a):
    if i<59:continue
    hi=max(D[:3,1]);lo=min(D[:3,2])
    sig=np.flatnonzero(D[3:77,3]>hi)
    if not len(sig):continue
    k=int(sig[0])+3; e=round(D[k,3],2); s=np.floor((hi+lo)/2*100+1e-9)/100
    if e<=s:continue
    t=round(e+(e-s),2)
    pred=mc(i,k,e,s,t)
    orig=actual(D,k,e,s,t,False)
    # next bar's opening price is a fill, not information used for the MC decision
    en=D[k+1,0]
    if en<=s: continue # invalid bracket at fill; cancel/trade skipped
    tn=en+(en-s)
    out=actual(D,k+1,en,s,tn,True)
    records.append([dates[i],i,e,s,pred,orig,en,out])
    if len(records)%250==0:print('signals',len(records),'through',dates[i],flush=True)
df=pd.DataFrame(records,columns=['date','i','signal_entry','stop','mc_R','orig_exit','entry','exit'])
df.to_csv(base/'signals.csv',index=False)
def stats(cost,mode,subset):
    eq=1.; peak=1.; dd=0; daily=[]; win=0;n=0;rr=[]
    tmap={r.i:r for r in subset.itertuples()}
    for i in range(59,len(a)):
        r=tmap.get(i); ret=0
        if r is not None:
            predcost=cost*r.signal_entry/(r.signal_entry-r.stop)
            allow = (mode=='all' or mode=='mc_pos' and r.mc_R>0 or mode=='mc_net' and r.mc_R>predcost)
            if allow:
                e,x=r.entry,r.exit
                risk=e-r.stop
                w=min(1.,.01*e/risk) # max 100% gross; 1% risk budget
                ret=w*((x-e)/e-cost)
                rr.append(((x-e)-cost*e)/risk)
                n+=1;win+=ret>0
        eq*=1+ret;peak=max(peak,eq);dd=min(dd,eq/peak-1);daily.append(ret)
    yrs=(pd.Timestamp(dates[-1])-pd.Timestamp(dates[59])).days/365.25
    return dict(n=n,win=win/n if n else None,avg_R=float(np.mean(rr)) if rr else None,total=eq-1,cagr=eq**(1/yrs)-1,mdd=dd,sharpe=np.mean(daily)/np.std(daily)*np.sqrt(252) if np.std(daily)>0 else None)
print('DATES',dates[59],dates[-1], 'signals',len(df),flush=True)
print('Original same close no cost mean R',((df.orig_exit-df.signal_entry)/(df.signal_entry-df.stop)).mean(),flush=True)
for c in [0,.0002,.0005,.001]:
 for m in ['all','mc_pos','mc_net']:
  print(c,m,json.dumps(stats(c,m,df)),flush=True)
p=a[59:, -1,3]
print('BUY HOLD',float(p[-1]/p[0]-1),float((p/np.maximum.accumulate(p)-1).min()),'CAGR',(p[-1]/p[0])**(365.25/(pd.Timestamp(dates[-1])-pd.Timestamp(dates[59])).days)-1,flush=True)
