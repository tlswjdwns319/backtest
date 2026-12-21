"""Re-run the delayed event test; NOT an AI Hedge Fund portfolio backtest."""
import csv, urllib.request, hashlib, io, statistics
URL="https://raw.githubusercontent.com/dylan-jeon/earnings-surprise-analysis/main/output/pead_full_results.csv"
BLOB="2a7d3b0d9d427451c7c902a6c975af62117fc74f"
raw=urllib.request.urlopen(URL,timeout=90).read()
assert hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()==BLOB
rows={}
for r in csv.DictReader(io.StringIO(raw.decode())):
    rows.setdefault((r["ticker"],r["earnings_date"]),r)
rows=list(rows.values())
for start,end in [("2015-01-01","2026-07-01"),("2015-01-01","2019-12-31"),("2020-01-01","2024-04-30")]:
    group=[r for r in rows if start<=r["earnings_date"]<=end]
    print(start,end,len(group),len({r["ticker"] for r in group}))
    for h in [5,10,20,40,60]:
        ys=[]
        for r in group:
            if not r["surprise_pct"] or not r["car_3d"] or not r[f"car_{h}d"]: continue
            s=float(r["surprise_pct"])
            if not s: continue
            edge=float(r[f"car_{h}d"])-float(r["car_3d"])
            ys.append((s,edge))
        print(h,len(ys),statistics.mean(e for s,e in ys if s>0),statistics.mean(-e for s,e in ys if s<0),statistics.mean(e if s>0 else -e for s,e in ys))
