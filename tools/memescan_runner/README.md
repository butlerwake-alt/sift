Version-controlled copies of the box memescan runner scripts (the live ones run from /workspace/memescan_runner/).
- run.sh: scan/audit/grade every 15 min, self-healing publish (abort stuck rebase, fetch, rebase only if memescan/data untouched on the remote, otherwise reset + regenerate + recommit, retry with backoff, backup branches).
- staleness_check.sh: logs "!!!!! STALE !!!!!" and writes /workspace/memescan_runner/STALE when local or live memescan data is older than 60 min.
Paper only: no keys, wallets or orders.
