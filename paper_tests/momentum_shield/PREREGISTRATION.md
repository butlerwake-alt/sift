# SIFT Momentum Shield V1 — PRE-REGISTRATION

Written Tuesday Dec 22, 2026, evening ET, BEFORE any Momentum Shield signal, trade, backtest, or forward mark was computed.

Disclosure: before writing this, the only market facts checked were public listing dates needed to plan data windows (SGOV listed 2020-05-26; VEA listed 2007-07-26; Yahoo BTC-USD history begins 2014-09-17). No 6-month return, 12-month return, 10-month average, ranking, allocation, drawdown, or performance figure was computed for this strategy.

PAPER ONLY. No exchange keys, no wallets, no orders, no leverage. Public keyless data only. Label: **Experimental**.

This is a SIFT adaptation of published research. SIFT does not claim authorship of the source papers.

## Sources (published research, adapted)

- Meb Faber, “A Quantitative Approach to Tactical Asset Allocation,” SSRN 962461 (2007/updated). Adaptation used here: a 10-month simple moving average trend filter. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=962461
- Gary Antonacci, *Dual Momentum Investing* / Global Equities Momentum. Adaptation used here: relative ranking plus an absolute-momentum requirement that recent returns be positive. https://papers.ssrn.com/sol3/papers.cfm?abstract_id=2042750
- AQR long-term trend-following research (time-series momentum / trend filters across assets). Adaptation used here: require both intermediate and longer-horizon trends to be positive, and stand aside when they are not. https://www.aqr.com/Insights/Research/Journal-Article/Time-Series-Momentum

S-NEW-3 (Asset-Class Momentum Top 3), S-NEW-4 (Faber ETF Trend), and S-NEW-7 (Canary & Quarters) already test related ideas. Momentum Shield V1 is a new frozen rule set: QQQ/SPY/GLD/VEA/BTC universe, equal-weight 6- and 12-month ranks, dual positive-return gate, 10-month SMA, 30% asset cap, 10% Bitcoin cap, 5% shield, and 10% halt.

## Frozen parameters (not tuned)

| Parameter | Frozen value |
|---|---|
| Starting capital | $10,000 |
| Risk universe | QQQ, SPY, GLD, VEA, BTC-USD |
| Defensive asset | SGOV when listed; BIL as the historical proxy before SGOV exists |
| Rank score | 0.5 × 6-month total return + 0.5 × 12-month total return |
| Absolute momentum | 6-month total return > 0 AND 12-month total return > 0 |
| Trend filter | Month-end adjusted close > 10-month SMA of month-end adjusted closes |
| Holdings | Up to 3 qualifying assets, highest score first |
| Tie break | Alphabetical ticker |
| Max weight per risk asset | 30% |
| Max Bitcoin weight | 10% |
| Unused capital | SGOV (or BIL proxy) |
| Shield | 50% of each risk-asset target after a 5% peak-to-trough drawdown |
| Halt | Liquidate risk assets and pause after a 10% peak-to-trough drawdown |
| Signal time | Completed month-end close (last NYSE session of the month) |
| Fill time | Next available executable price after the signal |
| ETF / SGOV / BIL cost | 0.075% per side (fee + slippage; 1.5× the desk 0.05%) |
| Bitcoin cost | 0.375% per side (fee + slippage; 1.5× the desk 0.25%) |
| Cash yield | Defensive ETF adjusted prices (distributions included). Idle residual cash earns 0. |
| Leverage | None |
| Copy trading | Disabled until qualification |

Parameters above are the published defaults or the limits stated for this paper book. They are not chosen to maximize historical return.

## Signal and ranking rules

1. Use dividend- and split-adjusted closes (`auto_adjust=True`).
2. Month-end is the last completed NYSE session of a calendar month. The running month is never treated as complete.
3. On that month-end, for each risk asset:
   - 6-month total return = close(t) / close(t−6 month-ends) − 1
   - 12-month total return = close(t) / close(t−12 month-ends) − 1
   - 10-month SMA = mean of the last 10 month-end closes, including month t
   - Bitcoin month-end close is the BTC-USD close on that calendar date, or the last prior BTC-USD close if that date has no print.
