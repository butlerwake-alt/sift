# MS-X1 and MS-R1 pre-registration (frozen before any scoring)

New experiment, started December 5, 2026. Paper only. Research-only. Category: Memecoin Bot Strategy.
Written December 5, 2026 (about 6:35 PM ET). The sha256 of this file is committed in
`PREREGISTRATION.sha256` BEFORE any code in this experiment is run on memescan data.
No number below may be changed after that. A change is a new experiment with a new ID.

## Where the idea came from

Both ideas come from the public 18-page "Grok Bot Trading Desk" X post by @savipww
(https://x.com/savipww/status/2129160859343839409, Dec 5 2026): pages 11 (Guard exits) and
1 (Chief "red mode"). SIFT copies only the numbers. The post's profit claims, signup link,
fomo login, live trading and perps are NOT used. Not endorsed by the author.

## Why we picked this (shown on the cards)

MS-X1: the post's exit page changed three numbers from memescan's current paper plan (a 40% trail,
a 3-hour dead-money cutoff, a "liquidity pulled" exit). We would rather measure them on SIFT's own
paper entries than take a one-night chart on trust. MS-R1: the post halves size and allows one open
position in a falling or fearful market. That is a no-leverage risk rule SIFT does not test yet.
Both ask one question: does the same set of memecoin entries lose less with the change than with
the current plan, after the same costs?

## Shared setup (both experiments)

- Entries: every memescan paper card in `memescan/data/cards.jsonl` (any verdict, any rule version).
  The entry price is the card's `price_t0`. These are the same entries the current grade plan uses.
  Neither experiment filters, adds or removes coins on audit quality. This is not the shadow filter
  and does not touch it.
- Price path: exactly what `memescan/grade.py` `points_for` returns for the card (DexScreener
  snapshot prints, about every 15 minutes, horizon 24h, elapsed capped at 24h). Only cards that
  `points_for` accepts are scored. Nothing is estimated between snapshots.
- Baseline = the current memescan grade plan, unchanged: entry at the t0 price; stop 25% below entry;
  sell half at +100%; trail the remainder 35% from the peak after that; if not at +100% and a snapshot
  at or after 45 minutes is still under +5%, sell the rest; otherwise sell at the last snapshot
  (24h). Costs: 1.5% slippage and 0.25% fee per side. A print through a level fills at that print.
  Order of checks at each snapshot: take-profit, stop, trail, dead money (same as `grade.simulate`).
- Replication check (reported, never tuned): the replicated baseline must equal `net_return` in
  `graded.jsonl` for every already-graded card to within 1e-9. Any mismatch is listed in the results.
- Ticket: $100 per full-size trade on a notional $10,000 book (1%). No cash limit is modeled (the
  baseline grades each card independently, up to about 27 are open at once). Equity = $10,000 plus
  realized trade P&L, stamped on the UTC exit date. Max drawdown = worst peak-to-trough of that
  equity curve, as a fraction of the peak.
- Two sets are reported separately: HISTORICAL REPLAY = cards with t0 before 2026-12-06T00:00:00Z
  (descriptive only: rules were fixed before scoring, but the baseline outcomes on those cards were
  already visible, so this set is not clean evidence). FORWARD = cards with t0 at or after
  2026-12-06T00:00:00Z. The forward set is the one that counts. It starts empty and fills as cards
  finish their 24h path. No backfilled forward history.
- Label: "New experiment, started December 5, 2026". Status: RESEARCH-ONLY. It can become "eligible"
  only if, on the FORWARD set, all three hold: at least 30 completed trades, max drawdown no worse
  than -10% of the $10,000 book, and net P&L above 0. The historical replay can never make it
  eligible. "Too few to trust" is shown for any group under 30 trades.
- Paper only. No keys, wallets, sessions, orders, exchange accounts or leverage. No volatility
  sizing, no vol-brake, no leverage momentum. Free public data only.

## MS-X1: exit variant (same entries, three exit changes)

Same simulation as the baseline with exactly these changes:

1. Trail on the remainder after the +100% sell-half is 40% from the peak (baseline 35%).
2. Dead money: if the +100% target has not been hit and a snapshot at or after 3 hours (10,800 s)
   is still under +5% of entry, sell the rest at that snapshot (baseline 45 minutes).
3. Liquidity pulled: if a snapshot's `liquidity_usd` is 20% or less of the previous recorded
   `liquidity_usd` for the same mint (a drop of 80% or more; a recorded value of 0 counts), sell
   everything left at that snapshot's price. Checked after take-profit, stop, trail and dead money at
   the same snapshot. The previous value must be no older than 2 hours. A missing value is "no data":
   the rule stays off for that snapshot and nothing is inferred.

Unchanged: stop 25%, sell half at 2x, costs, fills, ticket.

Liquidity data limit (known before scoring): memescan snapshots saved before this experiment have
no liquidity field. SIFT starts recording `liquidity_usd` on every new snapshot row (an additive
field; old rows are not edited). So item 3 cannot fire in the historical replay and only counts in
the FORWARD set, on snapshots that carry the field. The results state how many snapshots carried it.

## MS-R1: Red-market overlay (same entries and baseline exits, regime changes size and cap)

For each card compute the regime at its t0 from public data, using only candles that had already
closed (no look-ahead):

- Reference hour T = t0 floored to the UTC hour. Candle start times must be at or before T minus 1h.
- BTC and SOL 1h change = close / open of the candle that starts at T minus 1h.
- BTC and SOL 4h change = close of the candle that starts at T minus 1h divided by the open of the
  candle that starts at T minus 4h, minus 1.
- Fear and Greed = the alternative.me daily value for the UTC date of t0 (a value is published at
  00:00 UTC that day).
- RED if any of: BTC 1h <= -2.5%; SOL 1h <= -4%; BTC 4h <= -7%; SOL 4h <= -7%; Fear and Greed <= 20.
- If any needed input is missing the regime is "unknown" and is treated as RED (conservative). The
  number of unknown cards is reported.

Rules: in RED the ticket is $50 (half size) and the entry is SKIPPED if at least one overlay trade is
still open at t0. Otherwise the ticket is $100 with no cap. A trade is open from t0 until its exit
time, which comes from the unchanged baseline exit rules. Cards are processed in t0 order. Exits are
exactly the baseline's. Skipped entries are listed with what the baseline made on them.

Data: Coinbase Exchange public candles (BTC-USD, SOL-USD, granularity 3600) and the alternative.me
Fear and Greed API. No key.

Secondary view (pre-specified, shown but not the headline): the same overlay with the Fear and Greed
trigger removed (price triggers only). Reason: before scoring we saw that Fear and Greed has been 19
or lower on every day since Nov 22, 2026, so the Fear and Greed trigger alone will mark every entry
in the historical sample RED. Without the secondary view the overlay could not be told apart from
"always half size, one open".

Quiet mode (fewer than 15 graduations in an hour: max 1 open) is NOT IMPLEMENTED. It needs a count
of pump.fun graduations per hour. memescan does not record that. Its feed is DexScreener pairs
up to 48 hours old, capped at 60 and filtered to liquidity of $25,000 or more, so counting rows would
be a made-up proxy. We will not invent one. It can be added later, forward only, as a new
experiment, if a free graduation counter is recorded.

## What gets reported (the same for baseline, MS-X1 and MS-R1, on the same cards)

Trades, win rate (net return above 0), median and mean net return per trade, total P&L in dollars on
the tickets, return on the $10,000 book, max drawdown, worst trade, exit-reason counts. MS-X1 also:
number of cards whose result differs from baseline and the total P&L difference. MS-R1 also: number
of entries skipped and half-sized, and the baseline P&L on the skipped entries. For both: the
replication check, the number of unknown-regime cards, snapshot counts, and the caveats below.

## Caveats written in advance

- Small, short, correlated sample: about 160 graded cards over 10 days in one falling market. Many
  entries overlap in time. No claim is made from the historical replay.
- 15-minute granularity: stops, trails and dead-money exits are decided on saved prints, not ticks.
  Real fills in an illiquid coin would be worse than the 1.5% slippage assumption.
- A 3-hour dead-money cutoff and a 40% trail only matter when a coin sits near flat or runs, and most
  memecoins do neither. Differences may be small and mostly noise.
- Liquidity exit: forward only (see above). A rug usually also drops the price, so the stop may fire
  first and the rule may rarely add anything.
- The Fear and Greed trigger is already always on in this sample (see above).
- Everything is paper. Nothing here is a signal or financial advice.

## Files and wiring (not part of the frozen rules; may be edited without changing the rules)

- Code: `memescan/variants.py`, called after the grade step in `memescan/run.py` (never blocks the
  run) and from the daily publish through `paper_tests/new_2026_12/ms_variants.py`.
- Output the runner owns: `memescan/data/variants_summary.json`, `variants_regime.jsonl`,
  `variants_trades.jsonl`. Cards: `paper_tests/new_2026_12/MS-X1/` and `MS-R1/` (IDs MS-X1, MS-R1).
- No existing memescan record (audits, cards, snapshots, graded, shadow) is edited. The only change
  to existing code is the extra `liquidity_usd` field on newly written snapshot rows.
