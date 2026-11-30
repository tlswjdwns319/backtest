"""가격 수집(Yahoo via yfinance). 수정주가(배당+분할 반영)로 총수익률 계산."""
import os
import time

import pandas as pd


def _clean(df):
    df = df.copy()
    df.index = pd.DatetimeIndex(df.index).tz_localize(None).normalize()
    df = df[~df.index.duplicated(keep="last")].sort_index()
    for c in ["Close", "Adj Close", "Dividends", "Stock Splits"]:
        if c not in df:
            df[c] = 0.0
    return df[["Close", "Adj Close", "Dividends", "Stock Splits"]].dropna(subset=["Close", "Adj Close"])


def load_price(ticker, cache_dir, tries=4):
    import yfinance as yf
    os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, f"{ticker}.csv")
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < 43200:
        return _clean(pd.read_csv(path, index_col=0, parse_dates=True))
    last = None
    for i in range(tries):
        try:
            df = yf.Ticker(ticker).history(period="max", auto_adjust=False, actions=True)
            if len(df) > 100:
                df = _clean(df)
                df.to_csv(path)
                return df
            last = "빈 응답"
        except Exception as e:  # noqa: BLE001
            last = repr(e)
        time.sleep(2 * (i + 1))
    raise RuntimeError(f"가격 수집 실패 {ticker}: {last}")


def load_info(ticker):
    """Forward PER/PEG 등 컨센서스 의존 값(감사 안 된 보조 지표). 실패하면 빈 dict."""
    try:
        import yfinance as yf
        i = yf.Ticker(ticker).info or {}
        return {k: i.get(k) for k in ["forwardPE", "trailingPegRatio", "pegRatio", "forwardEps"]}
    except Exception:  # noqa: BLE001
        return {}
