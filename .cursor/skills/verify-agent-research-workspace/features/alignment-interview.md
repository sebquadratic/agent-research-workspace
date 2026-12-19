# Alignment interview

An existing-project start inspects a local Git repository, opens a sequential alignment interview, and stores the user's first answer.

## Sub-features

- `inspect-repo` returns tracked Markdown evidence and omits credential files.
- `existing-project` creates a project whose first open question is the alignment interview.
- `answer-segment` records the answer and removes that question from the open inbox.

## How to get to it (user POV)

- Choose **New project**, then **Existing project**.
- Enter a local Git root, inspect it, create the project, and answer **Your input**.

## Driving it with verify.py

Preconditions:

- The fixture repository lives under the verification work directory parent of `NORTHSTAR_WORKSPACE_ROOT`.
- The fixture contains `README.md` and a `.env` sentinel.

- **Inspect.** `POST /api/v1/repositories/inspect` with the fixture path returns documents and a fingerprint. The response body does not contain the `.env` sentinel.
- **Create.** `POST /api/v1/projects` with `mode: existing` returns 201.
- **Read inbox.** `GET /api/v1/projects/{projectId}/inbox?status=open` returns at least one question.
- **Answer.** `POST .../inbox/{questionId}/answers` with the current `expectedEtag` returns 200.
- **Confirm.** The answered question is absent from the open inbox.

## Gotchas

- Inspection rejects repositories outside the workspace parent.
- `.env` is tracked in the fixture on purpose. The inspector must still skip it.
