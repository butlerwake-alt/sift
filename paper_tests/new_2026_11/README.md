# New paper experiments — November 27, 2026

Frozen rules. No parameter tuning. Paper only.

| ID | Name | Category |
|----|------|----------|
| S-NEW-1 | Turn of the Month (SPY) | Stock Strategy |
| S-NEW-2 | 3 Days Down Overnight (SPY) | Stock Strategy |
| S-NEW-3 | Asset-Class Momentum Top 3 | Stock Strategy |
| S-NEW-4 | ETF Trend & Cash | Stock Strategy |
| B-NEW-1 | BTC/ETH Monthly Rotation Bot | Crypto Bot |
| B-NEW-2 | Cash-and-Carry Bot (BTC, 1x hedged) | Crypto Bot |
| B-NEW-3 | Spot Grid Bot (BTC, frozen) | Crypto Bot |
| B-NEW-4 | BTC/ETH Band Rebalance | Crypto Bot |

- Forward start: 2026-11-27, $10,000 each.
- Costs: 1.5× desk fee/slippage; idle cash earns BIL where allowed. Base-cost and doubled-cost holdouts are reported for S-NEW-4 and B-NEW-4.
- Desk drawdown limit: 10% (badge on breach; pause only if a documented risk rule requires it).
- Update: `python3 paper_tests/new_2026_11/update_daily.py` (also called from `publish.sh`). Re-runs overwrite forward ledgers deterministically (no duplicate fills).
- Site: homepage `#paper-bots`, `bots.html` (list + `?id=` detail), `scoreboard.html`.
- Does not modify existing desk strategies, `data.js` inputs, or `memescan/data/`.
- Checks: `python3 paper_tests/new_2026_11/test_new_bots.py`.

- Data note (Dec 23, 2026): Yahoo daily history published the Dec 22, 2026 session as an all-null row, which yfinance drops, so the S-NEW stock trackers stopped at Dec 21. `common.py` in `paper_tests/new_2026_11` (shared by the Dec trackers) now restores a completed session that is missing after the last Yahoo row from Nasdaq official daily history (api.nasdaq.com historical), only when Nasdaq close for the prior session matches Yahoo adjusted close within 1 cent. Restored rows are recorded in `paper_tests/new_2026_11/cache/official_gap_fills.json` (gitignored) and re-applied while Yahoo still lacks the session; Yahoo wins once it posts the row. Data handling only; no trading rule changed, and earlier forward rows were verified unchanged.
