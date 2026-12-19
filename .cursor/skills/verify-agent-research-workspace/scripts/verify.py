#!/usr/bin/env python3
"""Drive the local Northstar prototype and canonical harness end to end."""

from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_EVIDENCE_ROOT = Path(tempfile.gettempdir()) / "northstar-verify-evidence"
WRITE_HEADERS = {"X-Local-Prototype": "1", "Content-Type": "application/json", "Accept": "application/json"}


class CheckFailure(Exception):
    """A verification assertion failed."""


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def request(
    base_url: str,
    path: str,
    *,
    method: str = "GET",
    payload: dict[str, Any] | None = None,
    headers: dict[str, str] | None = None,
    timeout: float = 5.0,
) -> tuple[int, Any, dict[str, str]]:
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req_headers = {"Accept": "application/json", **(headers or {})}
    if payload is not None:
        req_headers.setdefault("Content-Type", "application/json")
    req = urllib.request.Request(f"{base_url}{path}", data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as response:
            body = response.read().decode("utf-8")
            parsed: Any = json.loads(body) if body else None
            return response.status, parsed, dict(response.headers)
    except urllib.error.HTTPError as error:
        body = error.read().decode("utf-8")
        parsed = json.loads(body) if body else None
        return error.code, parsed, dict(error.headers)


def expect(condition: bool, message: str) -> None:
    if not condition:
        raise CheckFailure(message)


class VerificationRun:
    def __init__(self, evidence_dir: Path):
        self.evidence_dir = evidence_dir
        self.work_dir = Path(tempfile.mkdtemp(prefix="northstar-verify-"))
        self.state_home = self.work_dir / "state"
        self.workspace_root = self.work_dir / "AI-Projects"
        self.database_path = self.state_home / "canonical.sqlite3"
        self.port = free_port()
        self.base_url = f"http://127.0.0.1:{self.port}"
        self.process: subprocess.Popen[str] | None = None
        self.results: list[dict[str, Any]] = []

    def record(self, check_id: str, status: str, detail: str, evidence: dict[str, Any] | None = None) -> None:
        self.results.append({
            "id": check_id,
            "status": status,
            "detail": detail,
            "evidence": evidence or {},
        })

    def launch(self) -> None:
        self.state_home.mkdir(parents=True, exist_ok=True)
        self.workspace_root.mkdir(parents=True, exist_ok=True)
        env = os.environ.copy()
        env["XDG_STATE_HOME"] = str(self.state_home)
        env["NORTHSTAR_WORKSPACE_ROOT"] = str(self.workspace_root)
        env["NORTHSTAR_DATABASE_PATH"] = str(self.database_path)
        env["PYTHONUNBUFFERED"] = "1"
        log_path = self.evidence_dir / "server.log"
        log_file = log_path.open("w", encoding="utf-8")
        self.process = subprocess.Popen(
            [sys.executable, "-m", "ui.prototype.server", "--port", str(self.port)],
            cwd=REPO_ROOT,
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            text=True,
        )
        deadline = time.time() + 15
        last_error = "server did not become ready"
        while time.time() < deadline:
            if self.process.poll() is not None:
                raise CheckFailure(f"prototype server exited early with {self.process.returncode}")
            try:
                status, body, _ = request(self.base_url, "/api/v1/health")
                if status == 200 and isinstance(body, dict) and body.get("status") == "ok":
                    return
                last_error = f"health returned {status} {body}"
            except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
                last_error = str(exc)
            time.sleep(0.1)
        raise CheckFailure(last_error)

    def doctor(self) -> dict[str, Any]:
        expect(self.process is not None and self.process.poll() is None, "prototype process is not running")
        status, body, _ = request(self.base_url, "/api/v1/health")
        expect(status == 200, f"health status {status}")
        expect(isinstance(body, dict) and body.get("status") == "ok", f"health body {body}")
        expect(self.database_path.is_file(), "canonical sqlite file was not created")
        host_status, host_body, _ = request(
            self.base_url, "/api/v1/health", headers={"Host": "example.invalid"},
        )
        expect(host_status == 403, f"non-loopback Host was not rejected: {host_status} {host_body}")
        report = {
            "url": self.base_url,
            "pid": None if self.process is None else self.process.pid,
            "database": str(self.database_path),
            "workspaceRoot": str(self.workspace_root),
            "health": body,
        }
        (self.evidence_dir / "doctor.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report

    def check_seeded_project(self) -> None:
        status, body, _ = request(self.base_url, "/api/v1/projects")
        expect(status == 200, f"project list status {status}")
        ids = {item["projectId"] for item in body["items"]}
        expect("project.northstar" in ids, f"seeded project missing: {ids}")
        status, summary, _ = request(self.base_url, "/api/v1/projects/project.northstar")
        expect(status == 200, f"seeded project read status {status}")
        expect(summary["project"]["name"] == "Northstar research", "seeded project name mismatch")
        expect(len(summary["workItems"]) >= 1, "seeded project has no work items")
        self.record("seeded-project", "pass", "seeded Northstar project is readable", {
            "projectId": "project.northstar",
            "workCount": len(summary["workItems"]),
        })

    def check_create_and_approve_work(self) -> None:
        write_headers = {**WRITE_HEADERS, "Origin": self.base_url}
        status, created, _ = request(
            self.base_url, "/api/v1/projects", method="POST",
            payload={"name": "Verify project", "goal": "Prove the local workspace end to end."},
            headers=write_headers,
        )
        expect(status == 201, f"create project status {status} {created}")
        project_id = created["project"]["projectId"]
        status, work, _ = request(
            self.base_url, f"/api/v1/projects/{project_id}/work", method="POST",
            payload={
                "title": "Verify approval gate",
                "objective": "Approval must move proposed work to ready without starting it.",
                "workType": "research",
            },
            headers=write_headers,
        )
        expect(status == 201, f"create work status {status} {work}")
        work_id = work["workItem"]["workId"]
        expect(work["workItem"]["status"] == "proposed", "new work was not proposed")
        status, approved, _ = request(
            self.base_url, f"/api/v1/projects/{project_id}/work/{work_id}/approval", method="POST",
            payload={"decision": "approve", "expectedRevision": work["workItem"]["revision"]},
            headers=write_headers,
        )
        expect(status == 200, f"approve work status {status} {approved}")
        expect(approved["workItem"]["status"] == "ready", f"approved work status {approved}")
        status, summary, _ = request(self.base_url, f"/api/v1/projects/{project_id}")
        stored = next(item for item in summary["workItems"] if item["workId"] == work_id)
        expect(stored["status"] == "ready", "approved work did not persist as ready")
        workspace_dir = self.workspace_root / project_id
        expect(workspace_dir.is_dir(), "project workspace directory was not created")
        self.record("create-and-approve-work", "pass", "created project, proposed work, approved to ready", {
            "projectId": project_id,
            "workId": work_id,
            "status": stored["status"],
        })

    def check_write_guards(self) -> None:
        status, body, _ = request(
            self.base_url, "/api/v1/projects", method="POST",
            payload={"name": "No header", "goal": "Must fail."},
            headers={"Origin": self.base_url, "Content-Type": "application/json"},
        )
        expect(status == 403, f"missing prototype header was not rejected: {status} {body}")
        status, body, _ = request(
            self.base_url, "/api/v1/projects", method="POST",
            payload={"name": "Cross origin", "goal": "Must fail."},
            headers={**WRITE_HEADERS, "Origin": "http://evil.example"},
        )
        expect(status == 403, f"cross-origin write was not rejected: {status} {body}")
        self.record("write-guards", "pass", "writes without the prototype header or with a foreign Origin fail closed")

    def check_alignment_interview(self) -> None:
        repo = self.work_dir / "fixture-repo"
        repo.mkdir()
        subprocess.run(["git", "init", str(repo)], check=True, capture_output=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.email", "verify@example.invalid"], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "user.name", "Verify"], check=True)
        (repo / "README.md").write_text("# Fixture\n\nTracked research notes.\n", encoding="utf-8")
        (repo / ".env").write_text("API_KEY=verify-secret-sentinel\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(repo), "add", "README.md", ".env"], check=True)
        subprocess.run(["git", "-C", str(repo), "commit", "-m", "fixture"], check=True, capture_output=True)
        write_headers = {**WRITE_HEADERS, "Origin": self.base_url}
        status, inspected, _ = request(
            self.base_url, "/api/v1/repositories/inspect", method="POST",
            payload={"repositoryPath": str(repo)}, headers=write_headers,
        )
        expect(status == 200, f"inspect status {status} {inspected}")
        report_text = json.dumps(inspected)
        expect("verify-secret-sentinel" not in report_text, "repository inspection leaked .env contents")
        status, created, _ = request(
            self.base_url, "/api/v1/projects", method="POST",
            payload={
                "mode": "existing",
                "name": "Fixture alignment",
                "goal": "Capture the repository hypothesis.",
                "repositoryPath": str(repo),
                "inspectionFingerprint": inspected["report"]["fingerprint"],
            },
            headers=write_headers,
        )
        expect(status == 201, f"existing project status {status} {created}")
        project_id = created["project"]["projectId"]
        status, inbox, _ = request(self.base_url, f"/api/v1/projects/{project_id}/inbox?status=open")
        expect(status == 200 and inbox["questions"], f"alignment inbox empty: {inbox}")
        question_id = inbox["questions"][0]["questionId"]
        status, detail, _ = request(self.base_url, f"/api/v1/projects/{project_id}/inbox/{question_id}")
        expect(status == 200, f"question detail status {status}")
        status, answered, _ = request(
            self.base_url, f"/api/v1/projects/{project_id}/inbox/{question_id}/answers", method="POST",
            payload={"expectedEtag": detail["etag"], "text": "Keep the repository hypothesis for now."},
            headers=write_headers,
        )
        expect(status == 200, f"answer status {status} {answered}")
        status, remaining, _ = request(self.base_url, f"/api/v1/projects/{project_id}/inbox?status=open")
        expect(status == 200, f"inbox reread status {status}")
        remaining_ids = {item["questionId"] for item in remaining["questions"]}
        expect(question_id not in remaining_ids, "answered alignment question remained open")
        self.record("alignment-interview", "pass", "inspected a fixture repo and answered the first alignment question", {
            "projectId": project_id,
            "answeredQuestionId": question_id,
            "remainingOpen": len(remaining["questions"]),
        })

    def check_canonical_store(self) -> None:
        sys.path.insert(0, str(REPO_ROOT))
        from harness.event_store import SQLiteEventStore
        from harness.projection import Projector
        from harness.testing import seed_synthetic_project

        db_path = self.work_dir / "canonical-check.sqlite3"
        store = SQLiteEventStore(db_path)
        seed_synthetic_project(store, project_id="project.verify", work_id="work.verify")
        expect(store.verify("project.verify"), "canonical hash chain failed verification")
        state = Projector(store).replay("project.verify")
        expect(state["project"]["projectId"] == "project.verify", "projector lost the seeded project")
        expect("work.verify" in state["workItems"], "projector lost the seeded work item")
        self.record("canonical-store", "pass", "seeded canonical project verifies and replays", {
            "eventCount": len(store.verified_events("project.verify")),
        })

    def check_alignment_not_authorization(self) -> None:
        sys.path.insert(0, str(REPO_ROOT))
        from alignment.conformance import ConformanceEngine

        result = ConformanceEngine().evaluate(
            memories=[],
            user_id="user.synthetic",
            project_id="project.verify",
            work_id="work.verify",
            action={"topicId": "autonomy", "valueId": "external-write"},
            at="2026-11-07T12:00:00Z",
        )
        expect(result["authorizationStatus"] == "not_checked", "alignment evaluation claimed authorization")
        expect(result["alignmentStatus"] == "unknown", f"empty memory status {result['alignmentStatus']}")
        self.record("alignment-not-authorization", "pass", "alignment evaluation never grants authorization", result)

    def check_schema_rejects_secret_fields(self) -> None:
        sys.path.insert(0, str(REPO_ROOT))
        from jsonschema import Draft202012Validator

        schema = json.loads((REPO_ROOT / "contracts" / "v0.1" / "schema.json").read_text(encoding="utf-8"))
        validator = Draft202012Validator(schema)
        record = {
            "recordType": "project",
            "schemaVersion": "0.1",
            "projectId": "project.alpha",
            "revision": 1,
            "name": "Synthetic research project",
            "status": "active",
            "charter": {
                "revision": 1,
                "goals": ["Compare public evidence"],
                "nonGoals": ["No external side effects"],
                "acceptanceCriteria": ["Cite every material claim"],
            },
            "createdBy": {"actorType": "human", "actorId": "user.owner", "role": "user"},
            "createdAt": "2026-04-16T12:00:00Z",
            "updatedAt": "2026-04-16T12:00:00Z",
            "apiKey": "should-not-validate",
        }
        errors = list(validator.iter_errors(record))
        expect(bool(errors), "schema accepted an unknown apiKey field")
        self.record("schema-secret-fields", "pass", "canonical project schema rejects unknown credential fields")

    def check_built_ui(self) -> None:
        index = REPO_ROOT / "ui" / "prototype" / "build" / "index.html"
        expect(index.is_file(), "built UI is missing; run `cd ui/web && npm ci && npm run build`")
        req = urllib.request.Request(f"{self.base_url}/", headers={"Accept": "text/html"})
        with urllib.request.urlopen(req, timeout=5) as response:
            html = response.read().decode("utf-8")
            expect(response.status == 200, f"UI status {response.status}")
        expect("Northstar" in html, "built UI HTML did not include the Northstar app identity")
        self.record("built-ui", "pass", "loopback server served the built React UI", {"bytes": len(html)})

    def drive(self) -> None:
        checks = [
            self.check_seeded_project,
            self.check_create_and_approve_work,
            self.check_write_guards,
            self.check_alignment_interview,
            self.check_canonical_store,
            self.check_alignment_not_authorization,
            self.check_schema_rejects_secret_fields,
            self.check_built_ui,
        ]
        for check in checks:
            try:
                check()
            except Exception as exc:
                self.record(check.__name__, "fail", str(exc))

    def cleanup(self) -> None:
        if self.process is not None and self.process.poll() is None:
            self.process.send_signal(signal.SIGTERM)
            try:
                self.process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=5)
        if self.work_dir.exists():
            for path in sorted(self.work_dir.rglob("*"), reverse=True):
                if path.is_file() or path.is_symlink():
                    path.unlink()
                elif path.is_dir():
                    path.rmdir()
            self.work_dir.rmdir()

    def write_report(self) -> int:
        failed = [item for item in self.results if item["status"] != "pass"]
        report = {
            "status": "fail" if failed else "pass",
            "passed": sum(1 for item in self.results if item["status"] == "pass"),
            "failed": len(failed),
            "checks": self.results,
            "evidenceDir": str(self.evidence_dir),
        }
        (self.evidence_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(report, indent=2))
        return 1 if failed else 0


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("run", "doctor"), nargs="?", default="run")
    parser.add_argument("--evidence-dir", type=Path, default=None)
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    evidence_dir = args.evidence_dir or (DEFAULT_EVIDENCE_ROOT / time.strftime("%Y%m%dT%H%M%SZ", time.gmtime()))
    evidence_dir.mkdir(parents=True, exist_ok=True)
    run = VerificationRun(evidence_dir)
    try:
        run.launch()
        doctor = run.doctor()
        run.record("doctor", "pass", "prototype is healthy on loopback", doctor)
        if args.command == "doctor":
            return run.write_report()
        run.drive()
        return run.write_report()
    except Exception as exc:
        run.record("launch", "fail", str(exc))
        return run.write_report()
    finally:
        run.cleanup()
        expect_evidence = evidence_dir / "report.json"
        if not expect_evidence.is_file():
            print(f"cleanup removed evidence at {expect_evidence}", file=sys.stderr)
            return 1


if __name__ == "__main__":
    sys.exit(main())
