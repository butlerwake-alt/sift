# New paper experiments — November–December 2026

Frozen rules. No parameter tuning. Paper only.

## Viral-prompt / viral-claim check (Nov 28 forward start)

**Viral-prompt / viral-claim check: these are not winners.**

| ID | Name | Category |
|----|------|----------|
| B-NEW-5 | Trend Rider (daily, BTC+ETH) | Bot Strategy |
| S-NEW-5 | QQQ 200-day band (unlevered) | Stock Strategy |
| S-NEW-6 | Williams %R(2) Dip (SPY) | Stock Strategy |

> November 2026 already used `B-NEW-4` / `S-NEW-4`. These trackers continue as **B-NEW-5** / **S-NEW-5** / **S-NEW-6**.

- Forward start: **2026-11-28**, $10,000 each. Books start in cash.
- B-NEW-5: Coinbase daily BTC/ETH; 0.375%/side; cash earns 0; max 2×50% slots; trailing 3×ATR14.
- S-NEW-5: Yahoo QQQ 200-day ±1% band (unlevered); 0.075%/side; cash earns BIL.
- S-NEW-6: Yahoo SPY Williams %R(2) dip; 0.075%/side; cash earns BIL. Badge: **Viral-claim check**.
- Desk drawdown limit: 10% — historical paths breach it (badge on). Tracker only.

## Nov 29, 2026 scan (Nov 30 forward start)

Backtest panel figures from a new experiment run Nov 29, 2026; not original evidence. No vol-sizing / vol-brake / leverage variants. Vol-targeted trend b1/b2 stay out of rankings.

| ID | Display name | Category |
|----|--------------|----------|
| S-NEW-7 | Canary & Quarters (HAA + Permanent 50/50) | Stock Strategy |
| B-NEW-6 | Bitcoin Pinch (5% BTC / 95% T-bills) | Bot Strategy |

- Forward start: **2026-11-30**, $10,000 each. Books start in cash.
- Label: `New experiment, started November 30, 2026`.
- S-NEW-7: Keller & Keuning HAA + Browne Permanent Portfolio blend; 0.075%/side; cash earns BIL. Panel max DD −8.9% (under desk limit).
- B-NEW-6: Fixed 5% Coinbase BTC-USD / 95% BIL, month-open rebalance; 0.375%/side. Panel max DD −6.2% (under desk limit).
- `over_10pct_dd` follows the panel / live path as usual (both under 10% historically).

## Ops

- Update: `python3 paper_tests/new_2026_12/update_daily.py` (also from `publish.sh` after the Nov updater). Merges into `new_experiments_data.js` without rewriting Nov ledgers, `data.js`, or `memescan/data/`.
- Site: `bots.html`, `scoreboard.html`, homepage paper bots.
- Checks: `python3 paper_tests/new_2026_12/test_new_bots.py`.
