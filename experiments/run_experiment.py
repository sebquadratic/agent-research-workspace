#!/usr/bin/env python3
"""Run the canonical replay experiment and append a log record."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
import statistics
import subprocess
import sys
import tempfile
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
LOG_PATH = Path(__file__).resolve().parent / "log.jsonl"
SEED = 20261218
EXPERIMENT_ID = "canonical-replay"
BASELINE_ID = "canonical-replay-v1"
REPLAY_ITERATIONS = 5
PROJECT_ID = "project.experiment"
WORK_ID = "work.experiment"


def git_sha() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def git_dirty() -> bool:
    result = subprocess.run(
        ["git", "status", "--porcelain"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return bool(result.stdout.strip())


def canonical_state_hash(state: dict[str, Any]) -> str:
    encoded = json.dumps(state, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def run_workload() -> dict[str, Any]:
    sys.path.insert(0, str(REPO_ROOT))
    from harness.event_store import SQLiteEventStore
    from harness.projection import Projector
    from harness.testing import seed_synthetic_project

    random.seed(SEED)
    error_count = 0
    samples_ms: list[float] = []
    events_replayed = 0
    state_hash = ""
    with tempfile.TemporaryDirectory() as temp:
        store = SQLiteEventStore(Path(temp) / "experiment.sqlite3")
        seed_synthetic_project(store, project_id=PROJECT_ID, work_id=WORK_ID)
        if not store.verify(PROJECT_ID):
            error_count += 1
        projector = Projector(store)
        for _ in range(REPLAY_ITERATIONS):
            started = time.perf_counter()
            try:
                state = projector.replay(PROJECT_ID)
                events = store.verified_events(PROJECT_ID)
            except Exception:
                error_count += 1
                continue
            samples_ms.append((time.perf_counter() - started) * 1000)
            events_replayed = len(events)
            state_hash = canonical_state_hash(state)
            if state.get("project", {}).get("projectId") != PROJECT_ID:
                error_count += 1
            if WORK_ID not in state.get("workItems", {}):
                error_count += 1
    if not samples_ms:
        samples_ms = [0.0]
    return {
        "errorCount": error_count,
        "eventsReplayed": events_replayed,
        "workUnits": len(samples_ms) if error_count == 0 else 0,
        "projectedStateSha256": state_hash,
        "replayMsMedian": statistics.median(samples_ms),
        "replayMsMin": min(samples_ms),
        "replayMsMax": max(samples_ms),
    }


def build_record(metrics: dict[str, Any]) -> dict[str, Any]:
    return {
        "schemaVersion": "1",
        "experimentId": EXPERIMENT_ID,
        "runId": f"run.{uuid.uuid4().hex}",
        "recordedAt": datetime.now(timezone.utc).isoformat(),
        "gitSha": git_sha(),
        "gitDirty": git_dirty(),
        "seed": SEED,
        "python": sys.version.split()[0],
        "workload": {
            "projectId": PROJECT_ID,
            "replayIterations": REPLAY_ITERATIONS,
        },
        "metrics": metrics,
        "baselineId": BASELINE_ID,
    }


def append_record(record: dict[str, Any], log_path: Path) -> None:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, sort_keys=True) + "\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, default=LOG_PATH)
    parser.add_argument("--print-only", action="store_true")
    args = parser.parse_args()
    record = build_record(run_workload())
    if not args.print_only:
        append_record(record, args.log)
    print(json.dumps(record, indent=2, sort_keys=True))
    return 0 if record["metrics"]["errorCount"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
