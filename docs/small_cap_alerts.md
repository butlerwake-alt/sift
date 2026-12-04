# Small-Cap Stock Alerts

Educational alerts about listed micro- and small-cap AI, robotics, autonomy and related technology companies, shown on the
homepage (`#small-cap-alerts`, between Trade stories and Copy the top traders) and on `small-cap-alerts.html`.
No buy or sell instructions, no projected returns, no personal holdings or chat content.

## Moving parts

| Piece | File | Job |
| --- | --- | --- |
| Canonical record + validator | `tools/small_cap/schema.py` | One strict, versioned JSON record per alert (`schema_version` 1). Used by the producer before it notifies or publishes and by ingestion before it stores. |
| Policy (versioned config) | `data/small_cap_alerts/policy.json` | Thresholds, sectors, alert types, evidence kinds, blocked hosts, forbidden copy patterns. Public. |
| Alert store + feed | `tools/small_cap/feed.py` | `data/small_cap_alerts/alerts/<id>.json` (immutable history), `feed.json` (derived, newest first), `last_check.json`. |
| Ingestion | `tools/small_cap/ingest.py`, `.github/workflows/small-cap-ingest.yml` | `repository_dispatch` `small_cap_alert` and `small_cap_check`. |
| Producer | `tools/small_cap/producer.py`, `.github/workflows/small-cap-producer.yml` | The one authoritative producer: private notification and publication from the same record, with a ledger. |
| Deployment check | `tools/small_cap/wait_live.py` | Waits until the live feed lists the alert; asks Pages for a rebuild if the build errored. |
| Front end | `small_cap_alerts.js`, `small_cap_alerts.css`, `small-cap-alerts.html` | Renders with `textContent` only, https links only, "Unavailable" for missing figures. |
| Preview + acceptance | `tools/small_cap/preview.py`, `tools/small_cap/e2e_preview.py`, `tools/small_cap/fixtures/` | Fictional fixtures through the real pipeline in a throwaway copy of the site under `/sift/`. |

Pages publishes the repository root (`Deploy from a branch`, `main`, `/`), so the public feed lives at
`https://butlerwake-alt.github.io/sift/data/small_cap_alerts/feed.json`.

## What qualifies (policy v1, provisional)

The only existing monitor in this repository is the XRP accumulation monitor (`tools/xrp_alerts.py`). Its criteria are about
XRP wallets and do not transfer, and no small-cap monitor was reachable, so the thresholds are exposed in
`data/small_cap_alerts/policy.json` as **provisional defaults**. `values_to_supply` lists what you still need to provide:

| Key | Provisional value | Meaning |
| --- | --- | --- |
| `thresholds.market_cap_usd.max` | $2B | Above this the record is rejected. |
| `thresholds.market_cap_usd.micro_max` | $300M | Micro-cap boundary (informational). |
| `thresholds.already_moved_pct` | 15 | At or above this move since the evidence became public, timing is `update`, not `early`. |
| `thresholds.min_avg_daily_dollar_volume_usd` | $250K | Below this a "Thin trading" flag shows. |
| `thresholds.runway_warning_months` | 12 | Below this a "Short cash runway" flag shows. |
| `thresholds.max_evidence_age_days` | 7 | A New Catalyst cannot rest on evidence older than this. |
| `thresholds.min_check_commit_interval_minutes` | 60 | Scanner heartbeats closer than this are not committed (limits deploys). |

Replace the numbers with the existing monitor's, bump `policy_version`, and update the fixtures and `policy_version` on records.

Rules enforced on the server for every record:

* Listed on NASDAQ, NYSE or NYSE American; a verified market cap inside the range.
* Alert types: `new_catalyst`, `follow_up`, `risk_update`.
* `timing` is recomputed from the price move since the evidence became public: `early`, `update` (already moved) or
  `unconfirmed` (move unavailable). A New Catalyst must be `early`; a stock that already ran is a Follow-up or Risk Update.
* Evidence types separate signed or binding commitments (paid deployment, order expansion, contract award, signed contract) from a
  disclosed production milestone, pilots, nonbinding agreements and management targets. The card labels each differently.
* At least one primary public source: an SEC filing (host must be sec.gov), company investor relations, a customer release, or a
  government release (government domain). Social, forum and chat hosts are refused: rumors and posts are private leads, not evidence.
* Source URLs: https only, no credentials, no IP literals, no custom ports, no reserved or private hosts.
* Public copy is plain text with no angle brackets and is scanned for advice, return multiples, holdings and chat wording.
  This is a guardrail, not a substitute for review.
* Unknown fields are rejected, so private data cannot ride along.
* Figures may be `null`. A figure with a value needs `as_of` and `source`; the page prints "Unavailable" for the rest.

## The record

Top-level fields (see `tools/small_cap/fixtures/preview_new_catalyst.json` for a full example):
`schema_version`, `policy_version`, `id`, `alert_type`, `timing`, `related_alert_id` (optional), `published_at`, `evidence_public_at`,
`ticker`, `company`, `exchange`, `sector`, `evidence_type`, `headline`, `what_changed`, `why_now`, `already_moved`, `risks[]`,
`invalidation[]`, `market_cap`, `price_at_alert`, `price_move`, `volume_liquidity`, `financing`, `evidence[]`.

`id` is `sca_YYYYMMDD_TICKER_xxxxxxxx` where the date is the evidence date and the hash covers ticker, alert type, evidence date and
the primary evidence URL, so rescanning the same evidence gives the same id. The permanent URL is
`https://butlerwake-alt.github.io/sift/small-cap-alerts.html?alert=<id>`.
A stored record is never edited; a change of mind is a new Follow-up or Risk Update with its own id. Re-sending an id with different
content is rejected.

