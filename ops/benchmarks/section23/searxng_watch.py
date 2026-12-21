#!/usr/bin/env python3
"""Read-only SearXNG degradation watch for §23 rounds.

Samples (a) engine-error / suspension lines in agora-app-searxng logs over
the last N minutes and (b) a relevance canary from inside the worker netns
(127.0.0.1:8080, the §12.2 loopback pin). Appends one JSON line per sample
to the log file. NEVER restarts anything — the per-run search gate in
launch_v7.sh is the enforcement; this is diagnosis only.
"""
import json
import subprocess
import sys
import time
from datetime import datetime, timezone

CONTAINER = "agora-app-searxng"
WORKER = "agora-app-worker"
WINDOW_MIN = 10
OUT = sys.argv[1] if len(sys.argv) > 1 else "searxng-watch.jsonl"


def sh(cmd, timeout=30):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except Exception as exc:  # noqa: BLE001 - watch must never crash the caller
        return f"<watch-error: {exc}>"


def main() -> None:
    logs = sh(["docker", "logs", f"--since={WINDOW_MIN}m", CONTAINER])
    errors = sum(1 for ln in logs.splitlines() if "ERROR" in ln or "WARNING" in ln)
    suspensions = sum(
        1 for ln in logs.splitlines() if any(k in ln for k in ("CAPTCHA", "403", "429", "suspended"))
    )
    canary = sh(
        [
            "docker", "exec", WORKER, "sh", "-c",
            "curl -s -m 20 'http://127.0.0.1:8080/search?q=capital+of+France&format=json' | head -c 2000",
        ]
    )
    relevant = "Paris" in canary and "France" in canary
    sample = {
        "ts": datetime.now(timezone.utc).isoformat(),
        "window_min": WINDOW_MIN,
        "log_error_warning_lines": errors,
        "suspension_markers": suspensions,
        "canary_relevant": relevant,
        "canary_bytes": len(canary),
    }
    with open(OUT, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(sample) + "\n")
    print(json.dumps(sample))


if __name__ == "__main__":
    main()
