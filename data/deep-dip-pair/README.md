# S&P Deep Dip forward comparison

Two fresh $10,000 simulated accounts are scheduled to start December 17, 2026. Both use the original trade logic, 5 bp per side and a shared 10% closing drawdown halt. The second account only queues new buys when SPY closes above its 200-session moving average. Existing positions follow the same exits in both arms. The SPY benchmark uses the same starting capital and entry cost.

The December 16 membership file is a setup snapshot from Wikipedia's List of S&P 500 companies. Each scored session captures its own membership and completed Yahoo prices. If membership or required prices are missing, the run stops for review and leaves the last verified result published. Short-history listings can also block validation. The snapshot begins prospectively and does not establish historical membership before launch.

Run from the repository root after the close with pandas, lxml, yfinance and exchange-calendars installed:

```sh
python paper_tests/new_2026_12/capture_deep_dip.py
```

Publish only verified session files and status.json. Start balances alone are not observed performance.
