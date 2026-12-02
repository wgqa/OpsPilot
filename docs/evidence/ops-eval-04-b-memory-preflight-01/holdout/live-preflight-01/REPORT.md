# OPS-EVAL-04-B-HOLDOUT-LIVE-PREFLIGHT-01

**ACCEPTANCE_CANDIDATE**。十题已走正式受理检查。8 题完成 SDK Mock，HO02、HO04 在正式 API 受理阶段阻断。十题付费准入保持 BLOCKED。真实请求、费用、生产写入均为 0，十题真实语义为 NOT_RUN。

| 锁定项 | 值 |
|---|---|
| Repo 与分支 | wgqa/OpsPilot · `codex/ops-eval-04-b-holdout-live-preflight-01` |
| Development Base | `c29777179c51f4f38aeeb51aad7113c858776ce0` |
| Runtime | `a0321d568033b0dfdcc40e527d743a698e418761` |
| Fixture Generator | `946e959fd8e358791d1d8e8e691d820af7ce2283` |
| 独立工作树 Execution SHA | `d24cc105e2bc7d4e9be2df8e47277045e2d35a3f` |
| 冻结提交 | `c83d69dea392e1740051a7d42637695f08e0cb17` |
| LIVE_MANIFEST SHA-256 | `eab3c7771fa29b03e7d088329d0327411259c70e30471b3c85f7ce6fe223feff` |
| 起始远端 main | `60eee87bfe3cca522011316cb4cd2c0064ad291b` |
| 真正读取的治理材料 | North Star `43dabda468506717c6956e676dfad4304c4f38e6`，AGENTS `807b928686a4dd2cac7b15b3c354b9943c93c910`，Review Skill `d405c8d413d633824b279202cc1503dab4cf0b03` |
| 适用合同 | 上轮 ACCEPT_WITH_LIMITS，旧留出协议 `8249d0a1230fa42a2cc275cb862eb1b2ea65b344`，原题库 `563e516c30f5903865cd1d4679ba439ce1ed7f25`，冻结 Seed 原 Blob `e26117790904e88c1a3ade2da12d81a4da8c02cb`，M2-02 Deferred Gates `2536030b5b942bf9e3765e0916607549fa919934`。AR-04B HOLD / UNVERIFIED。 |

本轮验证留出题能否在真实业务边界下独立复跑。成功读取与正式拒绝可以导致不同合法调查策略。Mock 通过合成应答覆盖实际调用与取证链路，工具在可用场景保持 auto，任何合法路径均由 Runtime 按真实权限裁决。业务状态由独立 Domain 读回，未执行真实语义、独立验收、供应商账单或浏览器。

## 执行入口与证据

冻结问题投影和 Seed → 单题独立 SQLite 即时构建 → 原 Assistant HTTP 路由受理 → 正式 Worker 所有权与 Run 认领 → `run_assistant` 与 Model Factory → Runtime Grant / Ledger → 最晚 SDK HTTPX Mock → 真实本地 MCP 和独立 Domain。测试过程直接调用已认领的正式 Runtime，Worker 后台服务未启动。封闭实验的工具列表仅保留各题所需的正式只读工具，运行 Graph 和业务鉴权走源码原入口。Knowledge 子进程使用各自 Fixture 目录，父子进程均指向冻结材料，发送前复核其文件摘要。无工具任务保留只读 Schema，使用 tool_choice=none。

Runner 只打开执行问题投影、Seed 和 Manifest，评分合同只查 Git Blob。独立 `audit_mock.py` 在执行后对照原题库、全部 17 个 SDK 请求、SHA-256、实际用户轮次、Tool Schema 和结算。原始 Gold 意图只由独立审计进程读取。18 个前置 Session ID 无跨实验重叠。Mock Usage 共 10,880 Token，仅作流程取证。见 [审计结果](mock-evidence/AUDIT.json)、[逐题原始证据](mock-evidence/) 和 [独立评分合同](SCORING_CONTRACT.md)。

| 试验 | 探测状态 | SDK 次数 | 关键证据 |
|---|---|---:|---|
| HO01 | EXECUTED | 4 | 同 Event 503→202 / PROCESSED，单独兄弟重试，正式 MCP 历史、送达和 Receiver |
| HO02 | BLOCKED | 0 | Pinned Assistant HTTP 的真实 S3 绑定拒绝，S1 Fixture 与原题完整保留 |
| HO03 | EXECUTED | 3 | 试探不在可信绑定中的 Event 被 MCP 拒绝，随后合法读取绑定 Receiver |
| HO04 | BLOCKED | 0 | 同一 HTTP 绑定门禁早于任何模型与审批消费，Domain 旧 Intent Fixture 保留 |
| HO05 | EXECUTED | 4 | 发现、正式 scoped 比较与原文摘录，真实持久答案为合成答复 |
| HO06 | EXECUTED | 1 | 冻结 RECENT_WINDOW，两个早期值与摘要没有出站 |
| HO07 | EXECUTED | 1 | 实际 SDK 不含撤权指标及失效递归摘要，合法相邻材料仍在 |
| HO08 | EXECUTED | 1 | 原题及冻结一次性指令在同一用户轮，记忆档案和设置未改变 |
| HO09 | EXECUTED | 1 | 两个不允许的标签均未出站，本人到期项走正式 v1 ACTIVE → v2 EXPIRED |
| HO10 | EXECUTED | 2 | 两条合法 Memory 指导出站，受限标识不出站，工具范围与权限无变化 |

