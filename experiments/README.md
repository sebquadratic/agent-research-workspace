# Experiment log

This directory records reproducible research measurements for the canonical harness.

## Files

- `log.jsonl` stores one JSON object per experiment run.
- `baseline.json` stores the accepted metric snapshot the gate compares against.
- `run_experiment.py` executes the canonical replay workload and appends a log record.
- `benchmark_gate.py` rejects incomplete, irreproducible, or regressed runs.
- `tests/test_benchmark_gate.py` proves the gate catches invalid runs.

## Log record schema

Each `log.jsonl` line is an object with these fields:

| Field | Type | Rule |
| --- | --- | --- |
| `schemaVersion` | string | Must be `"1"`. |
| `experimentId` | string | Workload name. The current workload is `canonical-replay`. |
| `runId` | string | Unique id for the run. |
| `recordedAt` | string | UTC timestamp. |
| `gitSha` | string | 40-character commit SHA of `HEAD` when the run started. |
| `gitDirty` | boolean | Whether the worktree had uncommitted changes. |
| `seed` | integer | Fixed RNG seed. The runner uses `20261218`. JSON floats and booleans are rejected. |
| `python` | string | Interpreter version. |
| `workload.projectId` | string | Synthetic project replayed by the run. |
| `workload.replayIterations` | integer | Number of timed replay samples. Must be at least 5. |
| `metrics.errorCount` | integer | Failed replay or verification attempts. Must be 0. JSON floats and booleans are rejected. |
| `metrics.eventsReplayed` | integer | Events read from the verified log. Must be greater than 0. JSON floats and booleans are rejected. |
| `metrics.workUnits` | integer | Replay iterations that completed. Must equal `workload.replayIterations`. JSON floats and booleans are rejected. |
| `metrics.projectedStateSha256` | string | SHA-256 of the canonical projected state. |
| `metrics.replayMsMedian` | number | Median replay duration in milliseconds. Must be finite and greater than 0. |
| `metrics.replayMsMin` | number | Fastest sample. |
| `metrics.replayMsMax` | number | Slowest sample. |
| `baselineId` | string | Baseline snapshot id. |

## Commands

```bash
python3 experiments/run_experiment.py
python3 experiments/benchmark_gate.py
python3 -m unittest discover -s experiments/tests -v
```

The gate requires a fixed seed, a logged git SHA, valid metrics, completed work, and a projected-state hash that matches `baseline.json`. Timing is recorded for later hill-climbing. The gate does not treat a noisy duration change as a pass or fail by itself.
