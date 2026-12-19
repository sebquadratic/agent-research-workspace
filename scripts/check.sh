#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
python3 -m ruff check harness alignment contracts ui/prototype experiments scripts .cursor/skills/verify-agent-research-workspace/scripts
python3 scripts/check_complexity.py
python3 -m mypy
python3 -m pyright
python3 scripts/check_repo_policy.py
python3 -m unittest discover -s contracts/tests -v
python3 -m unittest discover -s alignment/tests -v
python3 -m unittest discover -s ui/prototype/tests -v
python3 -m unittest discover -s harness/tests -v
python3 -m unittest discover -s experiments/tests -v
python3 -m unittest discover -s scripts/tests -v
python3 .cursor/skills/verify-agent-research-workspace/scripts/verify.py run
python3 experiments/run_experiment.py --log /tmp/experiment-log.jsonl
python3 experiments/benchmark_gate.py --log /tmp/experiment-log.jsonl
