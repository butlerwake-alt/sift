# New paper experiments — November 28, 2026 (viral-prompt check)

Frozen rules. No parameter tuning. Paper only. **Viral-prompt check: these are not winners.**

| ID | Name | Category |
|----|------|----------|
| B-NEW-5 | Trend Rider (daily, BTC+ETH) | Bot Strategy |
| S-NEW-5 | QQQ 200-day band (unlevered) | Stock Strategy |

> November 2026 already used `B-NEW-4` / `S-NEW-4` (band rebalance / ETF trend). These viral-prompt trackers continue the series as **B-NEW-5** / **S-NEW-5** so existing ledgers stay untouched.

- Forward start: **2026-11-28**, $10,000 each. Both start in cash (BTC/ETH below 200-SMA; QQQ below its 1% band).
- B-NEW-5: Coinbase daily BTC/ETH; 0.375%/side; cash earns 0; max 2×50% slots; trailing 3×ATR14. Benchmarks: BTC buy-and-hold, 50/50 BTC/ETH.
- S-NEW-5: Yahoo QQQ 200-day ±1% band (unlevered; the X post used QLD); 0.075%/side; cash earns BIL. Benchmarks: QQQ, SPY buy-and-hold.
- Desk drawdown limit: 10% — both historical paths breach it (badge on). Tracker only, not candidates for real money.
- Update: `python3 paper_tests/new_2026_12/update_daily.py` (also called from `publish.sh` after the Nov updater). Merges into `new_experiments_data.js` without rewriting Nov ledgers, `data.js`, or `memescan/data/`.
- Site: `bots.html`, `scoreboard.html`, homepage paper bots. On-site note: “Viral-prompt check: these are not winners.”
- Checks: `python3 paper_tests/new_2026_12/test_new_bots.py`.
