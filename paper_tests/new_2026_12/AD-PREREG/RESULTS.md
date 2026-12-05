# AD-1 and AD-2 — RESULTS (New experiment, run Saturday Dec 5, 2026)

Pre-registration: PREREGISTRATION.md, sha256 9bcfd72a7d71153bad56ec776d08422f5d8fc5347a8ec48abe6391293417aea8 (committed as 4f19ff1 before any run). Rules were not changed after seeing results. Paper only. New experiment, not original evidence.

Data: Coinbase Exchange BTC-USD daily candles (UTC), 2015-07-20 to 2026-12-04. Backtest window 2015-10-17 (first full 90-close window) to 2026-12-04. $10,000, 100% of equity when in, cash earns 0, 0.375% fee+slippage per side, 15% close-basis stop on every variant, fills at the next open.
BTC buy-and-hold, same window and entry fee: +16,491% total, CAGR 58.2%, max drawdown -83.8%, Sharpe 1.02.

## Backtest (with the frozen 15% stop)
| Variant | Closed trades | Win rate | Total return | CAGR | Max drawdown | Sharpe | Time in market | Label |
|---|---|---|---|---|---|---|---|---|
| AD-1 30% off the 90-day high | 23 | 61% | -13.2% | -1.3% | -64.8% | 0.08 | 12.0% | research-only |
| AD-2A 7 red weeks, hold 4 weeks | 1 | 0% | -37.7% | -4.2% | -38.4% | -0.51 | 1.0% | research-only |
| AD-2B hold 13 weeks | 1 | 0% | -37.7% | -4.2% | -38.4% | -0.51 | 1.0% | research-only |
| AD-2C hold 26 weeks | 1 | 0% | -37.7% | -4.2% | -38.4% | -0.51 | 1.0% | research-only |
| AD-2D hold 52 weeks | 1 | 0% | -37.7% | -4.2% | -38.4% | -0.51 | 1.0% | research-only |
| AD-2E exit on weekly reclaim | 1 | 0% | -37.7% | -4.2% | -38.4% | -0.51 | 1.0% | research-only |

Label rule: eligible only if max drawdown is no worse than -10% AND at least 20 closed trades. Every variant fails the drawdown test; AD-2 also fails the sample-size test. Nothing is eligible.

### AD-1 detail
Average trade +2.0%, median +3.2%, worst -25.9%, best +45.4%; fees paid $2,476. Exits: 17 trades ended back above the 50-day SMA (14 winners, +$20,867 total) and 6 ended on the 15% stop (all losers, -$19,594 total); the 365-day cap never triggered. 2020 return +35.9% (max DD -13.1%), 2022 return -32.8% (max DD -46.4%). Max drawdown (peak $23,323 in Jan 2018 to $8,218 in Sep 2022) is far past the 10% limit even with the stop, because stops fill at the next open after crashes (worst -25.9%) and each trade uses 100% of the book. The Nov 21, 2026 entry (58,815) is still open at the window end, marked at the Dec 4 close with its stop already triggered; it is counted in equity and drawdown, not in closed trades.

### AD-2 detail
A run of 7 red weekly candles has completed only twice since 2015: May 15, 2022 and Nov 22, 2026 (the 2022 run reached 9; the current run was at 8 for the week ending Nov 29). That makes 1 closed trade (2022, stopped out at -15.8% net after 4 weeks) plus one open trade from Nov 23, 2026 (entry 61,163; stop triggered on the Dec 4 close; marked in equity). All five hold variants are identical with the stop because the stop ended the 2022 trade at 28 days and the 2026 trade is still open. One trade is not evidence of anything.

## Diagnostics (not carded; AD-PREREG/diagnostics.json)
1. No stop: AD-1 22 closed trades, win rate 59%, total return +6.4%, max drawdown -60.9%, Sharpe 0.18. AD-2: 2022 trade held to the hold limit then the 2026 trade open: A -37.7% (max DD -38.4%), B -42.9% (-43.6%), C -61.7% (-62.2%), D -36.8% (-50.4%), E -36.8% (-50.4%). So the stop does not rescue either rule; the drawdown problem is the entry itself.
2. Event study, raw signal, open-to-open, no costs/stop/sizing, from the open after the signal:
   - AD-1 episode starts (first close at or below -30% after a close above it): 50 events (many cluster in the same crash). Share higher after 30 / 90 / 180 / 365 days: 58% / 42% / 48% / 56%; median return +2.1% / -7.0% / -6.1% / +22.4%; worst -37.6% / -49.4% / -58.6% / -73.2%.
   - AD-2 7th red week: 2 events; only the May 2022 event has a 30-365 day outcome: -29.3% / -21.8% / -45.6% / -13.2% (all negative).
   - Alpha Doctrine reported 24 events since 2013 with 11 of 23 higher after a year and a -4% median. Our counts differ (our history starts in 2015, and our "episode" counts re-crossings, so events overlap): the 365-day share higher is 56% (20 of 36) with a +22% median, but 90 and 180 days are mostly below water. Read it as a coin flip with a very wide range, not an edge.

## Forward book (started 2026-12-05, cash, no backfill)
- Live at the Dec 4 close (last completed bar): BTC 45,443 is 47.5% below its 90-day high close (86,595) and 35.6% below its 50-day SMA (70,516). AD-1 is in "trigger" territory: unless the Dec 5 close recovers above -30% (about 60,600), AD-1's first signal is the Dec 5 close and the paper fill is the Dec 6 open.
- The weekly red streak is 8 (weeks ending Nov 29; the current week is still open). The streak is already past 7, so AD-2 will not take a new trade until a green week resets the count and a fresh run of 7 follows. The Nov 2026 trade exists only in the backtest panel. Expect the AD-2 forward cards to sit in cash for a long time.
- Forward results are never mixed with the backtest and nothing is retuned.
