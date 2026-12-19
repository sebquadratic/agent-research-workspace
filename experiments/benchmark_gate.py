#!/usr/bin/env python3
"""Reject experiment runs that are incomplete, irreproducible, or off baseline."""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_LOG = Path(__file__).resolve().parent / "log.jsonl"
DEFAULT_BASELINE = Path(__file__).resolve().parent / "baseline.json"
SHA_RE = re.compile(r"^[a-f0-9]{40}$")
HASH_RE = re.compile(r"^[a-f0-9]{64}$")
REQUIRED_SEED = 20261218
REQUIRED_EXPERIMENT = "canonical-replay"


class GateError(ValueError):
    """The experiment record failed a reproducibility check."""


def current_git_sha() -> str:
    result = subprocess.run(
        ["git", "rev-parse", "HEAD"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        raise GateError(f"experiment log is missing: {path}")
    records: list[dict[str, Any]] = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            payload = json.loads(line)
        except json.JSONDecodeError as exc:
            raise GateError(f"log line {line_number} is not JSON") from exc
        if not isinstance(payload, dict):
            raise GateError(f"log line {line_number} is not an object")
        records.append(payload)
    if not records:
        raise GateError("experiment log has no records")
    return records


def require_mapping(record: dict[str, Any], key: str) -> dict[str, Any]:
    value = record.get(key)
    if not isinstance(value, dict):
        raise GateError(f"{key} must be an object")
    return value


def require_finite_number(metrics: dict[str, Any], key: str) -> float:
    value = metrics.get(key)
    if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
        raise GateError(f"metrics.{key} must be a finite number")
    return float(value)


def require_int(value: Any, label: str) -> int:
    if type(value) is not int:
        raise GateError(f"{label} must be an integer")
    return value


def validate_identity(record: dict[str, Any], *, require_head_sha: bool) -> None:
    if record.get("schemaVersion") != "1":
        raise GateError("schemaVersion must be 1")
    if record.get("experimentId") != REQUIRED_EXPERIMENT:
        raise GateError("experimentId must be canonical-replay")
    if not isinstance(record.get("runId"), str) or not record["runId"]:
        raise GateError("runId is required")
    seed = require_int(record.get("seed"), "seed")
    if seed != REQUIRED_SEED:
        raise GateError(f"seed must be {REQUIRED_SEED}")
    git_sha = record.get("gitSha")
    if not isinstance(git_sha, str) or SHA_RE.fullmatch(git_sha) is None:
        raise GateError("gitSha must be a 40-character commit SHA")
    if require_head_sha and git_sha != current_git_sha():
        raise GateError("gitSha does not match HEAD")
    if not isinstance(record.get("gitDirty"), bool):
        raise GateError("gitDirty must be a boolean")


def validate_metrics(record: dict[str, Any]) -> None:
    workload = require_mapping(record, "workload")
    iterations = require_int(workload.get("replayIterations"), "workload.replayIterations")
    if iterations < 5:
        raise GateError("workload.replayIterations must be an integer >= 5")
    metrics = require_mapping(record, "metrics")
    error_count = require_int(metrics.get("errorCount"), "metrics.errorCount")
    if error_count != 0:
        raise GateError("metrics.errorCount must be 0")
    events = require_int(metrics.get("eventsReplayed"), "metrics.eventsReplayed")
    if events <= 0:
        raise GateError("metrics.eventsReplayed must be a positive integer")
    work_units = require_int(metrics.get("workUnits"), "metrics.workUnits")
    if work_units != iterations:
        raise GateError("metrics.workUnits must equal workload.replayIterations")
    state_hash = metrics.get("projectedStateSha256")
    if not isinstance(state_hash, str) or HASH_RE.fullmatch(state_hash) is None:
        raise GateError("metrics.projectedStateSha256 must be a SHA-256 hex digest")
    median = require_finite_number(metrics, "replayMsMedian")
    minimum = require_finite_number(metrics, "replayMsMin")
    maximum = require_finite_number(metrics, "replayMsMax")
    if median <= 0 or minimum <= 0 or maximum <= 0:
        raise GateError("replay timings must be greater than 0")
    if not minimum <= median <= maximum:
        raise GateError("replay timings must satisfy min <= median <= max")


def validate_record(record: dict[str, Any], *, require_head_sha: bool) -> None:
    validate_identity(record, require_head_sha=require_head_sha)
    validate_metrics(record)


def compare_baseline(record: dict[str, Any], baseline: dict[str, Any]) -> None:
    if baseline.get("baselineId") != record.get("baselineId"):
        raise GateError("baselineId does not match baseline.json")
    baseline_seed = require_int(baseline.get("seed"), "baseline.seed")
    if baseline_seed != record.get("seed"):
        raise GateError("seed does not match baseline.json")
    expected_hash = baseline.get("projectedStateSha256")
    actual_hash = record["metrics"]["projectedStateSha256"]
    if actual_hash != expected_hash:
        raise GateError("projectedStateSha256 does not match baseline")
    baseline_events = require_int(baseline.get("eventsReplayed"), "baseline.eventsReplayed")
    if record["metrics"]["eventsReplayed"] != baseline_events:
        raise GateError("eventsReplayed does not match baseline")


def evaluate(
    log_path: Path,
    baseline_path: Path,
    *,
    require_head_sha: bool,
) -> dict[str, Any]:
    records = load_jsonl(log_path)
    record = records[-1]
    validate_record(record, require_head_sha=require_head_sha)
    if not baseline_path.is_file():
        raise GateError(f"baseline is missing: {baseline_path}")
    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    if not isinstance(baseline, dict):
        raise GateError("baseline.json must be an object")
    compare_baseline(record, baseline)
    return {
        "status": "pass",
        "runId": record["runId"],
        "gitSha": record["gitSha"],
        "seed": record["seed"],
        "projectedStateSha256": record["metrics"]["projectedStateSha256"],
        "eventsReplayed": record["metrics"]["eventsReplayed"],
        "errorCount": record["metrics"]["errorCount"],
        "workUnits": record["metrics"]["workUnits"],
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG)
    parser.add_argument("--baseline", type=Path, default=DEFAULT_BASELINE)
    parser.add_argument("--allow-stale-sha", action="store_true")
    args = parser.parse_args()
    try:
        report = evaluate(args.log, args.baseline, require_head_sha=not args.allow_stale_sha)
    except GateError as exc:
        print(json.dumps({"status": "fail", "error": str(exc)}, indent=2))
        return 1
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
