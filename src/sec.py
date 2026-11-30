"""SEC EDGAR companyfacts 수집/추출. 공시일(filed) 기준 point-in-time 보존."""
import json
import os
import time

import numpy as np
import pandas as pd
import requests

UA = os.environ.get("SEC_USER_AGENT") or "Backtest Research tlswjdwns319@users.noreply.github.com"

# SEC 티커 파일이 막혀도 동작하도록 고정 CIK(공개 식별자) 폴백
CIK_FALLBACK = {"AAPL": 320193, "AMZN": 1018724, "MSFT": 789019, "GOOGL": 1652044, "WMT": 104169, "KO": 21344,
                "CB": 896159, "BAC": 70858, "CVX": 93410, "AXP": 4962, "PGR": 80661, "CI": 1739940, "NVDA": 1045810,
                "PEP": 77476, "T": 732717, "ABNB": 1559720, "BRK-B": 1067983, "NKE": 320187}
HDR = {"User-Agent": UA, "Accept-Encoding": "gzip, deflate"}

TAGS = {
    "rev": [("Revenues", "USD"), ("RevenueFromContractWithCustomerExcludingAssessedTax", "USD"),
            ("RevenueFromContractWithCustomerIncludingAssessedTax", "USD"), ("SalesRevenueNet", "USD")],
    "ni": [("NetIncomeLoss", "USD"), ("ProfitLoss", "USD")],
    "eps": [("EarningsPerShareDiluted", "USD/shares"), ("EarningsPerShareBasicAndDiluted", "USD/shares"),
            ("EarningsPerShareBasic", "USD/shares")],
    "shares": [("WeightedAverageNumberOfDilutedSharesOutstanding", "shares"),
               ("WeightedAverageNumberOfSharesOutstandingBasic", "shares"),
               ("WeightedAverageNumberOfSharesOutstandingBasicAndDiluted", "shares")],
    "ocf": [("NetCashProvidedByUsedInOperatingActivities", "USD"),
            ("NetCashProvidedByUsedInOperatingActivitiesContinuingOperations", "USD")],
    "capex": [("PaymentsToAcquirePropertyPlantAndEquipment", "USD"),
              ("PaymentsToAcquireProductiveAssets", "USD"), ("PaymentsForCapitalImprovements", "USD")],
    "opinc": [("OperatingIncomeLoss", "USD")],
    "equity": [("StockholdersEquity", "USD"),
               ("StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest", "USD")],
    "debt": [("LongTermDebt", "USD"), ("LongTermDebtNoncurrent", "USD")],
    "cash": [("CashAndCashEquivalentsAtCarryingValue", "USD")],
    "divps": [("CommonStockDividendsPerShareDeclared", "USD/shares"),
              ("CommonStockDividendsPerShareCashPaid", "USD/shares")],
    "buyback": [("PaymentsForRepurchaseOfCommonStock", "USD")],
    "intexp": [("InterestExpense", "USD"), ("InterestExpenseDebt", "USD")],
    "da": [("DepreciationDepletionAndAmortization", "USD"), ("DepreciationAndAmortization", "USD"),
           ("DepreciationAmortizationAndAccretionNet", "USD")],
    "tax": [("IncomeTaxExpenseBenefit", "USD")],
    "pretax": [("IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest", "USD"),
               ("IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments", "USD")],
}
INSTANT = {"equity", "debt", "cash"}


def _get(url, tries=5):
    last = None
    for i in range(tries):
        try:
            r = requests.get(url, headers=HDR, timeout=60)
            if r.status_code == 200:
                return r
            last = f"HTTP {r.status_code} {r.text[:120]!r}"
        except Exception as e:  # noqa: BLE001
            last = repr(e)
        time.sleep(1.5 * (i + 1))
    raise RuntimeError(f"GET 실패 {url}: {last}")


def cik_map():
    try:
        data = _get("https://www.sec.gov/files/company_tickers.json", tries=2).json()
        m = {v["ticker"].upper(): int(v["cik_str"]) for v in data.values()}
        m.update({k: v for k, v in CIK_FALLBACK.items() if k not in m})
        return m
    except Exception as e:  # noqa: BLE001
        print("티커 파일 실패, 고정 CIK 사용:", e)
        return dict(CIK_FALLBACK)


def fetch_facts(cik, cache_dir):
    os.makedirs(cache_dir, exist_ok=True)
    path = os.path.join(cache_dir, f"CIK{cik:010d}.json")
    if os.path.exists(path) and time.time() - os.path.getmtime(path) < 86400:
        with open(path) as f:
            return json.load(f)
    time.sleep(0.2)
    d = _get(f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik:010d}.json").json()
    with open(path, "w") as f:
        json.dump(d, f)
    return d


def extract(facts_json):
    """연간(10-K) 값만, 기간종료일별로 '최초 공시' 값을 채택(사후 수정 값 배제)."""
    gaap = facts_json.get("facts", {}).get("us-gaap", {})
    out = {}
    for key, cands in TAGS.items():
        rows = {}
        for tag, unit in cands:
            node = gaap.get(tag, {}).get("units", {}).get(unit)
            if not node:
                continue
            tmp = {}
            for e in node:
                if not str(e.get("form", "")).startswith("10-K"):
                    continue
                end = pd.Timestamp(e["end"])
                if key in INSTANT:
                    if "start" in e:
                        continue
                else:
                    if "start" not in e:
                        continue
                    dur = (end - pd.Timestamp(e["start"])).days
                    if not 340 <= dur <= 380:
                        continue
                filed = pd.Timestamp(e["filed"])
                if end not in tmp or filed < tmp[end][1]:
                    tmp[end] = (float(e["val"]), filed)
            for end, v in tmp.items():
                rows.setdefault(end, v)  # 태그 우선순위: 앞선 태그가 있으면 유지
        if rows:
            df = pd.DataFrame({"val": [v[0] for v in rows.values()],
                               "filed": [v[1] for v in rows.values()]},
                              index=pd.DatetimeIndex(list(rows.keys()))).sort_index()
        else:
            df = pd.DataFrame({"val": [], "filed": []}, index=pd.DatetimeIndex([]))
        out[key] = df
    return out
