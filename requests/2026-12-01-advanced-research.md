# Advanced research
Five independent modules: joint circular block bootstrap (100,000 paths, 12-month blocks, sensitivity 3 and 36), historical and synthetic stress, configurable lifecycle accounts, training/holdout allocation grid, historical filing-date factor comparisons.

Run locally: python -m src.factor_inputs; python -m src.advanced_research
Public output: results/advanced_research/report.json, normalized units only.
Private lifecycle: python -m src.advanced_research --private-config /outside/repo/config.json --private-output /outside/repo/result.json --paths 10000
Configuration shape: src.advanced_research.example(). Do not commit private files. Account taxes are user-supplied effective rates, not statutory tax rules. No trading, no changes to existing valuation assumptions.
Historical source is the existing 1996–2025 monthly dataset including pre-SCHD dividend proxy. Results are conditional on sample. No guarantee of future success. Factor observations cover existing company sample only, not a point-in-time market universe; missing SEC inputs remain unavailable. Historical stress is monthly, not daily. Synthetic stagnation is not actual Japan data.
