# Leverage Lab (New experiment, Research-only, paper only)

Walled-off leveraged section of SIFT, approved by Brian Dieder on 2026-12-12 as the single exception to the no-leverage rule.
Live page: https://butlerwake-alt.github.io/sift/leverage.html

- Specs (frozen, hashed before any backtest, 2026-12-12 22:57 ET): `specs/`, hashes in `SHA256SUMS.txt`.
- Engine: `engine.py` (isolated-margin perp model). Data loader: `fetch.py` (data.binance.vision archives; OKX funding for the current month only).
- `run_backtest.py` ran once and wrote `backtest_results.json` (frozen evidence; the script refuses to overwrite it).
- `build.py` runs in publish.sh (non-fatal step `leverage_lab`): adds forward paper tracking from 2026-12-13 and writes `data/leverage_lab.js`.
- The wall: nothing here is read by data.js, rankings, desk scoring, the home page or Live View. publish.sh refuses to publish if an `LL-n-NNx` id or `LEVERAGE_LAB` shows up in data.js, ranks.json, history.json, data/desk_view.js, data/home_experiments.json, new_experiments_data.js or research_data.js.
- Not built (forbidden): vol sizing, vol brakes, leveraged momentum variants (no leveraged top-coin momentum, no leveraged vol-targeted trend b1/b2).

## Backtest results (window ends 2026-11-30; N = 12 trials, deflated-Sharpe bar SR0 = 8.743 annual)

| Variant | Lev | CAGR | Max DD | Sharpe | Liquidations | Trades | Win % | DSR prob | Verdict |
|---|---|---|---|---|---|---|---|---|---|
| LL-1-1x | 1x | -100% | 100% | -0.123 | 1 | — | — | 0 | benchmark |
| LL-1-2x | 2x | -100% | 100% | -2.799 | 1 | — | — | 0 | FAIL |
| LL-1-3x | 3x | -100% | 100% | -1.472 | 1 | — | — | 0 | FAIL |
| LL-1-5x | 5x | -100% | 100% | -0.917 | 1 | — | — | 0 | FAIL |
| LL-1-10x | 10x | -100% | 100% | 0.115 | 1 | — | — | 0 | FAIL |
| LL-1-25x | 25x | -100% | 100% | -19.151 | 1 | — | — | 0.072 | FAIL |
| LL-2-2x | 2x | 4.39% | 21.63% | 0.573 | 1 | — | — | 0 | FAIL |
| LL-2-3x | 3x | 6.68% | 11.85% | 1.442 | 2 | — | — | 0 | FAIL |
| LL-3-10x | 10x | -31.18% | 85.88% | -0.788 | 0 | 1002 | 34.8 | 0 | FAIL |
| LL-3-25x | 25x | -79.73% | 99.06% | -1.07 | 0 | 644 | 32 | 0 | FAIL |
| LL-4-3x | 3x | -8.04% | 63.39% | -0.262 | 0 | 45 | 26.7 | 0 | FAIL |
| LL-4-5x | 5x | -15.8% | 83.45% | -0.285 | 0 | 45 | 26.7 | 0 | FAIL |

Time to ruin (LL-1, 83 monthly starts 2020-01..2026-11): 1x ever 15.7% (≤30d 0%, median 778 d); 2x ever 45.8% (≤30d 2.4%, median 377 d); 3x ever 60.2% (≤30d 3.6%, median 183 d); 5x ever 80.7% (≤30d 18.1%, median 79 d); 10x ever 90.4% (≤30d 44.6%, median 30 d); 25x ever 95.2% (≤30d 81.9%, median 4 d).

See DEVIATIONS.md for the data fix and interpretation notes.
