"""TIGER 미국3개지수액티브(0273T0) 실질 종목 비중 수집기. 표준 라이브러리만 사용.

목표비중(S&P500 40, 나스닥100 40, 미국배당다우존스 20)에 지수별 미국 ETF 구성종목을 곱해 합산한다.
검증에 실패하면 예외를 던지고 기존 결과를 덮어쓰지 않는다.
"""
import csv
import json
import re
import time
import urllib.request
from datetime import date, datetime, timezone
from pathlib import Path

RAW = "https://raw.githubusercontent.com/daggerok/{repo}/HEAD/api/{slug}/funds/{ticker}/"
# ticker: (repo, slug, 최소 종목수, 최대 종목수)
SOURCES = {
    "SPY": ("SPDR", "spdr", 490, 515),
    "IVV": ("iShares", "ishares", 490, 515),
    "QQQM": ("Invesco", "invesco", 95, 112),
    "SCHD": ("Schwab", "schwab", 90, 110),
}
MIX = {"SPY": 0.4, "QQQM": 0.4, "SCHD": 0.2}
ALIAS = {"GOOGL": "GOOG", "FOXA": "FOX", "NWSA": "NWS", "BRKB": "BRK.B", "BRK B": "BRK.B",
         "BRK/B": "BRK.B", "BFB": "BF.B", "BF B": "BF.B", "BF/B": "BF.B"}
NOT_STOCK = {"AGPXX"}
MAX_AGE_DAYS = 10
OUT = Path("results/etf_lookthrough")


def fetch(url):
    for attempt in range(3):
        try:
            with urllib.request.urlopen(url, timeout=60) as r:
                return json.load(r)
        except Exception:
            if attempt == 2:
                raise
            time.sleep(5 * (attempt + 1))


def number(value):
    text = str(value).replace("%", "").replace(",", "").strip()
    return 0.0 if text in ("", "-", "--", "—", "None") else float(text)


def clean(text):
    """외부 문자열을 CSV, Markdown에 넣기 전에 정리한다."""
    return re.sub(r"[^A-Za-z0-9 .,&'()/-]", "", str(text)).lstrip("=+-@ ")[:60]


def parse(rows):
    """행 목록을 (티커별 비중 %, 이름, 현금 및 선물 등 %)로 바꾼다. 합계는 100%로 맞춘다."""
    weights, names, other = {}, {}, 0.0
    for r in rows:
        weight = number(r.get("Weight", r.get("Market Weight")))
        ticker = str(r.get("Ticker", ""))
        kind = str(r.get("Asset Class", r.get("Asset Category", "")))
        if (not re.fullmatch(r"[A-Z]{1,5}([./ ]?[A-Z])?", ticker) or ticker in NOT_STOCK
                or re.search("Cash|Money|Future|Currency", kind)
                or re.search(r"EMINI|E-MINI", str(r.get("Name", "")).upper())):
            other += weight
            continue
        ticker = ALIAS.get(ticker, ticker)
        weights[ticker] = weights.get(ticker, 0.0) + weight
        names.setdefault(ticker, clean(r.get("Name", ticker)))
    total = sum(weights.values()) + other
    if not 97 <= total <= 103:
        raise ValueError(f"비중 합계 이상: {total}")
    return {k: v * 100 / total for k, v in weights.items()}, names, other * 100 / total


def load(ticker):
    repo, slug, low, high = SOURCES[ticker]
    base = RAW.format(repo=repo, slug=slug, ticker=ticker)
    info = fetch(base + "meta.json")["holdings"]
    rows = []
    for page in info["pages"]:
        if not re.fullmatch(r"(\./)?holdings/\d{3}\.json", page):
            raise ValueError(f"{ticker}: 예상 밖 경로")
        data = fetch(base + page.removeprefix("./"))
        rows += [r if isinstance(r, dict) else dict(zip(data["headers"], r)) for r in data["rows"]]
    weights, names, other = parse(rows)
    if not low <= len(weights) <= high:
        raise ValueError(f"{ticker}: 종목수 이상 {len(weights)}")
    return weights, names, other, as_date(info.get("asOfDate"))


def as_date(text):
    for fmt in ("%Y-%m-%d", "%d-%b-%Y", "%b %d %Y"):
        try:
            return datetime.strptime(str(text), fmt).date()
        except ValueError:
            pass
    return None


