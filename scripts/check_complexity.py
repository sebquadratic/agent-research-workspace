#!/usr/bin/env python3
"""Fail when first-party McCabe complexity exceeds the recorded baseline."""

from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path

from mccabe import PathGraphingAstVisitor

REPO_ROOT = Path(__file__).resolve().parents[1]
BASELINE_PATH = REPO_ROOT / "complexity-baseline.json"
NEW_CODE_LIMIT = 10
SCAN_ROOTS = (
    REPO_ROOT / "harness",
    REPO_ROOT / "alignment",
    REPO_ROOT / "ui" / "prototype",
    REPO_ROOT / "experiments",
    REPO_ROOT / "scripts",
    REPO_ROOT / ".cursor" / "skills" / "verify-agent-research-workspace" / "scripts",
)
SKIP_PARTS = {"tests", "integration_tests", "__pycache__"}
LINE_PREFIX = re.compile(r"^\d+:\d+:\s+")
IF_GRAPH = re.compile(r"^If \d+$")


def iter_python_files() -> list[Path]:
    files: list[Path] = []
    for root in SCAN_ROOTS:
        if not root.exists():
            continue
        for path in root.rglob("*.py"):
            if any(part in SKIP_PARTS for part in path.parts):
                continue
            files.append(path)
    return sorted(files)


def stable_graph_name(graph_name: str) -> str:
    stripped = LINE_PREFIX.sub("", graph_name)
    if len(stripped) >= 2 and stripped[0] == stripped[-1] == "'":
        stripped = stripped[1:-1]
    if IF_GRAPH.fullmatch(graph_name) or IF_GRAPH.fullmatch(stripped):
        return "If"
    return stripped


def function_complexities(path: Path) -> dict[str, int]:
    tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    visitor = PathGraphingAstVisitor()
    visitor.preorder(tree, visitor)
    relative = path.relative_to(REPO_ROOT).as_posix()
    graphs = sorted(
        visitor.graphs.values(),
        key=lambda graph: (graph.lineno, graph.column, graph.name),
    )
    seen: dict[str, int] = {}
    scores: dict[str, int] = {}
    for graph in graphs:
        name = stable_graph_name(graph.name)
        seen[name] = seen.get(name, 0) + 1
        suffix = "" if seen[name] == 1 else f"#{seen[name]}"
        key = f"{relative}:{name}{suffix}"
        if key in scores:
            raise SystemExit(f"duplicate complexity key {key}")
        scores[key] = graph.complexity()
    return scores


def collect_scores() -> dict[str, int]:
    scores: dict[str, int] = {}
    for path in iter_python_files():
        scores.update(function_complexities(path))
    return scores


def load_baseline() -> dict[str, int]:
    if not BASELINE_PATH.is_file():
        raise SystemExit(f"missing complexity baseline: {BASELINE_PATH}")
    payload = json.loads(BASELINE_PATH.read_text(encoding="utf-8"))
    functions = payload.get("functions")
    if not isinstance(functions, dict):
        raise SystemExit("complexity baseline is missing a functions object")
    return {str(key): int(value) for key, value in functions.items()}


def write_baseline(scores: dict[str, int]) -> None:
    payload = {
        "maxComplexityForNewFunctions": NEW_CODE_LIMIT,
        "functions": dict(sorted(scores.items())),
    }
    BASELINE_PATH.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")


def check(scores: dict[str, int], baseline: dict[str, int]) -> list[str]:
    failures: list[str] = []
    for key, score in sorted(scores.items()):
        allowed = baseline.get(key, NEW_CODE_LIMIT)
        if score > allowed:
            failures.append(f"{key} complexity {score} exceeds allowed {allowed}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write-baseline", action="store_true")
    args = parser.parse_args()
    scores = collect_scores()
    if args.write_baseline:
        write_baseline(scores)
        print(f"wrote {BASELINE_PATH} with {len(scores)} functions")
        return 0
    failures = check(scores, load_baseline())
    report = {
        "status": "fail" if failures else "pass",
        "functions": len(scores),
        "failures": failures,
    }
    print(json.dumps(report, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