4. An asset qualifies only when 6-month return > 0, 12-month return > 0, and close > 10-month SMA. Missing history means the asset does not qualify.
5. Rank qualifying assets by the equal-weight score. Keep at most three.
6. Target weight for a selected non-Bitcoin asset is `min(30%, 1/n)` where n is the number selected. Bitcoin, if selected, receives `min(10%, 1/n)`. Remaining weight goes to the defensive asset.
7. No future bar is used. A signal dated month-end t may fill only on a later session.

## Execution, marks, and drawdown

- ETF fills use the next NYSE session open after the signal date. Bitcoin fills use the next BTC-USD daily open after the signal date.
- If an open is missing, the fill waits for the next session with a valid open. The engine does not invent a price.
- The book is marked on each NYSE session close. Bitcoin is marked at the last BTC-USD close on or before that session.
- Drawdown is peak-to-trough on those daily closing marks, measured from the running peak equity of this book.
- Shield trigger: first close at or below 95% of peak equity. At the next executable opens, each risk-asset target is half of the unshielded monthly target. The defensive asset holds the rest. The shield lifts at the next executable opens after a close back at or above 95% of the then-current peak, using the latest monthly targets.
- Halt trigger: first close at or below 90% of peak equity. At the next executable opens, sell every risk asset, hold the defensive asset, and pause. A paused book does not resume. Losses can exceed 10% because the fill is the next open, not the trigger close.
- Drawdown fills are independent of the monthly calendar and still use only prices after the trigger close.
- Monthly rebalance still occurs while shielded, with the 50% risk scale applied to the new targets. A halted book ignores later monthly signals.

## Costs, benchmarks, and windows

- Every buy and sell pays the frozen per-side cost on traded notional.
- Benchmarks: SPY buy-and-hold and QQQ buy-and-hold over the same window, same $10,000, dividends included via adjusted prices, one entry cost at the first open, no halt.
- Primary historical test: longest reliable common history of QQQ, SPY, GLD, VEA and BTC-USD after each risk asset has 12 completed month-end observations. Defensive leg uses BIL before SGOV exists and SGOV afterward. This BIL splice is a **proxy test** and must be labeled as such.
- Live-instrument test: same rules, but the window starts only after SGOV has a completed session. No BIL splice. Labeled as the live-instrument window.
- Walk-forward: the frozen rule is not re-fit. Report each calendar year’s return on the continuous path after the start year.
- Out-of-sample: chronological split. In-sample through 2019-12-31. Out-of-sample from 2020-01-01 through the last completed session. Parameters stay frozen in both windows.
- Sensitivity: predeclared one-at-a-time neighbors only — lookbacks (5,12), (6,12), (6,11), (7,12); SMA 9/10/11; max names 2/3/4; asset cap 25/30/35%; Bitcoin cap 5/10/15%; shield 4/5/6%; halt 8/10/12%. Report every cell. Do not replace the frozen defaults with the best cell.
- Metrics: annualized return, total return, maximum drawdown, Sharpe (daily, 252), worst calendar year, trade history, ending balance. Report costs paid.

## Forward paper book

- Freeze this file and its sha256 before the first forward fill.
- Start a new $10,000 paper portfolio only after validation checks pass: no lookahead in fills, caps respected, costs applied, parameters match this hash, and the backtest artifacts exist.
- Forward start date: **2026-12-23** (first NYSE session after this preregistration and validation). Preserve that start date. Never reset a losing path to improve reported statistics.
- At the forward start open, apply the latest completed month-end signal using only data through that month-end, then fill at the Dec 23 open. Do not write forward marks before 2026-12-23.
- Daily updater refreshes account value, positions, signals, and drawdown from completed bars only. Re-runs are deterministic and must not duplicate fills.
- Historical backtest files are written once. The daily updater must not rewrite them.

## Copy-trading qualification (all required)

Copy trading stays disabled until every item is true on the forward book:

1. At least 365 calendar days since the forward start.
2. Positive forward return that also beats the matching SPY buy-and-hold over the same forward window.
3. No forward drawdown breach of the 10% limit and no recorded halt.
4. At least 15 closed round-trip trades.

Until then the site shows copy trading as disabled. This paper book is Experimental and is not a live-money candidate.

## Validation checks required before forward launch

- Unit tests for ranking, dual-momentum gate, SMA gate, 30% cap, 10% Bitcoin cap, defensive remainder, shield, halt, next-open fills, and cost application.
- Fill timestamps strictly after signal timestamps.
- Frozen parameter hash matches this preregistration.
- Existing SIFT strategies and ledgers are unchanged by this launch.
