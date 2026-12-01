#!/usr/bin/env python3
"""Run a CI stage, retain its log, and retry only recognized network failures."""
import argparse
import os
from pathlib import Path
import re
import subprocess
import sys
import time

# Specific integrity errors take precedence over generic download errors.
PATTERNS = [
    ("signature or checksum", r"BADSIG|NO_PUBKEY|EXPKEYSIG|BAD signature|invalid signature|not signed|Hash Sum mismatch|checksums? did NOT match|: FAILED$|signatures? (?:couldn't|could not) be verified"),
    ("disk space", r"No space left on device"),
    ("package or dependencies", r"Unable to locate package|unmet dependencies|has no installation candidate|held broken packages"),
    ("upstream network", r"Could not connect to|Temporary failure resolving|connection timed out|curl: \((?:6|7|28|56)\)|Failed to connect to"),
]


def classify(log):
    for label, pattern in PATTERNS:
        if re.search(pattern, log, re.I | re.M):
            return label
    return "unclassified failure"


def received_bytes():
    return sum(int(path.read_text()) for path in Path("/sys/class/net").glob("*/statistics/rx_bytes")
               if path.parents[1].name != "lo")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retry-network", action="store_true")
    parser.add_argument("stage", choices=("plan", "dependencies", "build", "runtime", "snapshot"))
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    logs = Path(os.environ["RUNNER_TEMP"]) / "rootfs-diagnostics"
    logs.mkdir(exist_ok=True)
    for attempt in range(1, 3 if args.retry_network else 2):
        path = logs / f"{args.stage}-{attempt}.log"
        start = time.monotonic()
        received = received_bytes()
        env = dict(os.environ, ROOTFS_NETWORK_RETRY=str(int(attempt > 1)))
        with path.open("wb") as log, subprocess.Popen(args.command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, env=env) as proc:
            for line in proc.stdout:
                sys.stdout.buffer.write(line)
                sys.stdout.buffer.flush()
                log.write(line)
        status = "passed" if proc.returncode == 0 else classify(path.read_text(errors="replace"))
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as report:
            print(f"- {args.stage}, attempt {attempt}: {status} ({time.monotonic()-start:.0f}s, exit {proc.returncode})", file=report)
            if args.stage == "build":
                print(f"  Runner network RX during this attempt: {received_bytes()-received} bytes", file=report)
        if status != "upstream network" or not args.retry_network or attempt == 2:
            return proc.returncode or 0
        time.sleep(10)
    return 1


if __name__ == "__main__":
    sys.exit(main())
