#!/usr/bin/env bash
# Daily ~9:05 AM ET trigger for #2 (z-score) and #3 (Bollinger) crypto mean reversion. PAPER ONLY.
# Each engine is idempotent ("already ran" for today's UTC day) and catches up missed days itself.
# Does not publish; the 10:30 AM publish picks the new marks up.
exec "$(dirname "$0")/catchup_paper.sh" morning
