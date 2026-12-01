# Follow the Money — competitor notes (what to borrow)

Short notes from Quiver Quantitative, Capitol Trades, Unusual Whales, Autopilot, and Dub. Borrow presentation patterns only. SIFT stays research/paper-only, anonymous, and never places orders.

## Quiver Quantitative

- **Politician portfolio leaderboard** ranked by estimated return (weekly return / profit / volume). Clear “who is winning” board up front.
- **Per-trade dashboard** separates trade date from filing date and shows amount ranges only — same honesty SIFT already uses.
- **Copyable strategies** (Congress Buys, named members, insider purchases) with CAGR, Sharpe, win rate, trade count.
- **Borrow:** leaderboard of people by average return + win rate + trade count; minimum-trade filter so one lucky print cannot top the board; keep trade date vs filing date distinct on every card.

## Capitol Trades / Capitol Markets

- Dense trade table (politician, issuer, published, traded, lag, size).
- Capitol Markets methodology: mark buys from transaction close, match later sells, and offer a **followable return from the filing/publication date** (the first day a copier could act).
- **Borrow:** dual clocks on every row — return from trade date *and* “if you copied on disclosure”; label disclosure lag in days; never invent exact dollar P&L from amount ranges (show % only).

## Unusual Whales

- Politics feed + **per-politician portfolio cards** with a single big % and Follow.
- Annual report: estimated portfolios vs SPY, share that beat the index.
- **Borrow:** person-level cards with one big result number; Follow opens that person’s trades; initials/avatar instead of photos (image-rights safe).

## Autopilot

- Connects an existing broker and copies disclosed politician / 13F / thematic portfolios after publication.
- Emphasizes that politician copies **lag by up to 45 days**.
- **Borrow:** frozen “copy top N by trailing return” paper rules filled on disclosure (next open), not on trade date; SPY benchmark beside the book; paper-only — no brokerage keys.

## Dub

- Marketplace of copy portfolios (politicians, hedge funds, creators) with performance history, holdings, and a Copy CTA.
- Politician trackers also lag disclosures; past performance disclaimer is prominent.
- **Borrow:** story-style cards that lead with the result (“Down ~X% since their sale”), a chart with the trade marked, and a clear “Follow [Name]” CTA — presentation only, not their branding or live copy execution.

## Altoneer-style trade story (presentation only)

Email-style story cards that work on phones:

1. Bold factual headline: “[Name] sold $TICKER on [date]” — facts from our data only.
2. TradingView-style line/area chart (green if up since the trade, red if down), marker + arrow at the trade date, latest price labeled on the right.
3. Big result line computed from real closes (“Down ~41% since their Oct 28 sale”).
4. Secondary line: “If you copied on disclosure …” using the public filing date.
5. “Follow [Name]’s trades” → that trader’s page on SIFT.
6. Small disclaimer: past performance is not indicative of future results; research, not advice.
7. Initials / person icon — no photos.

## SIFT shape (this upgrade)

| Piece | Pattern borrowed | SIFT rule |
| --- | --- | --- |
| Trade story cards (top 3, last 30 days) | Dub / Altoneer story + UW person card | Real prices only; sells show price path + “loss avoided” when the stock fell |
| Per-trade % / days held / copy-on-disclosure | Capitol Markets dual clock | Missing prices labeled; no hype claims |
| Trader leaderboard (cards + sortable table) | Quiver / UW | Min-trade filter; click → that person’s trades |
| Copy Top-N paper bots | Autopilot / Quiver strategies | $10k paper, next-day open, fees, SPY bench, forward ledger from merge date |
| Disclaimer | All of the above | Research not advice; disclosure delays called out |

Do not copy: live brokerage hooks, Autopilot/Dub order routing, Quiver Quantbase products, or any paid marketplace branding.
