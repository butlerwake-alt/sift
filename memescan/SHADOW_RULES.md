# NEW EXPERIMENT — memescan shadow filter v1

**Started December 1, 2026. Paper only. Shadow only. Not original evidence.**
Category: Memecoin Bot Strategy.

## Why we picked this

A public 20-page "trading desk" prompt claims a stricter rug filter (liquidity,
holder concentration, bundled wallets, a honeypot quote, a 70-point score)
keeps you out of dead coins. We copy only its numbers, run them next to
memescan's existing v2 checklist without trading, and compare coins it
rejected with coins it passed on what the price did next. The prompt's
profit claims are unverified and are not used. Its sign-up link, deposits and
live trading are not used either.

## What it does and does not touch

- Existing v2 verdicts, cards, grades and every past record are unchanged.
- For each coin the v2 audit looks at, once per coin per 24h, one extra row is
  appended to `data/shadow_verdicts.jsonl`: `pass`, `reject` (with the first red
  check and reason), `no_data` (a check could not be run: never counted as a
  pass) or `pending` (pool under 10 minutes old; looked at again next run, not logged yet).
- `data/shadow_summary.json` is rebuilt each run. It compares
  current verdict vs shadow verdict on forward outcomes (1h and 24h price change
  from the saved snapshots, max drawdown, rug = fell 80%+, doubled), plus the
  memescan paper-plan net return where a grade exists.
- `data/shadow_rugs.json` is our own list of coins that fell 80%+ within 24h,
  used by the "dev rugged before" check.
- Public read-only data only: DexScreener and RugCheck (already fetched by the
  audit), GeckoTerminal pool read, Jupiter quotes (a read: no wallet, no
  signing, no swap). No keys, no login, no orders.

## Thresholds copied from the prompt (page refs are the 20 PDF pages)

| Role | Check | Threshold | Page |
|---|---|---|---|
| Scanner S1 | Liquidity | under $20,000 = reject | 4, 5, 17 |
| Scanner S2 | Top 10 holders (pool and curve out) | over 25% = reject | 4, 5 |
| Scanner S3 | Price change 1h | over +200% = reject | 4, 5 |
| Scanner S4 | Copycat of a runner | name/symbol copies a coin up 300%+ today | 4, 5 |
| Scanner S7 | Pool age | under 10 min = wait (60 min then drop) | 4, 5 |
| Auditor A1/A2 | Mint / freeze authority | must be null | 4, 5 |
| Auditor A3 | Token-2022 extensions | transfer fee, hook, permanent delegate, non-transferable = reject | 4, 5 |
| Auditor A4 | LP burned/locked for this pool | under 99% = reject; liquidity down 50% since first seen = reject | 4, 5 |
| Auditor A5 | Honeypot: $5 buy and sell quote | no sell route, or price impact 10%+ = reject | 4, 5 |
| Holder H1 | Dev wallet | holds 5%+, sold, or rugged before = reject | 4, 5 |
| Holder H2 | Bundled wallets | biggest linked group 5+ wallets, or insiders 15%+ of supply = reject | 4, 5 |
| Analyst | Score 0–100 | under 70 = reject (full size at 80) | 4, 5, 17 |
| Skeptic | Hard reasons | 2 or more = reject | 4, 17 |
| Executor E1 | Re-check | liquidity down 20%+ since first seen = reject | 5 |
| Sizer | Ticket | 3% risk / 25% stop, cap 2% of pool, max $25, min $2 (logged only) | 5, 16, 17 |

Analyst score = 100 × (alive + organic + flush + (1 − chase)) / 4, where
alive = 1h volume / $25,000, organic = unique buyers 1h / 80 (halved if sellers
exceed buyers, halved again for 3+ bundled wallets or a curve under 10 min),
flush = 1 if 5m sells ≤ buys, 0.5 if ≤ 1.5×, else 0, chase = 1h change / 200%,
all clamped 0–1. Social weight is 0 (no X data).
Skeptic hard reasons: a number within 20% of its kill line, sellers ahead in 5m,
a non-pool holder over 8%, 5m volume under 1/12 of 1h volume.

## Our adaptations (written down so nothing is hidden)

- The prompt says "buy vs sell within 2%". Normal pool fees alone cost about
  2–3% on a round trip, so almost no real coin can meet that. We reject on no
  sell route, price impact 10%+, or a round-trip loss over 12% (a sell tax).
  The literal 2% test is logged as `strict_2pct_gap` on every row so it can be
  tested on outcomes later without refetching.
- The prompt applies these at pump.fun graduation. memescan's feed is pairs up
  to 48 hours old, so results are for a different moment in a coin's life.
- "Dev rugged before" uses our own rug list (coins that fell 80%+), not the
  prompt's RugCheck stream, and triggers at 1 prior rug.
- "No data is never a pass": a check that cannot run gives `no_data`, and
  `no_data` coins are reported separately from `pass`.

## Not implemented (and why)

- S5 FOMO coin-page warnings: needs a FOMO session. Not allowed.
- S6 holders growth under 0% in 10 min: needs holder counts 10 minutes apart; memescan looks at each coin once.
- H3 delegate over 10 holder accounts: getProgramAccounts is blocked on free public RPC.
- H4 fresh-wallet share of top 20: 20 signature lookups per coin; free RPC rate-limits.
- H5 top holder sells 8%+ in 5 min: needs live position polling.
- Social score (X): needs X API credits. Weight 0.
- Skeptic "dev funded under 60 min before launch": needs wallet funding history.
- Executor dip entry, fills, guard exits: no orders in paper mode; memescan grades from the t0 price.
- Everything about wallets, FOMO deposits, copy-trading, perps, X posting, routines: not rug filters.

## Reading the results

Fewer than 30 completed 24h outcomes in a group is "too few to trust". Most
memecoins go to zero; the point is to measure whether the filter separates
survivors from collapses, not to find trades.
