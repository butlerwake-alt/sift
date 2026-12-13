# LL-1 Leverage ladder: BTC perp buy-and-hold at 1x, 2x, 3x, 5x, 10x, 25x
Preregistered 2026-12-12 (ET) before any backtest. New experiment. Research-only.
Category: Leverage ladder (education)
Why we picked this: It is the simplest possible signal (just hold Bitcoin), so the only thing that changes between the six lines is leverage. That isolates what leverage alone does to returns, drawdowns and survival.

## Rules
- Instrument: Binance BTCUSDT USDT-M perpetual, daily klines.
- Variants (6): leverage L in {1, 2, 3, 5, 10, 25}.
- Each variant posts $10,000 isolated margin and opens a long of notional L x $10,000 at the open of the start day (taker fee + slippage). Position size in BTC stays fixed: no rebalancing, no adding, no stop. Funding is paid from the position margin.
- The position is held until the end of the window or until liquidated. Liquidation = ruin: equity 0 and the variant stops (no re-entry).
- Main path: start 2020-01-01. Display paths also drawn from starts 2022-01-01, 2023-01-01 and 2025-01-01 (same rules).
- Time-to-ruin table: rolling starts on the first day of every month from 2020-01 to 2026-11; for each L report the share of starts liquidated within 7, 30, 90 and 365 days, the share ever liquidated before the window end, and the median days to liquidation among liquidated starts.
- Window: 2020-01-01 to 2026-11-30 (UTC daily bars).
- Pass/fail: common rule. Benchmark: 1x.

## Common to every Leverage Lab spec (frozen)
- Label: **New experiment**. Status: **Research-only** forever. Never enters SIFT rankings, desk scoring, home leaders, Live View (desk.html) or any eligible list.
- Paper / simulation only. No exchange keys, wallets, session tokens or real orders.
- Approved exception: Brian Dieder approved a walled-off leveraged section on 2026-12-12 ("Maybe add a leveraged section strategy to sift ... show what works for some people"). The no-leverage rule still applies everywhere else on SIFT.
- Forbidden and NOT built here: volatility sizing, volatility brakes, leveraged momentum variants (no leveraged cross-sectional top-coin momentum, no leveraged vol-targeted BTC trend b1/b2).
- Data (free, public): Binance USDT-M perpetual klines and funding-rate history from https://data.binance.vision (monthly zips; daily kline zips for the current month). Binance's live fapi/api endpoints and Bybit return HTTP 451/403 from the research box, so they are not used. Forward funding for the current, not-yet-archived month comes from OKX public funding-rate history for the matching -USDT-SWAP (documented source switch; forward only).
- Execution model: USDT-M linear perpetual, isolated margin. Taker fee 0.05% of notional per side. Slippage 0.02% per side on BTC/ETH, 0.05% on other coins. Funding is paid/received every 8h (00:00, 08:00, 16:00 UTC) on position notional at the funding-time price (the bar close nearest before the funding time); a positive rate means longs pay shorts.
- Liquidation model: isolated margin. Maintenance margin rate (MMR) 0.5% of notional for every coin (single tier). A long is liquidated when margin + unrealised PnL - funding paid <= MMR x notional at the bar LOW; a short uses the bar HIGH. Liquidation forfeits the whole position margin (equity in that position goes to 0; no refund of the residual).
- Intrabar ambiguity: if a stop, target and liquidation could all be touched in the same bar, assume the worst order (liquidation, then stop, then target).
- Metrics reported: CAGR, max drawdown (on daily equity), Sharpe (daily returns, 365-day year), number of liquidations, number of trades, win rate, profit factor, time-to-ruin where relevant. Deflated Sharpe (Bailey and Lopez de Prado 2014) with N = 12 trials (the full variant count of this preregistration: LL-1 x6, LL-2 x2, LL-3 x2, LL-4 x2).
- Common pass/fail (education framing; a pass does NOT make anything Eligible): PASS = zero liquidations AND Sharpe higher than LL-1 at 1x over the same window AND deflated Sharpe probability >= 0.95. Max drawdown is always compared with SIFT's 10% limit; any variant above 10% is flagged "breaks SIFT drawdown rule".
- Backtest window is fixed and frozen (below). Forward paper tracking starts 2026-12-13 00:00 UTC with a fresh simulated $10,000 per variant and runs on the same frozen rules; data before the forward start is used only for indicator warm-up.
- No parameter tuning after this hash is recorded. Any later change is a new spec with a new hash and counts as extra trials.
