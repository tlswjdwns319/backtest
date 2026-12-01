import json
from pathlib import Path
import yfinance as yf
import pandas as pd
out={}
for code in ["360750","379810","458730","482730","0008S0"]:
    t=yf.Ticker(code+".KS")
    try:
        h=t.history(start="2026-03-31",end="2026-12-01",auto_adjust=False,actions=True)
        h.index=h.index.tz_localize(None)
        a=h.loc["2026-03-31"]; b=h.loc["2026-11-30"]
        out[code]={"start":float(a["Close"]),"end":float(b["Close"]),"total_return":float(b["Adj Close"]/a["Adj Close"]-1),"distributions":float(h.iloc[1:]["Dividends"].sum())}
    except Exception as e: out[code]={"error":str(e)}
p=Path("results/kr_etf_returns.json")
p.write_text(json.dumps(out,indent=2,allow_nan=False))
print(p.read_text())
if any("error" in x for x in out.values()): raise RuntimeError("Incomplete data")
