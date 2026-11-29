# New paper experiments — November 28, 2026 (viral-prompt / viral-claim check)

Frozen rules. No parameter tuning. Paper only. **Viral-prompt / viral-claim check: these are not winners.**

| ID | Name | Category |
|----|------|----------|
| B-NEW-5 | Trend Rider (daily, BTC+ETH) | Bot Strategy |
| S-NEW-5 | QQQ 200-day band (unlevered) | Stock Strategy |
| S-NEW-6 | Williams %R(2) Dip (SPY) | Stock Strategy |

> November 2026 already used `B-NEW-4` / `S-NEW-4` (band rebalance / ETF trend). These trackers continue the series as **B-NEW-5** / **S-NEW-5** / **S-NEW-6** so existing ledgers stay untouched.

- Forward start: **2026-11-28**, $10,000 each. Books start in cash.
- B-NEW-5: Coinbase daily BTC/ETH; 0.375%/side; cash earns 0; max 2×50% slots; trailing 3×ATR14. Benchmarks: BTC buy-and-hold, 50/50 BTC/ETH. Badge: viral-prompt check.
- S-NEW-5: Yahoo QQQ 200-day ±1% band (unlevered; the X post used QLD); 0.075%/side; cash earns BIL. Benchmarks: QQQ, SPY buy-and-hold. Badge: viral-prompt check.
- S-NEW-6: Yahoo SPY Williams %R(2) dip (entry %R < −90, exit close > prior high or %R > −30); market-on-close; 0.075%/side; cash earns BIL. Benchmark: SPY buy-and-hold. Badge: **Viral-claim check**. Source: [@QuantifiedStrat](https://x.com/i/status/2122298651984740525).
- Desk drawdown limit: 10% — historical paths breach it (badge on). Tracker only, not candidates for real money.
- Update: `python3 paper_tests/new_2026_12/update_daily.py` (also called from `publish.sh` after the Nov updater). Merges into `new_experiments_data.js` without rewriting Nov ledgers, `data.js`, or `memescan/data/`.
- Site: `bots.html`, `scoreboard.html`, homepage paper bots.
- Checks: `python3 paper_tests/new_2026_12/test_new_bots.py`.
