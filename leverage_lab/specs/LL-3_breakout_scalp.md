# LL-3 Perp breakout scalp at 10x and 25x with a tight stop (modeled on a public Threads trade)
Preregistered 2026-12-12 (ET) before any backtest. New experiment. Research-only.
Category: High-leverage scalp
Why we picked this: It copies the style of a viral trade SIFT was shown: a 25x long on a USDT perp with liquidation about 3.8% below entry and a +263% return on margin. One screenshot shows the winner; this test writes the style down as fixed rules and counts the losers too.

## Rules
- Universe: Binance USDT-M perps BTCUSDT, ETHUSDT, SOLUSDT, XRPUSDT, DOGEUSDT; 1-hour klines.
- Signal: a 1h bar closes above the highest high of the previous 24 bars AND its volume is more than 2x the average volume of the previous 24 bars.
- Entry: next bar open (taker fee + slippage). At most one open position across the universe; if several coins signal on the same bar take the first in the order listed above. No new entry on the bar a position closes.
- Size: isolated margin = 10% of current equity. Variants (2): leverage L in {10, 25}; same rules otherwise.
- Exits: stop at entry x 0.98, take-profit at entry x 1.06, time stop after 24 bars (exit at that bar's close). A gap through the stop fills at the bar open. If the stop fill is at or below the liquidation price the trade is a liquidation (margin lost).
- Funding applied when a position is open over a funding time.
- Ruin: equity below $100 stops the variant.
- Window: 2022-01-01 to 2026-11-30 (UTC).
- Pass/fail: common rule. Also report win rate, profit factor, average return on margin per trade and the share of trades that would have looked like the screenshot (>= +100% on margin).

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
