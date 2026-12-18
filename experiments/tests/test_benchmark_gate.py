import json
import tempfile
import unittest
from pathlib import Path

from experiments.benchmark_gate import GateError, evaluate, validate_record

HEAD_SHA = "a" * 40
STATE_HASH = "b" * 64


def valid_record(**overrides):
    record = {
        "schemaVersion": "1",
        "experimentId": "canonical-replay",
        "runId": "run.test",
        "recordedAt": "2026-12-18T00:00:00+00:00",
        "gitSha": HEAD_SHA,
        "gitDirty": False,
        "seed": 20261218,
        "python": "3.12.3",
        "workload": {"projectId": "project.experiment", "replayIterations": 5},
        "metrics": {
            "errorCount": 0,
            "eventsReplayed": 4,
            "workUnits": 5,
            "projectedStateSha256": STATE_HASH,
            "replayMsMedian": 1.2,
            "replayMsMin": 1.0,
            "replayMsMax": 1.4,
        },
        "baselineId": "canonical-replay-v1",
    }
    record.update(overrides)
    return record


def valid_baseline():
    return {
        "baselineId": "canonical-replay-v1",
        "seed": 20261218,
        "projectedStateSha256": STATE_HASH,
        "eventsReplayed": 4,
    }


class BenchmarkGateTests(unittest.TestCase):
    def write_case(self, record, baseline=None):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        log_path = root / "log.jsonl"
        baseline_path = root / "baseline.json"
        log_path.write_text(json.dumps(record) + "\n", encoding="utf-8")
        baseline_path.write_text(json.dumps(baseline or valid_baseline()), encoding="utf-8")
        return log_path, baseline_path

    def test_valid_record_passes(self):
        validate_record(valid_record(), require_head_sha=False)
        log_path, baseline_path = self.write_case(valid_record())
        report = evaluate(log_path, baseline_path, require_head_sha=False)
        self.assertEqual(report["status"], "pass")
        self.assertEqual(report["projectedStateSha256"], STATE_HASH)

    def test_missing_seed_fails(self):
        record = valid_record()
        del record["seed"]
        with self.assertRaises(GateError):
            validate_record(record, require_head_sha=False)

    def test_wrong_seed_fails(self):
        with self.assertRaises(GateError):
            validate_record(valid_record(seed=1), require_head_sha=False)

    def test_missing_git_sha_fails(self):
        record = valid_record()
        del record["gitSha"]
        with self.assertRaises(GateError):
            validate_record(record, require_head_sha=False)

    def test_invalid_metric_fails(self):
        record = valid_record()
        record["metrics"]["replayMsMedian"] = float("nan")
        with self.assertRaises(GateError):
            validate_record(record, require_head_sha=False)

    def test_zero_work_fails(self):
        record = valid_record()
        record["metrics"]["workUnits"] = 0
        with self.assertRaises(GateError):
            validate_record(record, require_head_sha=False)

    def test_error_count_fails(self):
        record = valid_record()
        record["metrics"]["errorCount"] = 1
        with self.assertRaises(GateError):
            validate_record(record, require_head_sha=False)

    def test_baseline_hash_mismatch_fails(self):
        log_path, baseline_path = self.write_case(valid_record())
        baseline = valid_baseline()
        baseline["projectedStateSha256"] = "c" * 64
        baseline_path.write_text(json.dumps(baseline), encoding="utf-8")
        with self.assertRaises(GateError):
            evaluate(log_path, baseline_path, require_head_sha=False)


if __name__ == "__main__":
    unittest.main()