## Producer and delivery

`producer.py` is the single producer. Do not run a second scanner anywhere else.

1. The scanner (`SMALL_CAP_SCANNER_CMD`) prints `{"scanner_id", "checked_at", "run_id"?, "candidates_reviewed", "candidates": [alert, ...]}`.
   Candidates may omit `id`, `timing`, `published_at`, `schema_version`, `policy_version`; the producer fills them.
2. Each candidate is validated. A valid one gets a ledger entry on the `small-cap-state` branch (public, no secrets).
3. Delivery: a private notification is generated from the record (title, ticker, what changed, already moved, why now, alert id and
   permanent link) and sent through the first configured channel: ntfy, then Telegram.
4. Publication: the same record is sent as `repository_dispatch` event `small_cap_alert`, `client_payload: {"alert": <record>}`.
5. The ledger keeps `delivery` (`pending`, `attempting`, `sent`, `failed`, `unknown`) and `publication`
   (`pending`, `dispatched`, `published`, `failed`) separately. Every run retries whichever step is not finished. A sent notification is
   never sent again. If a delivery attempt ends without a recorded outcome it becomes `unknown` and is only resent by hand
   (`workflow_dispatch` input `resend_id`), because a second push is worse than a missed one. A dispatched alert is confirmed `published`
   when the live feed lists it; if it is not live after 20 minutes it is dispatched again, which is safe.
6. After a successful scan the producer sends `small_cap_check` so the page can show **Last checked**. Nothing else writes that time,
   and a failed scan sends nothing. **Last alert published** comes only from the newest record.

With no delivery secrets, delivery stays `pending` (reported, not an error) and publication still proceeds, so the section and
ingestion remain testable.

### Where the private notification arrives

Outside ChatGPT. With ntfy, as a push notification in the ntfy mobile or desktop app subscribed to your secret topic. With Telegram,
as a message from your bot in the chat you configure. Tapping either opens the alert's permanent SIFT URL.

## Ingestion (`repository_dispatch`)

Event type `small_cap_alert`, alert under `client_payload.alert`. Example:

```bash
gh api repos/butlerwake-alt/sift/dispatches -f event_type=small_cap_alert --input payload.json
# payload.json: {"event_type":"small_cap_alert","client_payload":{"alert":{...}}}
```

GitHub only accepts the call from a token with write access to the repository, which is the authentication. The workflow reads the
event from `$GITHUB_EVENT_PATH` and never interpolates it into a shell. Steps: validate (reject writes nothing, so the last good feed
stays), write `alerts/<id>.json`, rebuild `feed.json` from all records, commit, push with retry from the new tip when another writer
moved `main`, then wait for the live feed to list the alert. Replays and concurrent runs for different alerts reconcile because the
feed is always rebuilt from the per-alert files. Runs are grouped per alert id; different alerts run in parallel.

If the push succeeds but the Pages build fails, the run asks Pages to rebuild (up to twice), then fails with the reason in the job
summary. Retry by re-running the workflow, by sending the same alert again, or by running **small-cap-ingest** manually with
`alert_id`. None of these can create a second card.

## Tests

```bash
python3 -m pytest tools/test_small_cap.py        # 70+ unit and integration tests, local bare git remotes, local HTTP stand-ins
python3 tools/small_cap/e2e_preview.py --video-dir /tmp/v --shots /tmp/s   # browser acceptance under /sift/ (needs playwright)
python3 tools/small_cap/preview.py --out /tmp/sift-preview --fixture preview_new_catalyst.json --serve 8123
python3 tools/small_cap/ingest.py verify         # also run by publish.sh before it publishes
```

Fixtures carry `preview_fixture: true` and `example.com` hosts. Production ingestion rejects both, and `preview` mode refuses to write
the production data directory.

## One-time setup to go live

1. Merge to `main`. `repository_dispatch` and `schedule` workflows only run from the default branch.
2. Settings > Actions > General > Workflow permissions: allow read and write (the workflows also request `contents: write` and
   `pages: write` themselves). Settings > Pages must stay on **Deploy from a branch**, `main`, `/ (root)`.
3. Private delivery, pick one and add repository secrets (Settings > Secrets and variables > Actions):
   * ntfy: `SMALL_CAP_NTFY_URL` = `https://ntfy.sh/<long random topic>` (treat the topic as a password) and subscribe to it in the ntfy app;
     optional `SMALL_CAP_NTFY_TOKEN` for a protected topic.
   * Telegram: `SMALL_CAP_TELEGRAM_BOT_TOKEN` (from BotFather) and `SMALL_CAP_TELEGRAM_CHAT_ID`.
4. Only if the producer runs outside this repository: a fine-grained personal access token limited to this repository with
   Contents: Read and write (what GitHub requires to create a `repository_dispatch`), stored as `SIFT_DISPATCH_TOKEN` in the producer's
   secrets. Inside Actions the producer uses `GITHUB_TOKEN`.
5. Scanner: implement the JSON contract above, set the repository variable `SMALL_CAP_SCANNER_CMD`, and supply the values in
   `values_to_supply`. Until then the scheduled producer only retries and reconciles, and the site shows no check time.
6. Smoke test without publishing anything: send a deliberately invalid dispatch and confirm the run fails with "Rejected" and the feed
   does not change:
   `gh api repos/butlerwake-alt/sift/dispatches -f event_type=small_cap_alert -f 'client_payload[alert][id]=x'`
