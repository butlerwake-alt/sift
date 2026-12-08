# FED-1: Bitcoin around FOMC (Fed) announcements — PRE-REGISTRATION (New experiment)

Written Monday Dec 7, 2026, about 8:57 PM ET, BEFORE any event return, grid search or strategy backtest was computed.

Disclosure of what was looked at before writing this: the list of FOMC meeting and statement dates and the rate decision in each statement (from federalreserve.gov); the first and last dates of the Bitstamp and Coinbase BTC-USD daily files; a data-quality comparison of Bitstamp vs Coinbase daily closes (per-year median absolute difference, and the largest single-day gaps), used only to choose the price source. No FOMC-window return, no $2,000 outcome, no grid cell and no strategy result was computed.

PAPER ONLY. No exchange keys, no wallets, no orders, no leverage, no volatility sizing, no vol-brake, no vol-targeted variants. Public keyless data only.
Label: "New experiment, started December 7, 2026". Nothing earlier is recreated or replaced; no existing evidence file is touched. Not a candidate for real money.
Question from Brian (Dec 7, 2026): backtest every year, showing each Fed announcement and what Bitcoin did; what $2,000 put in the day before the announcement becomes; which day to typically buy and sell around the announcement; and which strategy would be best for SIFT. The idea follows public market commentary on X that said Bitcoin often closes higher on Fed hike days but is usually lower a month later.
Category: Macro Event Study / Calendar Strategy.

