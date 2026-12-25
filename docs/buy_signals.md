# SIFT Buy Signals

Educational paper research only. No brokerage connection and no real-money orders.

## Pages

- Homepage card: `index.html#buy-signals-home`
- Signal list, watchlist, portfolio and backtest: `buy-signals.html`
- Individual record: `buy-signal.html?id=<signal id>`

## Data

Public files live under `data/buy_signals/`.

- `parameters.json` holds configurable screening preferences.
- `models/v1.json` is the active experimental scoring model.
- `registry/<id>.json` is the permanent signal record. Original entry prices are never rewritten.
- `watchlist.json` is kept separate from triggered signals.
- `backtest.json` is the historical test. It is not forward performance.
- `summary.json` feeds the homepage card.

## Daily update

```bash
python3 -m tools.buy_signals.update
```

The `buy-signals-daily` workflow runs the same command after the US close on weekdays.

## Import

Standard JSON fields: `schema_version`, `source`, `ticker`, `company`, `industry`, `signal_type`, `opportunity_score`, `reason`, `sources`, `risks`.

```bash
python3 -m tools.buy_signals.import_cli --payload path/to/alert.json
```

The `buy-signals-import` workflow accepts `repository_dispatch` event `buy_signal_import` or a manual `workflow_dispatch` payload. GitHub write access is the authentication. Imported alerts are validated, checked for duplicates, queued, and rescored by the SIFT scanner. An imported alert does not become a permanent buy signal unless the SIFT gates pass.

Direct ChatGPT scheduled delivery is not treated as operational until a live end-to-end import from that automation has been completed. The independent SIFT scanner is the primary discovery path.

## Scoring

Model v1 uses the initial experimental weights. A buy signal also needs minimum financial health, liquidity, and verified SEC information. Watchlist and monitoring names are not signals.

## Backtest limits

Historical tests use prices and SEC facts available on each evaluation date, next-session entry, and explicit costs. Some bankrupt or delisted tickers have no public price history in the free chart source. Those names are listed as unavailable. Untested fields stay labeled untested.