def combine(funds, mix=MIX):
    names = {}
    for t in mix:
        for k, v in funds[t][1].items():
            names.setdefault(k, v)
    rows = []
    for k, name in names.items():
        parts = {t: funds[t][0].get(k, 0.0) * w for t, w in mix.items()}
        rows.append({"ticker": k, "name": name, "weight": sum(parts.values()), **parts})
    rows.sort(key=lambda r: (-r["weight"], r["ticker"]))
    return rows, sum(funds[t][2] * w for t, w in mix.items())


def validate(funds, today):
    for t in MIX:
        as_of = funds[t][3]
        if as_of is None or (today - as_of).days > MAX_AGE_DAYS:
            raise ValueError(f"{t}: 기준일이 없거나 오래됨 {as_of}")
    spy, ivv = funds["SPY"][0], funds["IVV"][0]
    gap = max(abs(spy.get(k, 0) - ivv.get(k, 0)) for k in set(spy) | set(ivv))
    if gap > 0.5:
        raise ValueError(f"SPY와 IVV 교차검증 실패: {gap:.3f}%p")
    return gap


def previous():
    path = OUT / "holdings.csv"
    if not path.exists():
        return {}
    with path.open(encoding="utf-8") as f:
        return {r["ticker"]: float(r["weight_pct"]) for r in csv.DictReader(f) if r["ticker"] != "CASH"}


def report(rows, other, meta, old):
    lines = ["# TIGER 미국3개지수액티브 실질 종목 비중", "",
             f"- 수집 시각(UTC): {meta['collected_utc']}",
             "- 구성종목 기준일: " + ", ".join(f"{k} {v}" for k, v in meta["as_of"].items()),
             f"- 기업 수 {len(rows)}, 현금 및 선물 등 {other:.3f}%, SPY와 IVV 최대 차이 {meta['spy_ivv_max_gap_pp']:.3f}%p",
             "- 계산: 목표비중 40/40/20 기준. 펀드의 당일 실제 편입비중이 아님",
             "- 원본: 운용사 파일을 제3자(github.com/daggerok)가 모은 것",
             "- 전체 종목: [holdings.csv](holdings.csv)", ""]
    if old:
        new = {r["ticker"]: r["weight"] for r in rows}
        added, removed = sorted(set(new) - set(old)), sorted(set(old) - set(new))
        moves = sorted(((new[k] - old[k], k) for k in set(new) & set(old)), key=lambda x: -abs(x[0]))[:10]
        lines += ["## 직전 수집 대비", "",
                  f"- 편입: {', '.join(added) or '없음'}", f"- 제외: {', '.join(removed) or '없음'}",
                  "- 변동 상위: " + ", ".join(f"{k} {d:+.3f}%p" for d, k in moves), ""]
    lines += ["## 상위 100", "", "| 순위 | 티커 | 기업 | 비중 | 100만원당 |", "|---:|---|---|---:|---:|"]
    lines += [f"| {i} | {r['ticker']} | {r['name']} | {r['weight']:.3f}% | {r['weight'] * 10000:,.0f}원 |"
              for i, r in enumerate(rows[:100], 1)]
    return "\n".join(lines) + "\n"


def main():
    funds = {t: load(t) for t in SOURCES}
    now = datetime.now(timezone.utc)
    gap = validate(funds, now.date())
    rows, other = combine(funds)
    old = previous()
    meta = {"collected_utc": now.strftime("%Y-%m-%d %H:%M"),
            "as_of": {t: str(funds[t][3]) for t in MIX},
            "companies": len(rows), "other_pct": other, "spy_ivv_max_gap_pp": gap}
    OUT.mkdir(parents=True, exist_ok=True)
    text = report(rows, other, meta, old)
    with (OUT / "holdings.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["rank", "ticker", "name", "weight_pct", "sp500_part", "nasdaq_part", "dividend_part"])
        for i, r in enumerate(rows, 1):
            w.writerow([i, r["ticker"], r["name"]] + [f"{r[k]:.6f}" for k in ("weight", "SPY", "QQQM", "SCHD")])
        w.writerow(["", "CASH", "cash and futures", f"{other:.6f}", "", "", ""])
    (OUT / "README.md").write_text(text, encoding="utf-8")
    (OUT / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(meta, ensure_ascii=False))


if __name__ == "__main__":
    main()
