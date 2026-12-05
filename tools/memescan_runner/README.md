Version-controlled copies of the box memescan runner scripts (the live ones run from /workspace/memescan_runner/).
- loop.sh: every 15 minutes, with an outer 1600s timeout so a hung run cannot stall the next one; writes a heartbeat to the daily log and loop.out.
- run.sh: scan/audit/grade every 15 min, self-healing publish (abort stuck rebase, fetch, rebase only if memescan/data untouched on the remote, otherwise reset + regenerate + recommit, retry with backoff, backup branches).
- staleness_check.sh: logs "!!!!! STALE !!!!!" and writes /workspace/memescan_runner/STALE when local or live memescan data is older than 60 min.
Paper only: no keys, wallets or orders.

Box suspension: the sandbox VM is paused when idle (seen 23:59-01:50 ET on 2026-12-05). A plain `sleep` only counts awake time, so loop.sh polls the wall clock every 20s and runs immediately after the box wakes. Nothing can run while the VM is paused; the watchdog routine's wake-ups should also run `bash /workspace/memescan_runner/run.sh` (flock-safe).
