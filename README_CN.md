# Codex App Workflow

[English](./README.md)

面向 Codex App 用户的 `git worktree` 编码工作流。

这个项目借鉴了 `agent-orchestrator` 的编排思路，但不试图去程序化控制 Codex App 本体。现实约束是：Codex App 适合人工主控，不适合作为稳定的自动化 runtime。所以这里采用的是“人参与调度”的工程化流程：

1. 主仓库里的一个 Codex App 会话充当 `planner / reviewer`
2. 每个实现任务都有自己独立的 `git worktree + branch`
3. 每个 worktree 自动生成一个适合粘贴进 Codex App 的任务提示词
4. review、verify、merge 回到主仓库执行

同时也借鉴了 `dacheng-gao/ai` 的工程方法：

- 明确角色：`planner / implementer / reviewer / verifier / reporter`
- 固定执行节奏：`research -> plan -> implement -> review -> verify -> report`
- 交付必须带证据，而不是只有结论

## v0.2 功能

- repo 内任务队列元数据
- 每个任务独立 branch + worktree
- 自动生成 Codex App 任务 prompt
- planner / reviewer 模板
- 任务状态流转：`planned -> spawned -> review -> verified -> complete -> merged`
- `block / resume`
- `spawn` 和 `merge` 前做依赖检查
- `verify` 跑 build / test / lint
- 自动生成 review / handoff 文档
- merge 后可选清理 worktree

## 环境要求

- Git
- Python 3.8+
- Codex App

可选：

- Windows 使用 `workflow.ps1`
- macOS / Linux 使用 `workflow.sh`

## 快速开始

### 1. 在任意 git 仓库初始化

```powershell
.\workflow.ps1 init --repo-path D:\repo
```

### 2. 配置验证命令

```powershell
.\workflow.ps1 config-ci --repo-path D:\repo --build "npm run build" --test "npm test" --lint "npm run lint"
```

### 3. 创建任务

```powershell
.\workflow.ps1 new-task --repo-path D:\repo --id auth --title "认证模块" --goal "实现登录与 token 刷新"
.\workflow.ps1 new-task --repo-path D:\repo --id api-user --title "用户接口" --goal "增加资料接口" --depends-on auth
```

### 4. 创建 worktree

```powershell
.\workflow.ps1 spawn --repo-path D:\repo --id auth
```

然后把生成出来的 prompt 粘贴到该 worktree 对应的 Codex App 会话里：

```text
.codex-workflow/prompts/auth.md
```

### 5. Review 和 Verify

```powershell
.\workflow.ps1 review --repo-path D:\repo --id auth
.\workflow.ps1 verify --repo-path D:\repo --id auth
.\workflow.ps1 complete --repo-path D:\repo --id auth
```

### 6. Merge

```powershell
.\workflow.ps1 merge --repo-path D:\repo --id auth
```

## 命令列表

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

## 目录结构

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

## 使用模型

### Planner 会话

主仓库中的 Codex App 会话负责：

- 规范化需求
- 拆任务
- 定验收标准
- 排 merge 顺序

建议直接使用 `.codex-workflow/PLANNER.md`。

### Worker 会话

每个任务单独一套 worktree：

1. 创建任务
2. spawn worktree
3. 用独立 Codex App 窗口打开这个 worktree
4. 粘贴 `.codex-workflow/prompts/<task>.md`

### Reviewer 会话

回到主仓库中：

1. 跑 `review`
2. 看 `.codex-workflow/reviews/<task>.md`
3. 跑 `verify`
4. 标记 `complete`
5. 再 merge

建议使用 `.codex-workflow/REVIEWER.md`。

## 建议拆任务方式

按边界拆，不要按“顺手改哪里算哪里”拆：

- `auth`
- `api-user`
- `ui-profile`
- `test-auth`
- `infra-ci`

如果多个任务会同时改共享契约文件，先拆一个基础任务，不要直接并行撞同一份 contract。

## 角色建议

- `planner`：定义目标、范围、任务拆分、merge 顺序
- `implementer`：在单个 worktree 中实现任务
- `reviewer`：检查范围、正确性、回归风险、测试缺口
- `verifier`：执行 build/lint/test 并汇总证据
- `reporter`：产出最终简洁交付说明

在 Codex App 里，这些通常对应多个会话，而不是程序内自动子 agent。

## 限制

- 不会直接控制 Codex App
- 调度是 human-in-the-loop
- 任务编排依赖显式元数据，不是自治调度器

这是刻意保留的约束。它保证这套流程今天就能稳定复用。
