# Forward strategy testing desk — local review

Prepared 2026-12-07 for Brian. Base: `8e25150ca6b05d7891eab2b7679742c157958d9e`.
Branch: `codex/sift-homepage-clarity`. These changes have not been published.

## Delivered

- Forward-first homepage, prominent signed returns, brief strategy rules and
  separate Forward test / Historical backtest links on strategy cards and directory rows.
- Homepage strategy dashboard appears before disclosure stories. Stock/ETF and
  crypto filters, trade activity and historical backtests remain accessible.
- A forward drawdown breach explicitly says tracking continues. A recorded halt
  remains a separate state. Disclosure price changes do not claim a filer's profit.
- The existing offline homepage builder now generates `data/home_experiments.json`.
  Its 141,112 bytes replace a 10,083,428-byte experiment bundle on the homepage
  (98.60% smaller). This measures that asset, not total page size or measured latency.
  Strategy detail pages retain the full historical bundle.
- Before generating the summary, the builder compares every normalized forward
  field with the original bundle and refuses to write if any differs.
- Daily research candidate template and README handoff instructions. This is not
  a scheduler, importer or permission to launch a new forward test.

## Verification

Real installed Chrome, headless, against a local HTTP server under `/sift/`:

- Desktop 1440 × 1000 and mobile 390 × 844: PASS.
- Six dynamic dashboard cards, market filters, Recent Trades and Forward Tests
  switching, backtest links, no horizontal overflow in dark or light themes.
- Desk and experiment backtest links select the actual Historical backtest
  panel (`aria-selected=true`, visible panel), rather than merely changing a URL.
- Homepage requests the summary and never the full experiment bundle.
- No JavaScript page errors. External requests blocked during this offline check.
- Screenshots and `browser-verification.json` are saved in the sibling
  `sift-website-review` folder. The screenshots were visually inspected.

Python checks (UTF-8 mode, local temporary directory):

```
python -B -X utf8 -m pytest tools/test_forward_desk.py tools/test_homepage.py tools/test_lab.py tools/test_winners.py tools/test_follow_money_returns.py tools/test_factsheets.py -q
```

Changed checkout: **48 passed, 9 failed**. Clean base checkout with the same
existing tests: **42 passed, the same 9 failed**. All six added checks pass.
This is not a fully green regression suite. Existing failures were left visible:

- `test_lab.py`: real_ledgers_and_feed; number_states_are_distinct;
  strategy_to_watch_uses_activity_not_return; benchmark_matching_and_selection;
  factsheet_tabs_render_for_every_kind.
- `test_winners.py::test_every_page_has_share_meta`: conditions.html lacks the
  stylesheet expected by the existing test.
- `test_follow_money_returns.py`: copy_line_uses_disclosure_date;
  result_line_buy_up; result_line_sell_down. These encounter the existing
  Unix-specific `strftime("%b %-d")` on Windows.

JavaScript syntax checks and `git diff --check` pass. Rebuilding is idempotent.
Git comparison confirms no edits to financial data, history, existing strategy
rules, paper-test code, disclosure records or forward ledgers. No strategy was
executed, and no price refresh, commit, push or deployment was performed.

## Next steps

Review the local design before publication. The normal publishing host already
runs `tools/build_home_desk.js`; the generated summary must ship with these changes.
Use the normal cache-version update for all affected pages when publishing.
Do not run `publish.sh` merely to preview: it refreshes data and can commit/push.

For daily research, pass the template and existing catalog to the other chat.
Record the source, proposed adaptation and exact timing/cost assumptions, then
freeze a reviewed version before starting a dated paper account. Active versions
retain their original rules and forward history. No historical result is forward
evidence, and no daily candidate must be accepted just to meet a quota.
