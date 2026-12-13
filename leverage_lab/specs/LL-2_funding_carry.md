# LL-2 Delta-neutral funding carry (BTC), short perp at 2x and 3x
Preregistered 2026-12-12 (ET) before any backtest. New experiment. Research-only.
Category: Market-neutral carry
Why we picked this: Funding-rate carry is the leveraged trade professionals actually run: hold spot, short the same amount of perpetual and collect the funding longs pay. It is the honest counterexample to "leverage = gambling", and it shows the hidden risk: the short leg can still be liquidated in a fast rally if you do not move margin in time.

## Rules
- Capital $10,000. Variants (2): short-leg leverage L in {2, 3}.
- Notional N = equity / (1 + 1/L). Buy N of spot BTC (spot taker fee 0.10% + 0.02% slippage) and short N of BTCUSDT perp with margin N/L (perp taker fee + slippage). Spot price is approximated by the perp close (basis ignored; disclosed).
- Funding: the short receives rate x notional when the rate is positive and pays when negative. Always on: no funding filter, no exit on negative funding.
- Rebalance at the daily close when BTC has moved more than 1/(2L) (i.e. 25% at 2x, 16.7% at 3x) from the last rebalance price: resize both legs to Q = equity / (P x (1 + 1/L)) and restore the short margin to N/L, paying fees on the size change on both legs.
- Liquidation check on the short at every daily HIGH between rebalances (margin + short PnL + net funding <= MMR x notional). A liquidation forfeits the short margin; the spot leg is kept and the strategy re-hedges at that day's close with the remaining equity (counted as a liquidation).
- Window: 2020-01-01 to 2026-11-30. Daily equity = spot value + short margin + short PnL + cumulative net funding.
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
