# Northstar verification map

This directory is the maintained source for verifying the local research workspace. Read this index, then drive the matching feature.

## Baseline preconditions

- Install `contracts/requirements-test.txt`.
- Build the React UI with `cd ui/web && npm ci && npm run build`.
- Run `.cursor/skills/verify-agent-research-workspace/scripts/verify.py run` from the repository root.
- Use only the isolated instance started by that script.

## Driving conventions

- Writes send `Origin` for the loopback URL and `X-Local-Prototype: 1`.
- Prefer `/api/v1/...` routes.
- Re-read stored project, work, or inbox state after every mutation.

## Proof and skip reporting

- Record the check id, command or request, and resulting state.
- Report a missing UI build, missing health response, or leaked secret as a failure.
- Do not treat a unit-test pass as a substitute for this harness.

## Features

- [Create and approve work](./create-and-approve-work.md) covers project creation, proposed work, and approval that does not start execution.
- [Alignment interview](./alignment-interview.md) covers repository inspection, secret exclusion, and answering the first alignment question.
- [Loopback and write guards](./loopback-guards.md) covers Host, Origin, and prototype-header rejection.
- [Canonical harness](./canonical-harness.md) covers event-store verification, projection replay, schema secret rejection, and alignment-not-authorization.
