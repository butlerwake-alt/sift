# LL-4 Leveraged buy-the-dip in an uptrend (BTC perp) at 3x and 5x
Preregistered 2026-12-12 (ET) before any backtest. New experiment. Research-only.
Category: Leveraged mean reversion
Why we picked this: "Buy the dip with leverage while the trend is up" is one of the most repeated retail plays. This is a mean-reversion entry, not a momentum variant, and it uses a fixed price stop (no volatility sizing or brake).

## Rules
- Instrument: Binance BTCUSDT perp, daily klines.
- Trend filter: the signal day's close is above its 200-day simple moving average.
- Entry signal: the close is at least 10% below the highest high of the last 20 days (including today). Enter at the next day's open. One position at a time.
- Size: isolated margin = 25% of current equity. Variants (2): leverage L in {3, 5}.
- Exits: (a) stop at entry x 0.92 (gap fills at the open; at or below liquidation price = liquidation); (b) target: a daily close at or above the 20-day high recorded on the signal day, exit at that close; (c) time stop: exit at the close of the 30th day held.
- Funding applied daily from the 8h funding history while held.
- Window: 2020-04-01 to 2026-11-30 (first 200 days of perp history are warm-up).
- Pass/fail: common rule.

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
