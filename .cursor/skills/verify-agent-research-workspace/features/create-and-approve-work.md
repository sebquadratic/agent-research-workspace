# Create and approve work

A local user creates a project, adds proposed work, and approves that work into Ready. Approval does not start a worker.

## Sub-features

- `project-create` persists a new named project.
- `work-propose` stores a proposed work item.
- `work-approve` moves that item to Ready and leaves it unstarted.

## How to get to it (user POV)

- Open the loopback UI, choose **New project**, then **New project**, and submit a name and goal.
- Choose **Add outcome or step**, then approve the card on the task board.

## Driving it with verify.py

Preconditions:

- `verify.py run` has launched an isolated prototype.
- The built UI is present.

- **Create project.** `POST /api/v1/projects` with `{"name":"Verify project","goal":"Prove the local workspace end to end."}` returns 201 and a `projectId`.
- **Add work.** `POST /api/v1/projects/{projectId}/work` with a research title returns 201 and `status: proposed`.
- **Approve work.** `POST /api/v1/projects/{projectId}/work/{workId}/approval` with `decision: approve` and the current revision returns `status: ready`.
- **Confirm persistence.** `GET /api/v1/projects/{projectId}` still shows that work item as `ready`.
- **Confirm workspace.** `$NORTHSTAR_WORKSPACE_ROOT/{projectId}` exists.

## Gotchas

- Approval uses `expectedRevision`. A stale revision conflicts.
- The seeded `project.northstar` is a different project from the one this journey creates.
