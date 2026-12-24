"""과열 지표가 뜨면 매수를 쉬는 규칙 시험. 규칙은 requests/hot_indicator_pause.md."""
import json
import numpy as np
import pandas as pd

YEARS = 10


def signals(h):
    c = h["Close"]
    lo, hi = h["Low"].rolling(14).min(), h["High"].rolling(14).max()
    k = (100 * (c - lo) / (hi - lo)).rolling(3).mean()
    dev = c / c.rolling(20).mean() - 1
    return (dev > 0) & (k >= 80), (dev < 0) & (k < 50), k.notna() & dev.notna()


def final(px, deposit, hot, cool, rule, rate):
    """hot, cool은 전날 기준으로 이미 한 칸 밀린 값. 끝날 때 남은 현금도 더한다."""
    sh = cash = 0.0
    wait, g = False, (1 + rate) ** (1 / 252)
    for p, d, h, c in zip(px, deposit, hot, cool):
        cash = cash * g + d
        if rule == "R1":
            wait = h
        elif rule == "R2":
            wait = h or (wait and not c)
        if cash and not wait:
            sh += cash / p
            cash = 0.0
    return sh * px[-1] + cash


def main():
    import yfinance as yf
    out = {}
    for sym in ("QQQ", "SPY"):
        h = yf.Ticker(sym).history(period="max", auto_adjust=True).dropna(subset=["Close"])
        h.index = h.index.tz_localize(None).normalize()
        hot, cool, ok = signals(h)
        h, hot, cool = h[ok], hot[ok], cool[ok]
        c = h["Close"]
        o = {"from": str(c.index[0].date()), "to": str(c.index[-1].date()), "hot_days": float(hot.mean()),
             "last": [bool(hot.iloc[-1]), float(c.iloc[-1])]}
        for n in (20, 60, 252):
            f = c.shift(-n) / c - 1
            o[f"fwd{n}"] = {"hot": [float(f[hot].mean()), float((f[hot] > 0).mean())],
                            "other": [float(f[~hot].mean()), float((f[~hot] > 0).mean())]}
        H, C = hot.shift(1, fill_value=False).to_numpy(), cool.shift(1, fill_value=False).to_numpy()
        per = c.index.to_period("M")
        first = ~per.duplicated()
        starts = [i for i in np.flatnonzero(first) if c.index[i] + pd.DateOffset(years=YEARS) <= c.index[-1]]
        px = c.to_numpy()
        for dep_name, dep in (("daily", np.ones(len(c))), ("monthly", first.astype(float))):
            for rate in (0.0, 0.03):
                r = {"R1": [], "R2": []}
                for i in starts:
                    j = c.index.searchsorted(c.index[i] + pd.DateOffset(years=YEARS))
                    a = [final(px[i:j], dep[i:j], H[i:j], C[i:j], k, rate) for k in ("R0", "R1", "R2")]
                    r["R1"].append(a[1] / a[0] - 1)
                    r["R2"].append(a[2] / a[0] - 1)
                for k, v in r.items():
                    v = np.array(v)
                    o[f"{dep_name} rate{rate} {k}"] = {"n": len(v), "median": float(np.median(v)), "min": float(v.min()),
                                                      "max": float(v.max()), "win": float((v > 0).mean())}
        out[sym] = o
    print("RESULT " + json.dumps(out))


if __name__ == "__main__":
    main()
