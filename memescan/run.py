"""Scan and audit every run. Grade on the hour, or when --grade is passed."""

import sys
from datetime import datetime, timezone

import audit
import grade
import scan


def main(argv):
    scan.main()
    audit.main()
    try:
        import shadow
        shadow.main()  # NEW EXPERIMENT summary; never blocks the real run
    except Exception as err:  # noqa: BLE001
        print("memescan shadow summary skipped (%s)" % err)
    minute = datetime.now(timezone.utc).minute
    if "--grade" in argv or minute < 10:
        grade.main()
    else:
        print("memescan run: grade waits for the hourly tick.")
    try:
        import variants
        variants.main()  # NEW EXPERIMENTS MS-X1 / MS-R1 (paper only); never blocks the real run
    except Exception as err:  # noqa: BLE001
        print("memescan variants skipped (%s)" % err)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
