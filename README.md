# Codex App Workflow

[中文说明](./README_CN.md)

Worktree-first coding workflow for Codex App users.

This project adapts ideas from multi-agent orchestrators such as `agent-orchestrator` to the practical constraint that Codex App is not a stable programmable runtime. Instead of trying to control the app directly, it gives you a disciplined human-in-the-loop workflow:

1. one Codex App session acts as planner / reviewer
2. each implementation task gets its own git worktree and branch
3. each worktree gets a generated prompt for a dedicated Codex App session
4. review, verification, and merge happen back in the main repo

It also borrows execution discipline from `dacheng-gao/ai`:

- explicit roles: planner / implementer / reviewer / verifier / reporter
- fixed engineering flow: `research -> plan -> implement -> review -> verify -> report`
- delivery must include evidence, not just claims

## v0.2 features

- task queue stored in repo-local metadata
- one branch + one worktree per task
- generated task prompts for Codex App
- planner and reviewer prompt templates
- task state flow: `planned -> spawned -> review -> verified -> complete -> merged`
- `block` / `resume` support
- dependency checks before `spawn` and `merge`
- `verify` command for build / test / lint
- review and handoff bundle generation
- merge helper with optional worktree cleanup

## Requirements

- Git
- Python 3.8+
- Codex App

Optional:

- PowerShell on Windows via `workflow.ps1`
- POSIX shell on macOS/Linux via `workflow.sh`

## Quick start

### 1. Initialize in any git repo

```powershell
.\workflow.ps1 init --repo-path D:\repo
```

### 2. Configure verification commands

```powershell
.\workflow.ps1 config-ci --repo-path D:\repo --build "npm run build" --test "npm test" --lint "npm run lint"
```

### 3. Create tasks

```powershell
.\workflow.ps1 new-task --repo-path D:\repo --id auth --title "Auth module" --goal "Implement login and token refresh"
.\workflow.ps1 new-task --repo-path D:\repo --id api-user --title "User API" --goal "Add profile endpoint" --depends-on auth
```

### 4. Spawn worktrees

```powershell
.\workflow.ps1 spawn --repo-path D:\repo --id auth
```

Open the generated worktree in a dedicated Codex App window and paste the generated prompt from:

```text
.codex-workflow/prompts/auth.md
```

### 5. Review and verify

```powershell
.\workflow.ps1 review --repo-path D:\repo --id auth
.\workflow.ps1 verify --repo-path D:\repo --id auth
.\workflow.ps1 complete --repo-path D:\repo --id auth
```

### 6. Merge

```powershell
.\workflow.ps1 merge --repo-path D:\repo --id auth
```

## Command reference

```text
init
config-ci
new-task
spawn
status
queue
review
verify
handoff
block
resume
complete
merge
```

## Directory layout

```text
.codex-workflow/
  workflow.json
  PLANNER.md
  REVIEWER.md
  tasks/
  prompts/
  reviews/
  handoffs/
  verifications/
  runtime/
    worktrees/
```

## Core operating model

### Planner session

Use one Codex App session in the main repository to:

- normalize product requests
- split tasks
- define acceptance criteria
- define merge order

Use `.codex-workflow/PLANNER.md` as the session prompt.

### Worker sessions

For each task:

1. create the task
2. spawn the task worktree
3. open that worktree in a separate Codex App session/window
4. paste `.codex-workflow/prompts/<task>.md`

### Review session

Back in the main repository:

1. run `review`
2. inspect `.codex-workflow/reviews/<task>.md`
3. run `verify`
4. mark `complete`
5. merge

Use `.codex-workflow/REVIEWER.md` as the review session prompt.

## Suggested task boundaries

Split by ownership boundary, not by random file sets:

- `auth`
- `api-user`
- `ui-profile`
- `test-auth`
- `infra-ci`

Avoid parallel tasks that all modify the same shared contract unless you intentionally create a base task first.

## Role model

- `planner`: normalize request, define scope, split tasks, set merge order
- `implementer`: execute one task inside one worktree
- `reviewer`: check scope, correctness, regressions, test gaps
- `verifier`: run build/lint/test and summarize evidence
- `reporter`: produce the final concise delivery summary

In Codex App, these are usually separate sessions rather than programmatic sub-agents.

## Limitations

- this does not remote-control Codex App
- work dispatch is human-in-the-loop
- task planning is explicit metadata, not autonomous scheduling

That is intentional. It keeps the workflow stable and reusable today.
