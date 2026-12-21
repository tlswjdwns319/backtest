# External strategy audit — 2026-12-21

Research only. No changes to Sonar or main; no orders. Executions were in an isolated local scratch environment, then scripts saved here. Network-loading wrappers were not executed from GitHub Actions.

## Day Trader Skill
Source: https://github.com/Jakeschincariol/day-trader-skill; public SPY 5m source: https://github.com/BrianWeiss1/StockList/blob/main/5min_data_SPY_2015_to_2024.csv (blob cbdccf85f54d346a79c521575b2e8a09b25a61e6).
Cleaned 2,309 full sessions (2015-01-05–2024-04-30); 4,758 exact duplicate in-session bars removed, 18 incomplete sessions discarded; no conflicting duplicates or invalid in-session OHLC. Dataset provided by third party; no independent vendor cross-validation.
First 59 sessions are warm-up; evaluation 2015-04-28–2024-04-30. 15m opening-range breakout, 1R stop at midpoint, 1R target, end-of-day exit; next bar open simulated execution, gaps through stop adversely filled, stop first if both touched; 1% risk budget, gross max 100%, no cash interest. 10,000 numpy replays per signal, preceding 59 full sessions only, slot +/-2; NumPy RNG differs from original Python RNG, so estimates are not bit-for-bit identical. Signals with invalid bracket at next open skipped. Single ETF; not the full scanner or complete 11-skill suite. Cost = fixed all-in round-trip bps; tax and FX omitted.

| Strategy | n | compounded return at 2bps | CAGR | MDD |
|---|---:|---:|---:|---:|
| SPY buy-and-hold | 1 | +178.95% | +12.06% | -33.82% |
| ORB | 1693 | -24.87% | -3.13% | -26.29% |
| MC expected R positive | 772 | -17.45% | -2.11% | -18.49% |
| MC expected R > friction | 152 | -8.03% | -0.93% | -8.95% |

At no cost, ORB +5.31%, MC-positive -3.72%; at 5bps ORB -54.74%, MC-positive -34.47%, net MC -1.07% (11 trades); at 10bps net MC +0.088% (2 trades, uninformative).
SPY buy-and-hold is from this same published price series. Short sessions omitted and no independent dividend/source reconciliation.

## AI Hedge Fund
Source: https://github.com/virattt/ai-hedge-fund. Prior synthetic risk arithmetic tests: 1,000 passed. Full LLM-persona backtest not executed (Financial Datasets/model credentials and historical snapshots unavailable). One original quant model uses earnings beat/miss direction (PEAD), so test direction against independent published event file https://github.com/dylan-jeon/earnings-surprise-analysis/blob/main/output/pead_full_results.csv (blob 2a7d3b0d9d427451c7c902a6c975af62117fc74f). 21,880 events, 499 tickers (2015–2026). To discard initial announcement reaction, subtract CAR at day 3 from subsequent accumulated abnormal return; this is a difference in abnormal returns measured vs pre-event price, not exact executable trade return. Direction = long beat, short miss; includes no borrow costs, risk constraints, nor actual portfolio or AI personas. Current-index constituent selection creates survivorship bias.
At days 3–5: 20,502 directional events; mean signed CAR difference +0.0339 pp. 3–20: 20,482, +0.2942 pp. 3–60: 20,028, +0.4343 pp. Win 50.3% in 3–60. 2015–2019 vs 2020–2024 Apr, 3–60 signed CAR difference +0.493pp vs +0.392pp. 2020–2024 Apr miss-short alone -0.231pp. These are event-level gross results, not cumulative fund performance. Full model uses 8-K freshness/filing priority etc not reproduced.

## Existing value backtest baseline
From main results/backtest_signals_forward.csv, blob c2d529c78524fc338c2ef591bbacd17edfde3c1b. 3y forward windows from 2015-04-28 to 2021-04-30 (so end dates around 2024-04), exclude GOOG duplicate. No new portfolio backtest; reaggregation of prior point-in-time valuation-engine report, not Sonar autonomous AI accounts.

| Safety margin | Observations | Median 3y return | Median SPY excess return | SPY outperformance |
|---|---:|---:|---:|---:|
| None | 1008 | 57.55% | 8.47pp | 56.85% |
| >=10% | 156 | 78.16% | 33.14pp | 69.23% |
| >=20% | 99 | 78.02% | 31.76pp | 61.62% |
| >=30% | 65 | 42.67% | -5.23pp | 46.15% |

Observations overlap; present-day stock selection creates survivorship bias. Not comparable as a compounded account return. No claims of future alpha. Do not integrate external strategies into main before validation across multiple tickers and out-of-sample portfolio replay.
