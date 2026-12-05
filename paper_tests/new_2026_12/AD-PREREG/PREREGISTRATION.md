# AD-1 and AD-2 — PRE-REGISTRATION (New experiment)

Written Saturday Dec 5, 2026, about 4:31 PM ET, BEFORE any signal, trade or backtest was computed.
Disclosure: before writing this I only looked at the first date of Coinbase's BTC-USD daily history (2015-07-20) and the last three daily rows (Dec 2-4, 2026). I did not compute any 90-day high, red-week streak, signal or return.
PAPER ONLY. No exchange keys, no wallets, no orders, no leverage, no volatility sizing, no vol-brake, no vol-targeted variants. Public keyless data only.
Label: "New experiment, started December 5, 2026". Nothing earlier is recreated or replaced; no other strategy is touched. Not a candidate for real money.
Source of the ideas: Alpha Doctrine's public X posts (https://x.com/AlphaDoctrine_x/status/2125550953457746195 "30% off the 3-month high" and https://x.com/AlphaDoctrine_x/status/2125896033615954426 "7 red weekly candles"). Inspired by public commentary, not endorsed by Alpha Doctrine. Their posts give no exit, size or stop; every exit and cost below is my own, frozen before results.
Category: Bot Strategy. Why we picked this: a public Bitcoin account presents two "buy the capitulation" setups as if they were signals; both are cheap to turn into exact rules, so we test them with fixed sizing, costs and the 10% drawdown limit.

## Data and conventions (SIFT standard for crypto, same as B-NEW-5)
- BTC-USD daily candles, Coinbase Exchange public API (UTC days), via paper_tests/new_2026_11/common.fetch_coinbase_daily, completed bars only. History starts 2015-07-20.
- Long-only spot, one position at a time, 100% of paper equity when in, $10,000 start, cash earns 0.
- Signal on a completed close, paper fill at the NEXT bar's open. Fee+slippage 0.375% per side (SIFT's new-test standard, 1.5x the desk's 0.25%), charged on entry cash and on exit proceeds.
- Stop: if a daily close is at or below 85% of the entry fill price (a fixed 15% stop on a close basis), sell at the next open. The same stop applies to every variant. (Intraday lows are not used.)
- Backtest window: first date with a full 90-close window (2015-10-17) through 2026-12-04 (last completed bar at run time). Equity is marked at each daily close; the book starts in cash. Written once and frozen; the daily updater never rewrites it.
- Benchmark: BTC buy-and-hold over the same window (buys at the open after the first date, same 0.375% entry fee, marked at closes).
- Sharpe: daily equity returns, 365 periods per year. CAGR from the daily equity path. Max drawdown from daily closes.

## AD-1: 30% off the 3-month high
- high90(t) = highest daily close of the last 90 closes including day t. dist(t) = close(t) / high90(t) - 1. Trigger when dist(t) <= -30%.
- Entry: flat and armed, trigger on close t, buy at open t+1. "Armed" is true at the start; after any exit it becomes false and turns true again only at a close with dist > -30% (one entry per drop episode, so a stop-out is not re-bought the next day).
- Exit (frozen, first to happen, signal on a close, fill at next open): (a) close >= 50-day SMA of closes (including day t); (b) the 15% stop above; (c) 365-day max hold (sell at the open 365 days after the entry fill day).
- Why this exit: the 50-day SMA is a plain "the crash has mostly been repaired" line; the stop caps a bad entry; the 365-day cap is the longest horizon Alpha Doctrine's own study looks at.

## AD-2: 7 red weekly candles (five variants, all frozen)
- Weekly candle = Monday 00:00 UTC to Sunday 23:59 UTC built from the daily bars. Weekly open = Monday's open, weekly close = Sunday's close. Red = close < open. Only completed weeks count.
- Streak = consecutive red weeks. Trigger once per streak, when the streak reaches exactly 7 (not on the 8th, 9th...). Streak start level = the Monday open of the streak's first red week.
- Entry: flat and trigger on Sunday close, buy at the Monday open that follows. Triggers while holding a position are ignored.
- Variants (counted as 5 trials):
  - AD-2A: hold 4 weeks (sell at the open 28 days after the entry fill day)
  - AD-2B: hold 13 weeks (91 days)
  - AD-2C: hold 26 weeks (182 days)
  - AD-2D: hold 52 weeks (364 days)
  - AD-2E: wait for a weekly close above the streak start level: the first completed Sunday close strictly above it, checked from the first Sunday after entry, sell at the next Monday open; 52-week safety cap (364 days).
- Every variant also has the same 15% stop. 

## Metrics reported per variant (and for AD-1)
Closed trades, win rate (net P&L > 0), average and median trade return, worst trade, total return, CAGR, max drawdown, Sharpe, time in market, buy-and-hold total return / CAGR / max drawdown / Sharpe on the same window, fees paid.

## Eligibility label (the desk's 10% drawdown rule)
"eligible" only if BOTH hold: backtest max drawdown no worse than -10%, AND at least 20 closed trades (below that the sample is too small to call anything eligible). Otherwise "research-only". Brian expects research-only. "Eligible" would only mean it may move to a longer forward paper test, never real money.

## Diagnostics (not carded, do not affect labels)
1. Same variants with NO stop (stop only removed), to show how much the stop changes the answer.
2. Event study of the raw signals, no costs, no stop, no sizing: for each AD-1 episode start (first close with dist <= -30% after a close above -30%) and each AD-2 7th-red-week event, the BTC return from the next open to 30, 90, 180 and 365 days later, the share higher after 365 days, median 365-day return, and the number of events. This checks Alpha Doctrine's own claim (11 of 23 higher after a year, median -4%) on SIFT's data. Event counts may differ from theirs because their history starts in 2013 and ours in 2015.

## Forward paper tracking
- Forward start 2026-12-05, $10,000 each, books start in cash, identical engine and rules. The first signal evaluated is the Dec 5 close. No backfilled forward history: signals before that day create no trades. An AD-2 streak already running before Dec 5 still counts toward the 7.
- Recorded as cards AD-1, AD-2A, AD-2B, AD-2C, AD-2D, AD-2E (each with its own category, Why we picked this, and the "inspired by public commentary, not endorsed" note), updated by the existing publish.sh twice-daily run (paper_tests/new_2026_12/update_daily.py). Replayed idempotently from the forward start on completed bars only; fills are recorded once the fill bar completes.
- Forward results are not mixed with the backtest, and nothing is retuned if the first weeks look good or bad.
- Vol-targeted trend b1/b2 stay out of all rankings; these cards are not ranked against each other.

## Not allowed / not done
No parameter changes after seeing results. If a rule performs badly or never triggers, that is the finding. No leverage, vol-sizing, vol-brake or vol-targeted variants.
