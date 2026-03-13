from __future__ import annotations

import argparse
import json
import os
import subprocess
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


VALID_STATUSES = {
    "planned",
    "spawned",
    "review",
    "verified",
    "blocked",
    "complete",
    "merged",
}


def iso_now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat()


def run_git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        check=check,
        capture_output=True,
        text=True,
    )


def run_shell(command: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        command,
        shell=True,
        cwd=str(cwd),
        capture_output=True,
        text=True,
    )


def resolve_repo(path: str | None) -> Path:
    repo = Path(path or os.getcwd()).resolve()
    if not (repo / ".git").exists():
        raise SystemExit(f"Not a git repository: {repo}")
    return repo


def workflow_root(repo: Path) -> Path:
    return repo / ".codex-workflow"


def workflow_config_path(repo: Path) -> Path:
    return workflow_root(repo) / "workflow.json"


def ensure_workflow(repo: Path) -> None:
    if not workflow_config_path(repo).exists():
        raise SystemExit(f"Workflow not initialized in {repo}")


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def save_json(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_lines(path: Path, lines: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def load_config(repo: Path) -> dict[str, Any]:
    ensure_workflow(repo)
    return load_json(workflow_config_path(repo))


def save_config(repo: Path, config: dict[str, Any]) -> None:
    save_json(workflow_config_path(repo), config)


def task_dir(repo: Path) -> Path:
    return workflow_root(repo) / "tasks"


def prompt_dir(repo: Path) -> Path:
    return workflow_root(repo) / "prompts"


def review_dir(repo: Path) -> Path:
    return workflow_root(repo) / "reviews"


def handoff_dir(repo: Path) -> Path:
    return workflow_root(repo) / "handoffs"


def verification_dir(repo: Path) -> Path:
    return workflow_root(repo) / "verifications"


def task_path(repo: Path, task_id: str) -> Path:
    return task_dir(repo) / f"{task_id}.json"


def prompt_path(repo: Path, task_id: str) -> Path:
    return prompt_dir(repo) / f"{task_id}.md"


def review_path(repo: Path, task_id: str) -> Path:
    return review_dir(repo) / f"{task_id}.md"


def handoff_path(repo: Path, task_id: str) -> Path:
    return handoff_dir(repo) / f"{task_id}.md"


def verification_path(repo: Path, task_id: str) -> Path:
    return verification_dir(repo) / f"{task_id}.md"


def load_task(repo: Path, task_id: str) -> dict[str, Any]:
    path = task_path(repo, task_id)
    if not path.exists():
        raise SystemExit(f"Task not found: {task_id}")
    task = load_json(path)
    changed = normalize_task(repo, task)
    if changed:
        save_task(repo, task)
    return task


def save_task(repo: Path, task: dict[str, Any]) -> None:
    task["updatedAt"] = iso_now()
    save_json(task_path(repo, task["id"]), task)


def list_tasks(repo: Path) -> list[dict[str, Any]]:
    if not task_dir(repo).exists():
        return []
    tasks: list[dict[str, Any]] = []
    for path in sorted(task_dir(repo).glob("*.json")):
        task = load_json(path)
        changed = normalize_task(repo, task)
        if changed:
            save_task(repo, task)
        tasks.append(task)
    return tasks


def normalize_task(repo: Path, task: dict[str, Any]) -> bool:
    changed = False
    task_id = task["id"]
    defaults = {
        "promptPath": str(prompt_path(repo, task_id)),
        "reviewPath": str(review_path(repo, task_id)),
        "handoffPath": str(handoff_path(repo, task_id)),
        "verificationPath": str(verification_path(repo, task_id)),
        "blockedReason": "",
        "lastActiveStatus": task.get("status", "planned"),
        "verification": {},
    }
    for key, value in defaults.items():
        if key not in task:
            task[key] = value
            changed = True
    return changed


def current_branch(repo: Path) -> str:
    return run_git(repo, "branch", "--show-current").stdout.strip() or "main"


def init_workflow(repo: Path, base_branch: str | None, branch_prefix: str | None) -> None:
    root = workflow_root(repo)
    for directory in [
        root,
        task_dir(repo),
        prompt_dir(repo),
        review_dir(repo),
        handoff_dir(repo),
        verification_dir(repo),
        root / "runtime" / "worktrees",
    ]:
        directory.mkdir(parents=True, exist_ok=True)

    config = {
        "version": "0.2.0",
        "projectName": repo.name,
        "repoPath": str(repo),
        "baseBranch": base_branch or current_branch(repo),
        "branchPrefix": branch_prefix or "codex",
        "worktreeRoot": ".codex-workflow/runtime/worktrees",
        "ci": {"build": "", "test": "", "lint": ""},
    }
    save_config(repo, config)

    write_lines(
        workflow_root(repo) / "PLANNER.md",
        [
            "# Planner Session",
            "",
            "You are the planner session for this repository.",
            "",
            "Always produce:",
            "1. goal",
            "2. scope",
            "3. out of scope",
            "4. assumptions",
            "5. task split",
            "6. merge order",
            "",
            "Rules:",
            "- split shared contracts into a base task first",
            "- every task must have acceptance criteria",
            "- planner stays in the main repo",
            "- implementers work in separate worktrees",
        ],
    )

    write_lines(
        workflow_root(repo) / "REVIEWER.md",
        [
            "# Reviewer Session",
            "",
            "You are the reviewer session for this repository.",
            "",
            "Check:",
            "- request coverage",
            "- scope discipline",
            "- correctness",
            "- verification evidence",
            "- residual risks",
            "",
            "Output:",
            "- result",
            "- findings",
            "- evidence",
            "- verification",
            "- merge recommendation",
        ],
    )


def build_task_prompt(task: dict[str, Any], config: dict[str, Any]) -> list[str]:
    lines = [
        f"# Task: {task['title']}",
        "",
        f"You are working inside a dedicated git worktree for task `{task['id']}`.",
        "",
        "## Goal",
        task["goal"],
        "",
        "## Area",
        task["area"],
        "",
        "## Branch",
        task["branch"],
        "",
        "## Base branch",
        config["baseBranch"],
        "",
        "## Dependencies",
    ]
    if task["dependsOn"]:
        lines.extend(f"- {dep}" for dep in task["dependsOn"])
    else:
        lines.append("- No dependencies.")

    lines.extend(["", "## Acceptance criteria"])
    if task["acceptanceCriteria"]:
        lines.extend(f"- {item}" for item in task["acceptanceCriteria"])
    else:
        lines.append("- No acceptance criteria defined yet.")

    lines.extend(
        [
            "",
            "## Execution flow",
            "1. research",
            "2. plan",
            "3. implement",
            "4. self-review",
            "5. verify",
            "6. report",
            "",
            "## Constraints",
            "- Only work on this task's scope.",
            "- Do not refactor unrelated code.",
            "- Record evidence, not just conclusions.",
            "",
            "## Final report format",
            "1. result: success | partial | failed | blocked",
            "2. request coverage",
            "3. changed files",
            "4. evidence (file:line, commands)",
            "5. risks / follow-ups",
            "6. review readiness",
        ]
    )
    return lines


def new_task(
    repo: Path,
    task_id: str,
    title: str,
    goal: str,
    area: str | None,
    acceptance: list[str],
    depends_on: list[str],
) -> None:
    config = load_config(repo)
    if task_path(repo, task_id).exists():
        raise SystemExit(f"Task already exists: {task_id}")

    area = area or task_id
    branch = f"{config['branchPrefix']}/{task_id}"
    worktree = repo / config["worktreeRoot"] / task_id
    task = {
        "id": task_id,
        "title": title,
        "goal": goal,
        "area": area,
        "status": "planned",
        "branch": branch,
        "worktreePath": str(worktree),
        "promptPath": str(prompt_path(repo, task_id)),
        "reviewPath": str(review_path(repo, task_id)),
        "handoffPath": str(handoff_path(repo, task_id)),
        "verificationPath": str(verification_path(repo, task_id)),
        "acceptanceCriteria": acceptance,
        "dependsOn": depends_on,
        "blockedReason": "",
        "lastActiveStatus": "planned",
        "verification": {},
        "createdAt": iso_now(),
        "updatedAt": iso_now(),
    }
    save_task(repo, task)
    write_lines(prompt_path(repo, task_id), build_task_prompt(task, config))


def dependency_states(repo: Path, task: dict[str, Any]) -> tuple[list[str], list[str]]:
    missing: list[str] = []
    not_ready: list[str] = []
    for dep in task.get("dependsOn", []):
        path = task_path(repo, dep)
        if not path.exists():
            missing.append(dep)
            continue
        dep_task = load_json(path)
        if dep_task["status"] != "merged":
            not_ready.append(f"{dep}:{dep_task['status']}")
    return missing, not_ready


def spawn_task(repo: Path, task_id: str) -> None:
    config = load_config(repo)
    task = load_task(repo, task_id)
    missing, not_ready = dependency_states(repo, task)
    if missing or not_ready:
        details = missing + not_ready
        raise SystemExit("Dependencies not ready for spawn: " + ", ".join(details))

    worktree = Path(task["worktreePath"])
    worktree.parent.mkdir(parents=True, exist_ok=True)
    branch_exists = run_git(repo, "rev-parse", "--verify", task["branch"], check=False).returncode == 0

    if not worktree.exists():
        if branch_exists:
            run_git(repo, "worktree", "add", str(worktree), task["branch"])
        else:
            run_git(repo, "worktree", "add", str(worktree), "-b", task["branch"], config["baseBranch"])

    task["status"] = "spawned"
    task["lastActiveStatus"] = "spawned"
    task["blockedReason"] = ""
    save_task(repo, task)


@dataclass
class TaskRow:
    task_id: str
    status: str
    branch: str
    worktree: str
    changes: str
    blocked: str
    deps: str
    ready: str


def collect_rows(repo: Path) -> list[TaskRow]:
    rows: list[TaskRow] = []
    for task in list_tasks(repo):
        worktree_exists = "yes" if Path(task["worktreePath"]).exists() else "no"
        changes = ""
        if worktree_exists == "yes":
            result = run_git(Path(task["worktreePath"]), "status", "--short", check=False)
            changes = str(len(result.stdout.splitlines()))
        _, not_ready = dependency_states(repo, task)
        ready = "yes" if not not_ready else "no"
        rows.append(
            TaskRow(
                task_id=task["id"],
                status=task["status"],
                branch=task["branch"],
                worktree=worktree_exists,
                changes=changes,
                blocked=task.get("blockedReason", ""),
                deps=",".join(task.get("dependsOn", [])),
                ready=ready,
            )
        )
    return rows


def print_table(headers: list[str], rows: list[list[str]]) -> None:
    widths = [len(h) for h in headers]
    for row in rows:
        for i, value in enumerate(row):
            widths[i] = max(widths[i], len(value))
    print("  ".join(headers[i].ljust(widths[i]) for i in range(len(headers))))
    print("  ".join("-" * widths[i] for i in range(len(headers))))
    for row in rows:
        print("  ".join(row[i].ljust(widths[i]) for i in range(len(headers))))


def status(repo: Path) -> None:
    config = load_config(repo)
    print(f"Project: {config['projectName']}")
    print(f"Base branch: {config['baseBranch']}")
    rows = collect_rows(repo)
    if not rows:
        print("No tasks found.")
        return
    print_table(
        ["Id", "Status", "Branch", "Worktree", "Changes", "Ready", "DependsOn", "BlockedReason"],
        [[r.task_id, r.status, r.branch, r.worktree, r.changes, r.ready, r.deps, r.blocked] for r in rows],
    )


def queue(repo: Path) -> None:
    rows = collect_rows(repo)
    if not rows:
        print("No tasks found.")
        return
    sort_order = {
        "blocked": 0,
        "planned": 1,
        "spawned": 2,
        "review": 3,
        "verified": 4,
        "complete": 5,
        "merged": 6,
    }
    rows.sort(key=lambda r: (sort_order.get(r.status, 99), r.task_id))
    print_table(
        ["Id", "Status", "Ready", "DependsOn", "BlockedReason"],
        [[r.task_id, r.status, r.ready, r.deps, r.blocked] for r in rows],
    )


def update_status(repo: Path, task_id: str, status_name: str, reason: str = "") -> None:
    if status_name not in VALID_STATUSES:
        raise SystemExit(f"Invalid status: {status_name}")
    task = load_task(repo, task_id)
    if status_name == "blocked":
        task["lastActiveStatus"] = task["status"]
        task["blockedReason"] = reason
    else:
        task["blockedReason"] = ""
    task["status"] = status_name
    save_task(repo, task)


def resume_task(repo: Path, task_id: str) -> None:
    task = load_task(repo, task_id)
    if task["status"] == "blocked":
        task["status"] = task.get("lastActiveStatus", "spawned")
        task["blockedReason"] = ""
    else:
        task["status"] = "spawned"
    save_task(repo, task)


def configure_ci(repo: Path, build: str | None, test: str | None, lint: str | None) -> None:
    config = load_config(repo)
    if build is not None:
        config["ci"]["build"] = build
    if test is not None:
        config["ci"]["test"] = test
    if lint is not None:
        config["ci"]["lint"] = lint
    save_config(repo, config)


def verify_task(repo: Path, task_id: str) -> None:
    config = load_config(repo)
    task = load_task(repo, task_id)
    worktree = Path(task["worktreePath"])
    if not worktree.exists():
        raise SystemExit(f"Worktree does not exist for task {task_id}")

    results: dict[str, Any] = {}
    lines = [f"# Verification: {task['title']}", "", f"- Task: {task['id']}", f"- Branch: {task['branch']}", ""]
    all_passed = True

    for name in ("build", "test", "lint"):
        command = str(config["ci"].get(name, "")).strip()
        lines.append(f"## {name}")
        if not command:
            results[name] = {"configured": False, "passed": False, "code": None}
            lines.append("Not configured.")
            lines.append("")
            all_passed = False
            continue
        completed = run_shell(command, worktree)
        passed = completed.returncode == 0
        results[name] = {
            "configured": True,
            "passed": passed,
            "code": completed.returncode,
            "command": command,
        }
        if not passed:
            all_passed = False
        lines.append(f"Command: {command}")
        lines.append(f"Exit code: {completed.returncode}")
        stdout = completed.stdout.strip()
        stderr = completed.stderr.strip()
        if stdout:
            lines.append("Stdout:")
            lines.extend(stdout.splitlines())
        if stderr:
            lines.append("Stderr:")
            lines.extend(stderr.splitlines())
        lines.append("")

    task["verification"] = {
        "timestamp": iso_now(),
        "allPassed": all_passed,
        "checks": results,
    }
    task["status"] = "verified" if all_passed else "review"
    save_task(repo, task)
    write_lines(verification_path(repo, task_id), lines)


def review_task(repo: Path, task_id: str) -> None:
    config = load_config(repo)
    task = load_task(repo, task_id)
    worktree = Path(task["worktreePath"])
    if not worktree.exists():
        raise SystemExit(f"Worktree does not exist for task {task_id}")

    range_spec = f"{config['baseBranch']}...{task['branch']}"
    changed_files = run_git(worktree, "diff", "--name-only", range_spec).stdout.splitlines()
    diff_text = run_git(worktree, "diff", range_spec).stdout

    lines = [
        f"# Review: {task['title']}",
        "",
        "## Task",
        f"- Id: {task['id']}",
        f"- Branch: {task['branch']}",
        f"- Base branch: {config['baseBranch']}",
        f"- Worktree: {task['worktreePath']}",
        "",
        "## Goal",
        task["goal"],
        "",
        "## Changed files",
    ]
    if changed_files:
        lines.extend(f"- {item}" for item in changed_files)
    else:
        lines.append("- No changed files.")

    lines.extend(["", "## Checks"])
    verification = task.get("verification", {})
    check_data = verification.get("checks", {})
    for name in ("build", "test", "lint"):
        command = str(config["ci"].get(name, "")).strip()
        if command:
            result = check_data.get(name)
            if result and result.get("configured"):
                status_text = "passed" if result.get("passed") else "failed"
                lines.append(f"- [ ] {name}: {command} ({status_text})")
            else:
                lines.append(f"- [ ] {name}: {command} (not run)")
        else:
            lines.append(f"- [ ] {name}: not configured")

    lines.extend(
        [
            "",
            "## Reviewer notes",
            "- [ ] Request coverage checked",
            "- [ ] Scope is correct",
            "- [ ] No unrelated refactor",
            "- [ ] Acceptance criteria met",
            "- [ ] Verification evidence is present",
            "- [ ] Ready to merge",
            "",
            "## Findings",
            "- None yet.",
            "",
            "## Residual risks",
            "- None recorded yet.",
            "",
            "## Diff",
            "```diff",
            diff_text.rstrip(),
            "```",
        ]
    )

    write_lines(review_path(repo, task_id), lines)
    if task["status"] == "spawned":
        task["status"] = "review"
        save_task(repo, task)


def handoff_task(repo: Path, task_id: str) -> None:
    task = load_task(repo, task_id)
    changed_files: list[str] = []
    worktree = Path(task["worktreePath"])
    if worktree.exists():
        changed_files = run_git(worktree, "status", "--short", check=False).stdout.splitlines()

    lines = [
        f"# Handoff: {task['title']}",
        "",
        f"- Task id: {task['id']}",
        f"- Status: {task['status']}",
        f"- Branch: {task['branch']}",
        f"- Worktree: {task['worktreePath']}",
        f"- Prompt: {task['promptPath']}",
        f"- Review bundle: {task['reviewPath']}",
        f"- Verification: {task['verificationPath']}",
        "",
        "## Goal",
        task["goal"],
        "",
        "## Acceptance criteria",
    ]
    if task["acceptanceCriteria"]:
        lines.extend(f"- {item}" for item in task["acceptanceCriteria"])
    else:
        lines.append("- No acceptance criteria defined.")

    lines.extend(["", "## Current changed files"])
    if changed_files:
        lines.extend(f"- {line}" for line in changed_files)
    else:
        lines.append("- No local changes detected.")

    lines.extend(
        [
            "",
            "## Next operator steps",
            "1. Open the worktree in Codex App if more implementation is needed.",
            "2. Run review and verify before marking complete.",
            "3. Merge only after dependencies are merged and review is clean.",
        ]
    )
    write_lines(handoff_path(repo, task_id), lines)


def merge_task(repo: Path, task_id: str, keep_worktree: bool) -> None:
    config = load_config(repo)
    task = load_task(repo, task_id)
    missing, not_ready = dependency_states(repo, task)
    if missing or not_ready:
        raise SystemExit("Dependencies not ready for merge: " + ", ".join(missing + not_ready))
    if task["status"] not in {"complete", "verified"}:
        raise SystemExit(f"Task {task_id} must be complete or verified before merge. Current status: {task['status']}")

    worktree = Path(task["worktreePath"])
    if worktree.exists():
        dirty = run_git(worktree, "status", "--short", check=False).stdout.strip()
        if dirty:
            raise SystemExit(
                f"Worktree for task {task_id} has uncommitted changes. Commit or clean it before merge."
            )

    current = run_git(repo, "branch", "--show-current").stdout.strip()
    if current != config["baseBranch"]:
        run_git(repo, "checkout", config["baseBranch"])

    run_git(repo, "merge", "--no-ff", task["branch"])

    if worktree.exists() and not keep_worktree:
        run_git(repo, "worktree", "remove", str(worktree))

    run_git(repo, "branch", "-d", task["branch"], check=False)
    task["status"] = "merged"
    save_task(repo, task)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Codex App workflow helper")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init")
    p_init.add_argument("--repo-path", dest="repo_path")
    p_init.add_argument("--base-branch", dest="base_branch")
    p_init.add_argument("--branch-prefix", dest="branch_prefix")

    p_ci = sub.add_parser("config-ci")
    p_ci.add_argument("--repo-path", dest="repo_path")
    p_ci.add_argument("--build")
    p_ci.add_argument("--test")
    p_ci.add_argument("--lint")

    p_new = sub.add_parser("new-task")
    p_new.add_argument("--repo-path", dest="repo_path")
    p_new.add_argument("--id", required=True)
    p_new.add_argument("--title", required=True)
    p_new.add_argument("--goal", required=True)
    p_new.add_argument("--area")
    p_new.add_argument("--acceptance-criteria", nargs="*", default=[])
    p_new.add_argument("--depends-on", nargs="*", default=[])

    p_spawn = sub.add_parser("spawn")
    p_spawn.add_argument("--repo-path", dest="repo_path")
    p_spawn.add_argument("--id", required=True)

    p_status = sub.add_parser("status")
    p_status.add_argument("--repo-path", dest="repo_path")

    p_queue = sub.add_parser("queue")
    p_queue.add_argument("--repo-path", dest="repo_path")

    p_verify = sub.add_parser("verify")
    p_verify.add_argument("--repo-path", dest="repo_path")
    p_verify.add_argument("--id", required=True)

    p_review = sub.add_parser("review")
    p_review.add_argument("--repo-path", dest="repo_path")
    p_review.add_argument("--id", required=True)

    p_handoff = sub.add_parser("handoff")
    p_handoff.add_argument("--repo-path", dest="repo_path")
    p_handoff.add_argument("--id", required=True)

    p_complete = sub.add_parser("complete")
    p_complete.add_argument("--repo-path", dest="repo_path")
    p_complete.add_argument("--id", required=True)

    p_block = sub.add_parser("block")
    p_block.add_argument("--repo-path", dest="repo_path")
    p_block.add_argument("--id", required=True)
    p_block.add_argument("--reason", required=True)

    p_resume = sub.add_parser("resume")
    p_resume.add_argument("--repo-path", dest="repo_path")
    p_resume.add_argument("--id", required=True)

    p_merge = sub.add_parser("merge")
    p_merge.add_argument("--repo-path", dest="repo_path")
    p_merge.add_argument("--id", required=True)
    p_merge.add_argument("--keep-worktree", action="store_true")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()
    repo = resolve_repo(getattr(args, "repo_path", None))

    if args.command == "init":
        init_workflow(repo, args.base_branch, args.branch_prefix)
        print(f"Initialized workflow in {repo}")
    elif args.command == "config-ci":
        configure_ci(repo, args.build, args.test, args.lint)
        print("Updated CI configuration.")
    elif args.command == "new-task":
        new_task(repo, args.id, args.title, args.goal, args.area, args.acceptance_criteria, args.depends_on)
        print(f"Created task {args.id}")
        print(f"Prompt: {prompt_path(repo, args.id)}")
    elif args.command == "spawn":
        spawn_task(repo, args.id)
        task = load_task(repo, args.id)
        print(f"Spawned worktree for {args.id}")
        print(f"Worktree: {task['worktreePath']}")
        print(f"Prompt: {task['promptPath']}")
    elif args.command == "status":
        status(repo)
    elif args.command == "queue":
        queue(repo)
    elif args.command == "verify":
        verify_task(repo, args.id)
        print(f"Verification bundle generated: {verification_path(repo, args.id)}")
    elif args.command == "review":
        review_task(repo, args.id)
        print(f"Review bundle generated: {review_path(repo, args.id)}")
    elif args.command == "handoff":
        handoff_task(repo, args.id)
        print(f"Handoff bundle generated: {handoff_path(repo, args.id)}")
    elif args.command == "complete":
        update_status(repo, args.id, "complete")
        print(f"Marked task {args.id} as complete.")
    elif args.command == "block":
        update_status(repo, args.id, "blocked", args.reason)
        print(f"Blocked task {args.id}.")
    elif args.command == "resume":
        resume_task(repo, args.id)
        print(f"Resumed task {args.id}.")
    elif args.command == "merge":
        merge_task(repo, args.id, args.keep_worktree)
        print(f"Merged task {args.id} into base branch")


if __name__ == "__main__":
    main()
