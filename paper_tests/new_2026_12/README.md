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

## Dec 2, 2026 — B-NEW-7 Bounce Trap (experiment)

- Paper only, BTC-PERP, short-only, $10,000. Hyperliquid public `candleSnapshot` (1h) + `fundingHistory`; no keys, no orders.
- Frozen rules: b = (P−L24)/(H24−L24); add a slice at b>0.8 (0.5% of equity × (1+5·max(0,b−0.8))), cover a slice at b<0.2 while in profit; kill switch above 1.02× prior 24h high until b<0.8; 1× notional cap (forced flatten if >2×); 20% drawdown flatten + 7-day cooldown; 4.5 bp fee + 2 bp slippage per side + hourly funding; fills at the hourly close.
- Forward start: **2026-12-02**. The record starts flat from the latest completed hourly bar on the first run; no backfilled forward history. Benchmark: 1× short-and-hold from the same bar (`benchmark_short_hold`).
- Idempotent: `forward/state.json` holds `last_bar_t`; every run only processes hourly bars that completed after it (`forward/hourly.csv` is the audit trail). The backtest panel (`backtest_stats.json`, `equity_backtest.csv`) is written once and frozen; it is labelled historical.
- Update: `python3 paper_tests/new_2026_12/update_daily.py` (runs B-NEW-7 with the others; a B-NEW-7 data failure never blocks the other cards).
- Checks: `python3 paper_tests/new_2026_12/test_bounce_trap.py` (rule unit tests + live replay idempotency).

- Data note (Dec 23, 2026): Yahoo daily history published the Dec 22, 2026 session as an all-null row, which yfinance drops, so the S-NEW stock trackers stopped at Dec 21. `common.py` in `paper_tests/new_2026_11` (shared by the Dec trackers) now restores a completed session that is missing after the last Yahoo row from Nasdaq official daily history (api.nasdaq.com historical), only when Nasdaq close for the prior session matches Yahoo adjusted close within 1 cent. Restored rows are recorded in `paper_tests/new_2026_11/cache/official_gap_fills.json` (gitignored) and re-applied while Yahoo still lacks the session; Yahoo wins once it posts the row. Data handling only; no trading rule changed, and earlier forward rows were verified unchanged.
