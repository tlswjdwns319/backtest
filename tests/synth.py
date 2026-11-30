"""테스트 전용 합성 데이터(결과 아님). 실제 결과 파일에는 절대 사용하지 않는다."""
import numpy as np, pandas as pd
from src import config as C

def make(seed=0, years=16):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2009-01-02", periods=int(252*years))
    px, raw = {}, {}
    for t in C.TICKERS + C.ETFS + [C.BENCH]:
        r = rng.normal(0.0004, 0.012, len(idx))
        close = 50*np.exp(np.cumsum(r))
        div = np.zeros(len(idx)); div[::63] = close[::63]*0.005
        adj = close*np.exp(np.cumsum(np.where(div>0, 0.005, 0)))
        sp = np.zeros(len(idx))
        px[t] = pd.DataFrame({"Close": close, "Adj Close": adj, "Dividends": div, "Stock Splits": sp}, index=idx)
        ends = pd.date_range("2008-12-31", periods=int(years), freq="YE")
        eps = 2*np.exp(np.cumsum(rng.normal(0.06, 0.1, len(ends))))
        sh = 1e9*np.ones(len(ends))
        def ser(v):
            e = pd.DatetimeIndex(ends).astype("datetime64[s]")
            return pd.DataFrame({"val": v, "filed": pd.DatetimeIndex(ends + pd.Timedelta(days=55)).astype("datetime64[us]")}, index=e)
        raw[t] = {"eps": ser(eps), "shares": ser(sh), "ni": ser(eps*sh), "rev": ser(eps*sh*6),
                  "ocf": ser(eps*sh*1.3), "capex": ser(eps*sh*0.3), "equity": ser(eps*sh*8),
                  "opinc": ser(eps*sh*1.4), "debt": ser(eps*sh*2), "cash": ser(eps*sh*1),
                  "divps": ser(eps*0.3), "buyback": ser(eps*sh*0.2), "intexp": ser(eps*sh*0.1),
                  "da": ser(eps*sh*0.2), "tax": ser(eps*sh*0.3), "pretax": ser(eps*sh*1.3)}
    return dict(px=px, raw=raw, info={}, errors={}, meta={})
