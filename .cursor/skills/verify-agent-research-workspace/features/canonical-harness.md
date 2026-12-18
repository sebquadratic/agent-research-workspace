# Canonical harness

Operators verify that the SQLite event store, projector, contract schema, and alignment evaluator still enforce their documented boundaries.

## Sub-features

- `store-verify` seeds a synthetic project and checks the hash chain.
- `replay` rebuilds project and work state from events.
- `schema-secrets` rejects unknown credential fields.
- `alignment-not-auth` returns `authorizationStatus: not_checked`.

## How to get to it (user POV)

- Run the repository test commands, or run this verifier after changing harness, contracts, or alignment code.

## Driving it with verify.py

Preconditions:

- `jsonschema` is installed.
- The verifier process can import `harness`, `alignment`, and `contracts` from the repository root.

- **Seed and verify.** Create a temporary SQLite store, seed `project.verify`, and require `store.verify(...)`.
- **Replay.** `Projector.replay` returns the seeded project and `work.verify`.
- **Schema.** A v0.1 project record with an extra `apiKey` field fails validation.
- **Alignment.** Evaluating an empty memory list returns `alignmentStatus: unknown` and `authorizationStatus: not_checked`.

## Gotchas

- Alignment consistency is not permission to act.
- A passing replay does not prove adapter or model quality.