## 1. FOMC decision list (frozen: fomc_decisions.csv)
- Sources: federalreserve.gov historical FOMC pages (https://www.federalreserve.gov/monetarypolicy/fomchistorical2013.htm … 2020.htm), the FOMC calendar page (https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm, 2021-2026), each meeting's statement (https://www.federalreserve.gov/newsevents/pressreleases/monetaryYYYYMMDDa.htm), and the Fed's target-range change table (https://www.federalreserve.gov/monetarypolicy/openmarket.htm). Built by build_fomc_list.py.
- Decision day D = the release date of the FOMC statement (from the statement URL). Scheduled statements are released at 2:00 p.m. ET.
- 112 decisions, 2013-01-30 through 2026-10-28: 21 hikes, 11 cuts, 80 holds. Two are unscheduled emergency meetings, flagged: 2020-03-03 (Tuesday, -50 bp, statement 10:00 a.m. ET) and 2020-03-15 (Sunday, -100 bp, statement 5:00 p.m. EDT).
- Excluded: notation-vote releases and statements about balance-sheet or implementation policy that were not a rate decision (for example 2019-10-11 and 2020-03-23), and the cancelled March 17-18, 2020 meeting.
- The next decision, 2026-12-09, has not happened; it is not tested.
- Tag: hike / cut / hold on the target range, with the size in basis points.

## 2. Price data (frozen snapshots in this folder)
- Primary: Bitstamp BTC/USD daily OHLC, public API https://www.bitstamp.net/api/v2/ohlc/btcusd/ (step 86400). Candles are UTC days: the daily close is the price at 00:00 UTC = 7:00 p.m. EST / 8:00 p.m. EDT. Snapshot btc_usd_daily_bitstamp.csv, 2012-12-01 to 2026-12-07 (last completed UTC day).
- Why not Coinbase (SIFT's usual source): Coinbase BTC-USD daily history starts 2015-07-20, which would drop 2013 to mid-2015 (21 meetings), and its 2026-11-13 daily close (64,113) is stale: it equals the next day's close, while Bitstamp (68,226) and Kraken (68,236) agree. Bitstamp and Coinbase closes otherwise agree closely (median absolute difference under 0.35% every year, under 0.01% in 2024-2026).
- Robustness only: the chosen windows are re-scored on Coinbase closes (btc_usd_daily_coinbase.csv, 2015-07-20 to 2026-12-07).
- All offsets are calendar days (Bitcoin trades every day). Offset k = the UTC daily close on date D + k.

## 3. Timing conventions
- "Day -1 close" = close of the UTC day before D. For a scheduled Wednesday 2:00 p.m. ET statement, the day -1 close is Tuesday 7:00 p.m. ET, about 19 hours before the statement. The day 0 close is Wednesday 7:00 p.m. ET, about 5 hours after the statement.
- A trade "bought at the close of offset e and sold at the close of offset x" earns close(D+x) / close(D+e) - 1.
- Costs: 0.375% per side (SIFT new-test standard), so net = (close(D+x)/close(D+e)) x (1-0.00375)^2 - 1. Descriptive tables are shown both gross (what Bitcoin did) and with the $2,000 value after costs in and out.

## 4. Event table (descriptive, all 112 meetings)
For each meeting: decision and size, BTC close at day -1, and the gross return from the day -1 close to the close of day 0, +1, +7, +30, +60; plus what $2,000 bought at the day -1 close is worth at each horizon (gross and net of costs). A horizon is blank if its date is after 2026-12-07 (only 2026-10-28 +60 is affected).
Summaries by year and by decision type (hike / cut / hold): number of meetings, average, median, % positive, at each horizon. Also the two emergency meetings shown separately.

## 5. Buy/sell grid (the search)
- Entry offset e in {-5, -4, -3, -2, -1, 0}; exit offset x in {0, 1, 2, 3, 5, 7, 10, 14, 21, 30}, keeping only x > e. That is 59 (e, x) pairs.
- Family L "event long": be long BTC only from the close of D+e to the close of D+x around every meeting, cash otherwise. 59 variants.
- Family C "Fed cash window" (stay out): hold BTC all the time, except move to cash from the close of D+e to the close of D+x around every meeting. 59 variants.
- Family H "post-hike risk-off": hold BTC all the time, except move to cash from the close of D+0 to the close of D+x after HIKE decisions only; x in {1, 2, 3, 5, 7, 10, 14, 21, 30}. 9 variants. (The hike is known at the day 0 close.)
- Family N "skip post-hike": long from the close of D+0 to the close of D+x only after decisions that were NOT hikes (cut or hold); x in {1, 2, 3, 5, 7, 10, 14, 21, 30}. 9 variants.
- Total trials N = 136.
- Overlap rule: meetings are at least 12 days apart (2020-03-03 and 2020-03-15). Windows can overlap only for that pair with long exits. One position at a time: overlapping windows are merged into one continuous position (no extra fees, no double counting).
- Split. IN-SAMPLE: decisions from 2013-01-30 to 2023-11-01 (88). HOLDOUT: decisions from 2023-12-13 to 2026-10-28 (24; 1 hike, 6 cuts, 17 holds), i.e. the most recent ~3 years. The split is by decision date.
- Portfolio simulation period: from the close of 2013-01-25 (5 days before the first decision) to the close of 2026-12-07. Holdout portfolio period: from the close of 2023-12-08 (5 days before the first holdout decision) to the close of 2026-12-07. Start $2,000. Cash earns 0. 100% of equity when in BTC. Long-only spot.

## 6. Metrics
- Per window (trade level): number of trades, mean and median net trade return, % of trades positive.
- Portfolio level: final value of $2,000, total return, CAGR, max drawdown (daily closes), Sharpe (daily equity returns, 365 per year, cash = 0), exposure (share of days holding BTC), number of trades, win rate.
- Benchmarks: (a) BTC buy-and-hold over the same period (one 0.375% entry fee); (b) random-date baseline: 2,000 draws, seed 20261207. In each draw, every FOMC decision date is replaced by a random UTC date from the same calendar year, at least 10 days from every real decision date and from every other pseudo date in that draw; the same window (e, x) and the same costs and overlap rule are applied. For families H and N, the pseudo dates keep the real hike / not-hike tags of the replaced decisions.

## 7. Selection rule (uses IN-SAMPLE only)
- Score = in-sample mean net trade return of the window (for Families C and H: the in-sample mean of BTC's net return over the cash window, sign flipped, i.e. how much being out saved).
- Pick ONE overall winner: the highest in-sample score among all 136 variants. Also report the best in each family.
- Tie-break: higher in-sample portfolio Sharpe, then shorter window.

## 8. Multiple-testing correction
- Random-date p-value of a variant = (1 + number of the 2,000 random-date draws whose in-sample score is >= the variant's in-sample score) / 2,001.
- Bonferroni-adjusted p = min(1, p x 136). Significant after correction if adjusted p < 0.05.
- Also reported: Deflated Sharpe Ratio (Bailey and Lopez de Prado 2014) of the overall winner's in-sample daily portfolio returns, using N = 136 trials and the variance of daily Sharpe ratios across the 136 variants.

## 9. Out-of-sample test
The overall winner (and each family's best), chosen in-sample, is run unchanged on the holdout. Holdout pass requires ALL of:
1. holdout score > 0;
2. holdout random-date p-value < 0.05 (one-sided, 2,000 draws on holdout dates);
3. holdout portfolio beats buy-and-hold on the holdout period in total return, OR has a smaller max drawdown while keeping at least half of buy-and-hold's total return (reported; not a pass by itself if 1 or 2 fail).

## 10. Eligibility label (SIFT 10% drawdown rule)
"eligible" only if ALL hold: full-period max drawdown no worse than -10%; at least 20 trades; in-sample Bonferroni-adjusted p < 0.05; and holdout pass (section 9 items 1 and 2). Otherwise "research-only". Eligible would only mean it may move to a forward paper test, never real money.

## 11. Not allowed / not done
No rule, grid, split or threshold changes after seeing results. No leverage, vol-sizing, vol-brake or vol-targeted variants. No strategy card is added to the live site and data.js / bots.html are not changed; Brian approves that separately. If there is no real edge, the results will say so.
