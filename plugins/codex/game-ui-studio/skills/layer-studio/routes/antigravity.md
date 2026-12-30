# Antigravity

所有请求和委派均须注明参考图仅作引导，目标素材须独立生成。不得直接裁取或仅移除参考图背景，去底、分割和紧裁只用于生成素材。回贴执行主流程的 UI Reference Regression 验收。

主会话负责看图（用 `read_file`，必要时传 `ImageOptions: { MediaResolution: "high" }`）、规划、验收与脚本打包。产物写入当前工作区内的独立任务目录（不要写入 `tmp`、`.gemini` 或桌面）。考虑 Google 生图频率限制，默认委派 Codex。用户明确指定 Google 或直接 CLI 时走对应分支。单次请求只选一个通道，记录请求标识和结果文件。

## 选择通道

1. **P1 · Powertools MCP → Codex**：`agy-powertools_external` 可用、已启用、本机 Codex 可用，且能路由到 `codex::*` 时优先使用。若插件不可用、未启用、默认目标非 Codex 且用户锁定了模型覆写（`allowModelOverride: false`），或确认请求未派出，直接转入 P2。
2. **P2 · 直接委派 Codex CLI**：通过 `run_command` 调用本机 `codex exec`。
3. **P3 · Google 原生（`image-generator` 子代理）**：用户明确指定 Google，或 P1/P2 均不可用且用户未锁定 Codex 时使用。
4. **其他可用工具或插件**：按[其他 Agent 与生图来源](other-agents.md)处理。先执行[来源不可用时的规则](../SKILL.md#来源不可用时)，额度耗尽须告知用户并等待其确认，P1、P2、P3 之间同样如此。辅助探测的 Codex 未登录且并非用户的主用或指定来源，或缺生图能力时，共用该账号或能力的 P1 和 P2 均跳过，继续检查 P3 或其他已就绪路线。

不得因超时、丢失回执或 `stillRunning: true` 重复派单：Powertools 先查 `external_list_workers` 的 `activeWorkers` / `recentWorkers`，CLI 先查 `manage_task` 状态和输出文件。

## Powertools 专用（P1）

1. **前置核查与目标确认**：首次委派前先读取 `external-subagent` skill，再通过 `call_mcp_tool` 调用 `agy-powertools_external` 的 `external_list_workers`，依次核对：
   - `enabled: true` 且 `codex.available: true`；
   - `configured.target` 是否为 `codex::*`：若是，调用时**省略 `target` 和 `reasoningEffort`**，自动继承用户 Powertools 设置与覆写锁；
   - 若 `configured.target` 不是 `codex::*`：仅当 `configured.allowModelOverride: true` 时显式传 `target: "codex::default"`（或 `codex.models` 中精确区分大小写的 slug），否则属于目标锁定冲突，**不要把生图指令派发给 Claude/Direct-API，直接转入 P2（直接委派 Codex CLI）**。
2. **调用参数**：调用 `external_worker_run` 时传已创建的绝对任务目录 `cwd`、`permission: "workspace-exec"`（实际受用户设置上限约束）、`role: "Codex Layer ImageGen"`；已知当前对话 ID 时传 `parentConversationId` 便于归属展示；有本地参考图时可通过 `images: ["<绝对路径>"]` 附加给 Codex 视觉参考。
3. **Prompt 硬要求**：在发给 Codex 的 `prompt` 中明确要求：
   - 调用 Codex 内置 `image_gen`（如 Codex 环境中存在 `imagegen` skill 应先读取）；
   - 参考本地图片时在 `image_gen` 中使用 `referenced_image_paths`（严禁与 `num_last_images_to_include` 同时传入）；不要假设支持 `mask`、`seed`、`输出路径` 或 `PSD` 参数；
   - 透明前景/素材表必须设置 `transparent_background: true` 并要求真实 alpha（包括孔洞与有效软边，禁止假棋盘格或纯白底）；
   - 将每次生成的原始 PNG 按约定文件名保存到 `cwd`、完整提示词归档到 `cwd/prompts/`，并在返回前用本地 Python/Pillow 实测输出图片的实际宽高与 alpha extrema 范围。
4. **并行生成与修订续聊**：
   - 多项独立生图可并行启动：各 worker 传 `async: true`（可配 `notifyOnComplete: false`），再调用一次 `external_wait_workers({ members: [{ sessionId, runId }], until: "all", waitMs: 0 })` 合并为单个 `batchId` 等待。
   - 质量修订（每元素默认最多 2 轮）优先传同一 `sessionId` 延续上下文：`external_worker_run({ sessionId, prompt, cwd })`（必须同时带 `prompt` 与绝对 `cwd`）；仅取结果调用 `external_worker_run({ sessionId, waitOnly: true })` 时则**必须省略 `prompt` 与 `cwd`**。
5. **严格遵守异步唤醒规则**：
   - 若返回 `stillRunning: true` 且 `wakeArmed: true`，**立即结束当前轮次**等待 `<SYSTEM_MESSAGE>` 唤醒，唤醒后再调用 `external_worker_run({ sessionId, waitOnly: true })` 或 `external_wait_workers({ batchId })` 收集结果；
   - 若返回 `stillRunning: true` 且 `wakeArmed: false`（`schedule_fallback`，例如 `owner_unverified`），使用 Antigravity 原生 `schedule` 定时器或单次有界 `external_wait_workers` 等待，禁止紧密轮询。

## 直接委派 Codex CLI（P2）

1. **环境检查与沙箱边界**：先检查本机 `codex` 可执行文件及版本、登录态与参数帮助（`codex --version`、`codex login status`、`codex exec --help`）。无可执行文件时检查 P3 和其他已就绪来源。未登录时按主用与备选来源的规则处理。注意 Antigravity 默认终端沙箱无网络且不能访问工作区外路径（如 `~/.codex` 登录态或用户目录 `PATH` 下的 `codex` 可执行文件）；遵循沙箱规则先尝试默认沙箱，如被路径或网络拦截，**仅将单条 `codex` 命令**以 `BypassSandbox: true` 重试（保持 `toolSummary` 一致），不要把建目录、复制文件等准备步骤拼进同一条非沙箱命令。
2. **目录与任务准备（沙箱内完成）**：在当前工作区创建独立任务目录（`<ABS_JOB_DIR>`），将授权参考图复制到其中，用 `write_file` 将完整 UTF-8 指令写入 `<ABS_JOB_DIR>/task.txt`（内容遵循上方 Powertools 第 3 条的 `image_gen` Prompt 硬要求，并明确仅执行本项、不得再委派）。
3. **直接执行与自动审批友好写法**：`run_command` 每次为独立新会话，优先使用字面量绝对路径直接调用 `codex exec`，避免 `$VAR`、`$(...)`、管道或脚本块，保持前缀匹配可自动审批：

```powershell
codex exec --cd "<ABS_JOB_DIR>" --sandbox workspace-write --output-last-message "<ABS_JOB_DIR>/receipt.txt" --image "<ABS_JOB_DIR>/ref.png" "Read task.txt in the current directory and execute all instructions strictly."
```

   - 多参考图重复追加 `--image "<ABS_PATH>"`；仅确认可信的非 Git 目录报错时按本机 `--help` 追加 `--skip-git-repo-check`。不要改写用户模型配置或禁用 Codex 沙箱。
   - 异步等待：`run_command` 设 `WaitMsBeforeAsync: 5000`（或 `10000`）与 `NotificationTimeoutSeconds: 180`；转入后台后**直接结束当前轮次等待系统完成通知**，禁止循环轮询 `manage_task` 或使用 `sleep`。
4. **验收与修订**：完成后检查退出码、`<ABS_JOB_DIR>/receipt.txt` 及本次新生成的图片，并用 Pillow 解码复测尺寸与 alpha；退出码为 0 但未生成图片不算完成。修订可新建子目录并附 `--image` 传入前次结果与差异说明，或在已记录明确会话 ID 时用 `codex exec resume <SESSION_ID>` 续聊（避免用 `--last` 误接其他会话）。

## Google 原生（P3）

1. **调用方式**：通过 `invoke_subagent` 派发内置 `TypeName: "image-generator"` 子代理（Nano Banana），在 `Prompt` 中明确参考图绝对路径、构图/宽高比要求与期望保存位置，**勿套用 Codex 的 `image_gen` 参数**。启动后结束当前轮次等待子代理回信，不轮询 `manage_subagents`。
2. **上下文修订**：同一元素的迭代优先通过 `send_message` 发送给原 `image-generator` 的 `conversationId`，每元素仍遵守最多 2 轮上限。
3. **透明通道实测与降级**：收到输出路径后复制到任务目录，用 `read_file` 与 Pillow 实测尺寸与 alpha。Google 原生输出常不保证真透明；若实测 `alpha_min == 255`，不要反复要求真 alpha，改为生成高对比纯色底（绿 `#00FF00` 或品红 `#FF00FF`），再衔接 `scripts/chroma_key.py` 或 `scripts/asset_post.py` 键控去底与残边清理。
4. **限频处理**：临时限频遵照原服务的等待提示处理。明确额度耗尽时先告知用户并等确认；仅凭 429 无法区分时，说明状态并等待用户决定是否更换来源。

## 本地预览与下游验收补充

- **复核产物**：用 `read_file` 检查 `composite.png` 及黑/白底质检图，核对轮廓、透明孔洞与对齐。
- **浏览器实操预览**：Windows 沙箱内启动的本地 HTTP 服务无法被后续命令、用户浏览器或 `browser` 子代理访问。仅自测时在同一命令内启停；需用户打开或交由 `browser` 子代理实操 `preview.html` 时，按宿主权限单独从导出目录启动 `preview_server.py`，用其返回地址验收项目保存。需要交接可回写预览时，提供项目预览入口。
- **下游参考图交接**：需交由 `browser` 子代理或 `ui-reference-regression` 对照复核时，按宿主规则将原始效果图暂存至 `<Artifact Directory Path>/browser_sandbox/references/`。
