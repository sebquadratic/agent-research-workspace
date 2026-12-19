---
name: verify-agent-research-workspace
description: Drive the local Northstar prototype and canonical harness the way a user and operator do. Use when verifying project creation, work approval, inbox answers, loopback guards, schema rejection, or alignment checks in agent-research-workspace.
---

# Verify agent-research-workspace

This repo's user-facing surface is the loopback prototype at `ui.prototype.server` plus the canonical Python harness. There is no production auth, model, or tool path.

## Launch

Build the UI once if `ui/prototype/build/index.html` is missing:

```bash
python3 -m pip install -r contracts/requirements-test.txt
cd ui/web && npm ci && npm run build && cd ../..
```

Run the full verifier from the repository root:

```bash
python3 .cursor/skills/verify-agent-research-workspace/scripts/verify.py run
```

The script starts `python3 -m ui.prototype.server` on a free loopback port with isolated `XDG_STATE_HOME`, `NORTHSTAR_DATABASE_PATH`, and `NORTHSTAR_WORKSPACE_ROOT`. Ready means `GET /api/v1/health` returns `{"status":"ok"}` and the canonical SQLite file exists.

Do not drive a server you did not start. Two runs can proceed in parallel because each run binds its own port and data directory.

## Doctor

```bash
python3 .cursor/skills/verify-agent-research-workspace/scripts/verify.py doctor
```

Doctor launches an isolated instance, checks process liveness, health, SQLite creation, and Host rejection, then tears the instance down. Use it when a later drive looks wrong.

## Drive

The `run` command executes every mapped feature in `features/`. HTTP writes need `Origin: <base_url>` and `X-Local-Prototype: 1`.

Read the feature files before driving a single path by hand. A proof that only hits `/api/v1/health` is incomplete.

## Evidence

Each run writes `report.json`, `doctor.json`, and `server.log` under `/tmp/northstar-verify-evidence/<utc-timestamp>/` unless `--evidence-dir` is set. Keep those files after cleanup.

Proof standards:

- Exercise the HTTP and library paths a user or operator actually uses.
- Capture the action and the stored result, not only the status code.
- Confirm side effects: workspace directories, SQLite files, inbox state after an answer.
- Treat a skipped UI build as a failure.

## Cleanup

The verifier stops the process it started and deletes its scratch data directory. It does not kill other Python processes by name. Evidence under the evidence directory stays.

## Helpers

`scripts/verify.py` is executable. `run` is the full harness. `doctor` is the read-only health path. Both print structured JSON with `status`, `passed`, `failed`, and per-check results.
