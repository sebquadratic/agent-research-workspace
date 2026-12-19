#!/usr/bin/env python3
"""Encode documented workspace rules as executable checks."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def fail(message: str) -> None:
    raise SystemExit(message)


def check_loopback_bind() -> None:
    source = (REPO_ROOT / "ui" / "prototype" / "local_server.py").read_text(encoding="utf-8")
    if 'LoopbackHTTPServer(("127.0.0.1", port), handler)' not in source:
        fail("local server no longer hard-binds to 127.0.0.1")
    if "0.0.0.0" in source:
        fail("local server source mentions 0.0.0.0")


def check_alignment_never_authorizes() -> None:
    sys.path.insert(0, str(REPO_ROOT))
    from alignment.conformance import ConformanceEngine

    result = ConformanceEngine().evaluate(
        memories=[],
        user_id="user.synthetic",
        project_id="project.policy",
        work_id="work.policy",
        action={"topicId": "autonomy", "valueId": "external-write"},
        at="2026-11-07T12:00:00Z",
    )
    if result.get("authorizationStatus") != "not_checked":
        fail("alignment evaluation must keep authorizationStatus=not_checked")


def check_schema_closed_objects() -> None:
    for relative in ("contracts/v0.1/schema.json", "contracts/v0.2/schema.json"):
        schema = json.loads((REPO_ROOT / relative).read_text(encoding="utf-8"))
        defs = schema.get("$defs", {})
        open_objects = [
            name for name, definition in defs.items()
            if isinstance(definition, dict)
            and definition.get("type") == "object"
            and definition.get("additionalProperties") is not False
        ]
        if open_objects:
            fail(f"{relative} has open object definitions: {open_objects}")


def main() -> int:
    check_loopback_bind()
    check_alignment_never_authorizes()
    check_schema_closed_objects()
    print(json.dumps({"status": "pass", "checks": [
        "loopback-bind",
        "alignment-never-authorizes",
        "schema-closed-objects",
    ]}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
