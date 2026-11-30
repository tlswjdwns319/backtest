"""Prospective model signals; never orders. Entry is next available trading close."""
import json, math, os
from pathlib import Path
from datetime import datetime, timezone
import pandas as pd
from . import prices

ROOT=Path("research_history/live")
def save(p,x):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(x,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False)+"\n")
def hypothesis(mos):
    return "discount_ge_20" if mos >= 20 else "control"


def consolidate(root=ROOT):
    """옛 형식(날짜_종목.json 파일 다수)을 날짜별 파일 1개(리스트)로 합친다. 반복 실행해도 안전."""
    d = Path(root) / "signals"
    if not d.exists():
        return
    legacy = {}
    for p in sorted(d.glob("*_*.json")):
        legacy.setdefault(p.name.split("_")[0], []).append(p)
    for day, files in legacy.items():
        target = d / f"{day}.json"
        rows = json.loads(target.read_text()) if target.exists() else []
        have = {r["ticker"] for r in rows}
        for f in files:
            r = json.loads(f.read_text())
            if r["ticker"] not in have:
                rows.append(r)
                have.add(r["ticker"])
        rows.sort(key=lambda r: r["ticker"])
        save(target, rows)  # 먼저 새 파일을 쓰고
        for f in files:      # 그 다음에 옛 파일 삭제(중간 실패해도 데이터 유실 없음)
            f.unlink()


def load_signals(root=ROOT):
    d = Path(root) / "signals"
    out = []
    for p in sorted(d.glob("*.json")) if d.exists() else []:
        x = json.loads(p.read_text())
        out += x if isinstance(x, list) else [x]
    return out


def record(rows, now, root=ROOT, commit=None):
    """오늘 날짜 파일에 종목별 신호를 1회만 기록(이미 있으면 건드리지 않음)."""
    p = Path(root) / "signals" / f"{now.date()}.json"
    cur = json.loads(p.read_text()) if p.exists() else []
    have = {r["ticker"] for r in cur}
    for r in rows:
        mos = r.get("mos")
        if mos is None or not math.isfinite(mos) or r["ticker"] in have:
            continue
        cur.append({"ticker": r["ticker"], "observed_utc": now.isoformat(), "price_date": r["price_date"],
                    "observed_price": r["price"], "fair_base": r["fair_base"], "mos": mos,
                    "hypothesis": hypothesis(mos), "source_commit": commit})
    cur.sort(key=lambda r: r["ticker"])
    if cur:
        save(p, cur)


def main():
    now=pd.Timestamp.now(tz="UTC")
    consolidate()
    rows=json.loads(Path("results/current_valuation.json").read_text())
    record(rows, now, commit=os.getenv("GITHUB_SHA"))
    signals=load_signals()
    cache="data/raw/px"
    histories={}
    for t in sorted({"SPY"}|{s["ticker"] for s in signals}):
        try: histories[t]=prices.load_price(t,cache)["Adj Close"]
        except Exception as e: print(t,str(e))
    out=[]
    for s in signals:
        t=s["ticker"]
        if t not in histories or "SPY" not in histories: continue
        joint=pd.concat([histories[t],histories["SPY"]],axis=1,join="inner").dropna()
        after=pd.Timestamp(s["observed_utc"]).tz_convert("America/New_York").tz_localize(None).normalize()
        eligible=joint.loc[joint.index>after]
        for days in (30,90,365,1095):
            row=dict(signal=s["observed_utc"],ticker=t,hypothesis=s["hypothesis"],days=days,status="pending")
            if len(eligible):
                entry=eligible.index[0]
                row["entry"]=str(entry.date())
                end=eligible.loc[eligible.index>=entry+pd.Timedelta(days=days)]
                if len(end):
                    ratio=end.iloc[0].to_numpy()/eligible.iloc[0].to_numpy()-1
                    row.update(status="matured",end=str(end.index[0].date()),ret=float(ratio[0]),benchmark=float(ratio[1]),excess=float(ratio[0]-ratio[1]))
            out.append(row)
    save(ROOT/"outcomes.json",out)
    print("signals",len(signals),"matured",sum(x["status"]=="matured" for x in out))
if __name__=="__main__": main()
