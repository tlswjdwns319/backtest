"""Reproducible local research catalog. No trading or automatic parameter changes."""
import hashlib, json, sqlite3, csv, subprocess, math
from pathlib import Path
from collections import defaultdict
from statistics import median

ROOT=Path("research_history")
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def write(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,indent=2,ensure_ascii=False,sort_keys=True)+"\n")
def snapshot(p):
    key=sha(p)
    dest=ROOT/"inputs"/key/p.name
    dest.parent.mkdir(parents=True,exist_ok=True)
    if not dest.exists(): dest.write_bytes(p.read_bytes())
    if sha(dest)!=key: raise RuntimeError("snapshot checksum mismatch")
    return str(dest)
def analyze():
    p=Path("results/backtest_signals_forward.csv")
    groups=defaultdict(list)
    with p.open() as f:
        for row in csv.DictReader(f):
            try:
                mos,ret,excess=float(row["mos"]),float(row["ret"]),float(row["excess"])
                if not all(map(math.isfinite,(mos,ret,excess))): continue
                h=int(row["h"])
            except (ValueError,TypeError): continue
            bucket=next((str(k) for k in (40,30,25,20,15,10,5,0) if mos>=k),"negative")
            for ticker in (row["ticker"],"POOL"):
                if ticker=="POOL" and row["ticker"]=="GOOGL": continue
                groups[ticker,h,bucket].append((ret,excess,row["date"]))
    result=[]
    for (ticker,h,bucket),rows in sorted(groups.items()):
        n=len(rows)
        result.append(dict(ticker=ticker,horizon=h,mos_bucket_lower=bucket,n=n,
            distinct_months=len(set(x[2][:7] for x in rows)),
            profit_rate=sum(x[0]>0 for x in rows)/n,
            benchmark_win_rate=sum(x[1]>0 for x in rows)/n,
            median_return=median(x[0] for x in rows),
            median_excess=median(x[1] for x in rows),
            benchmark_failure_rate=sum(x[1]<=0 for x in rows)/n,
            loss_rate=sum(x[0]<0 for x in rows)/n,
            evidence="descriptive_only_overlap_and_survivorship"))
    return result
def main():
    # Only already-public derived inputs are persisted in Git; vendor raw files remain cached.
    p=Path("results/index_mix/monthly_inputs.csv")
    inputs={str(p):snapshot(p)} if p.exists() else {}
    source=Path("results/backtest_signals_forward.csv")
    key=hashlib.sha256((sha(source)+sha(Path(__file__))).encode()).hexdigest()
    target=ROOT/"outcomes"/(key+".json")
    if target.exists():
        outcomes=json.loads(target.read_text())
        print("Reusing identical historical outcome analysis")
    else:
        outcomes=analyze()
        write(target,outcomes)
    for name in ("backtest_signals_forward.csv","current_valuation.csv","run_meta.json","backtest_summary.csv"):
        f=Path("results")/name
        if f.exists(): inputs[str(f)]=snapshot(f)
    records=[]
    for p in sorted(ROOT.glob("*/*.json")):
        if p.parent.name not in ("valuation","index_mix"): continue
        d=json.loads(p.read_text())
        records.append(dict(study=d["study"],record=str(p),run_id=d.get("run_id"),source_commit=d.get("source_commit"),recorded_utc=d.get("recorded_utc"),outputs=d.get("outputs",{})))
    write(ROOT/"catalog.json",dict(runs=records,inputs=inputs,outcomes=str(ROOT/"outcomes"/(key+".json")),
        limitations=["Historical signal outcomes, not live recommendation audit","Overlapping windows and survivorship bias","No automatic strategy optimization","Raw vendor data not permanently archived"]))
    # Queryable SQLite database is regenerated locally, not committed as a binary.
    db=sqlite3.connect(":memory:")
    db.execute("create table outcomes(ticker text,horizon integer,bucket text,n integer,win real,median_excess real)")
    db.executemany("insert into outcomes values(?,?,?,?,?,?)",[(r["ticker"],r["horizon"],r["mos_bucket_lower"],r["n"],r["benchmark_win_rate"],r["median_excess"]) for r in outcomes])
    print(db.execute("select count(*) from outcomes").fetchone())
if __name__=="__main__": main()