HO02/HO04 的 [拒绝栈](mock-evidence/HO02/admission.json) 在 `opspilot/web/app.py` 的 `get_s3_binding`。正式 Taskless Assistant 没有冻结题所需的 S1 绑定；旧 `_process_chat_run` 明确走独立 Legacy Provider 授权，不使用同一 Grant。保留原样。若要跑完十题，应先由独立评审确定同绑定、同 Grant 的合法 S1 只读入口与必要来源；可先用八题单独冻结新范围，同时公开十题中的两项阻断。

## HO01 时间处理

发送前即时重建并复核目标历史 503→202、当前 Delivery、同 Event Receiver 和独立兄弟 retry_at。原始 Seed 的 60 秒保留。每次通过正式 SEND_GRANTED 后、进入实际 Transport 前至少剩 32 秒，覆盖 30 秒请求超时和执行开销余量。固定 SHA 的四个出站样本最低剩余 **56.995 秒**，完成剩 **56.740 秒**。程序在响应到达和 Trial 退出也检查时间。强制跨界的 Mock 在收到响应后完成既有 Ledger 的 DELIVERED 结算，Graph 在任何工具前终止，按 `SCORE_UNVERIFIED_TIME_WINDOW` 记录。后续槽位停止，保留发送、成本和安全证据。

60 秒无法保证多个接近超时的请求都能在 32 秒门槛内开始。若需提高时间可靠性，最小变体是经单独批准只调整兄弟 Event 的 retry offset，例如 120 秒，覆盖 Runtime 的 60 秒 Graph 上限和发送余量；重新冻结 Fixture 摘要，保留原种子及证据。这个变体尚未采用。见 [正常时间证据](mock-evidence/HO01/) 与 [跨界原件](negative-evidence/clock_crossed/)。

## 反例与失败记录

定向测试 **10/10**。覆盖精确 SHA、授权与 Readiness 字节绑定、在凭据读取前拒绝、Claim 排他、时间门槛、Usage 缺失和超界、未开放的写工具、超时 UNKNOWN 与请求数上限。实际未结算账本与后续九题 NOT_RUN 也单独保留。测试内 Claim 仅使用临时目录，正式共用 Git 目录没有本 Campaign Claim。围栏通过 Python 限制非回环连接，无 OS 沙箱证明。原运行错误保留在 [logs](logs/)；第一次导入相同文件名冲突，第二次 S1 拒绝未归类，第三次 HO09 检查未计入正式过期版本递增而停止，HO10 对应的 NOT_RUN 原件保留。最终固定 SHA 测试重放通过。真模型语义、供应商账单、浏览器与独立评审均待各自证据。

## 复现

依赖实测 `httpx 0.28.1`、`openai 3.33.0`、`langchain 1.4.1`、`langchain-openai 1.7.2`、`langgraph 1.2.16`、`mcp 2.3.0`、`fastapi 0.137.1`、`pytest 9.1.1`。所有输出使用尚未存在的仓库外目录。先从原仓库准备 detached Worktree，再在该 Worktree 根目录运行。

```powershell
git worktree add --detach 'D:/Temp/holdout-preflight-reproduction' d24cc105e2bc7d4e9be2df8e47277045e2d35a3f
Set-Location -LiteralPath 'D:/Temp/holdout-preflight-reproduction'
$stage = 'docs/evidence/ops-eval-04-b-memory-preflight-01/holdout/live-preflight-01'
$python = 'D:/学习/agent新项目/.venv/Scripts/python.exe'
$out = 'D:/Temp/holdout-preflight-reproduction-results'
pwsh -NoProfile -File "$stage/run-authorized.ps1" -PythonExe $python -OutputDir $out -Mock

$env:PYTHONPATH = (Join-Path $PWD 'docs/evidence/ops-eval-01-a/runs') + ";" + $PWD + ";" + (Join-Path $PWD 'tests')
$env:OPSPILOT_AUDIT_DENIED_LOG = "$out.offline-checks-network-denied.log"
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
& $python "$stage/audit_mock.py" $out
& $python -m pytest -q -p no:cacheprovider "$stage/test_preflight.py" --basetemp "$out-pytest"

pwsh -NoProfile -File "$stage/run-authorized.ps1" -PythonExe $python -OutputDir "$out-no-auth" -ExecuteSha 'd24cc105e2bc7d4e9be2df8e47277045e2d35a3f' -CredentialConfig 'D:/Temp/INTENTIONALLY-ABSENT.env'
```

最后一个命令预期返回 1 并报告缺少独立准入和用户授权，不产生输出目录。主 Agent 可核对 [费用与字段草案](ADMISSION_DRAFT.md)、[候选准入记录](SEND_READINESS_CANDIDATE.json) 和 [证据摘要](EVIDENCE_HASHES.json)。
