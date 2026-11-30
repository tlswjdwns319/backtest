# Research storage policy
- Existing valuation and index mix calculations unchanged.
- Valuation raw price and SEC caches restored across Actions runs; existing 12h price and 24h filing freshness rules remain. Actions caches may expire or be evicted; not permanent source archives.
- Each successful calculation records SHA256 of results, source code and available raw inputs under research_history/. Historical result content remains in Git commits and Actions artifacts; ledger hashes are not copies of raw data.
- Index mix monthly_inputs.csv is reusable historical input; raw Yahoo/FRED/French source caching for this study is not yet implemented.
- No private amounts, secrets, or account information. No Sonar changes. Cache and ledger are not AI training.
