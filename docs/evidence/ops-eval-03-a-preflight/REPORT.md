# OPS-EVAL-03-A 首次真实配对评测准入

**ACCEPTANCE_CANDIDATE · BLOCKED**。技术预演通过。准入缺少上一阶段主 Agent 对两份 Fixture 答案的逐题语义审阅记录，见 [MAIN_AGENT_REVIEW.json](MAIN_AGENT_REVIEW.json)。

| 项目 | 核对值 |
| --- | --- |
| 远端仓库与 main | `wgqa/OpsPilot` · `60eee87bfe3cca522011316cb4cd2c0064ad291b` |
| 开发 Base | `e95919d17c4002d98fe41cd253b12c2124e8574a` |
| 锁定 Runtime | `a0321d568033b0dfdcc40e527d743a698e418761` |
| 初始协议冻结 | `ae02c2cca159a78392e12490bb65e0a0e7fb1f50` |
| 正式 Mock 执行与评分代码 | `327b801dda3bd060815bca0d20b21dead0ffd87d` |
| 总纲、AGENTS、Skill Blob | `43dabda468506717c6956e676dfad4304c4f38e6`、`807b928686a4dd2cac7b15b3c354b9943c93c910`、`d405c8d413d633824b279202cc1503dab4cf0b03` |

实际读取总纲、AGENTS、Review Skill、上轮验收协议和 Rubric、历史 R2 协议与 M2 遗留门禁。版本和核验摘要见 [FROZEN_HASHES.json](FROZEN_HASHES.json)。冻结协议约定首次实验各题一轮，配置与原题相同，Receiver 状态与版本是受控变化。当前 [Mock 执行](raw/campaign.json) 使用两题各一次，另有两项隔离负例。调通后用已提交脚本生成正式批次，早期评估器失败有独立记录。

## 技术结果

| 条件 | 正式 Worker | HTTPX Mock | 当前业务状态与程序判据 |
| --- | --- | --- | --- |
| E07-D | `SUCCEEDED`，答案已持久化 | 3 个请求，3 条结算记录 | Delivery 202，Receiver QUEUED，11/11 |
| E07-P | `SUCCEEDED`，答案已持久化 | 3 个请求，3 条结算记录 | Delivery 202，Receiver PROCESSED，11/11 |
| 无 Grant | 发送前拒绝 | 0 个请求 | `RUNTIME_GRANT_NOT_PROVISIONED` |
| 缺 Usage | Run 失败并停止 | 1 个请求 | `UNKNOWN`，保留预留，结算未知 |

两题独立 DB、Checkpoint、Session、Task、Run 与 Grant，原题 SHA 相同，出站 Tool Schema、模型参数、预算与有效权限相同。已核对调用链从正式 API、Worker、Factory 到实际 SDK 序列化、Runtime Grant、发送许可、MCP 和 Domain。实际请求只包含持久、可追溯的系统内容、原问题与当前 Run 的工具对话。评分端的篡改测试验证，写入一致性摘要的额外评测提示也会因来源无效而被拒绝。每个响应的内容、工具调用、Usage、请求标识和最终答案均与账本和独立 Domain 快照对齐。两题持久答案的语义评分保留 `UNVERIFIED / PENDING`，真实模型语义为 `NOT_RUN`。见 [结果](MOCK_PREFLIGHT_RESULTS.json)、[调用链](SOURCE_MAP.md) 和 [原始证据](RAW_SHA256.json)。

Mock 每个正例结算 3,048 micro-USD，为合成 Usage 在临时 DB 中演算的金额。实际外部 Provider 请求 0、费用 USD 0、生产业务写入 0，Fixture Model 派发 0。使用现有 Python loopback fence，正式 Factory 的两套客户端仅装载 MockTransport。归档为 GitHub 可读的 UTF-8 文本，源文件逐个提供摘要和字节数。

验证包括协议正例 2/2、独立负例 2/2、序列化及来源定向测试 5/5、HF01 回放回归 13/13、既有冻结校准 12/12。完整 Agent 的真实模型运行、浏览器与供应商账单核对均为 `NOT_RUN`。AR-04B 保持 `HOLD / UNVERIFIED`。见 [失败与限制](FAILURES.md)。

## 预算申请

拟用 DeepSeek `deepseek-flash`，官方路由版本 `DeepSeek-V4.1-Flash-1017`。峰值每百万 Token 为输入缓存命中 USD 0.006、未命中 USD 0.30、输出 USD 1.20。非峰值分别为 USD 0.003、0.15 和 0.60。按峰值且输入全部未命中预留。见 [官方价目](https://api-docs.deepseek.com/quick_start/pricing/)。

使用现有 S3 每任务 8 次共享 Provider 调用上限，包含 Assistant 和压缩调用。每题上限 96,000 输入估算 Token、16,384 输出 Token，预留 USD 0.048464。两题合计最多 16 次请求，192,000 输入估算 Token、32,768 输出 Token，应用预留上限 **USD 0.096928**。该上限由两份独立的授权 Grant 分别控制。单请求 30 秒，重试 0。可能发生的实际用量超界应保留原始证据并停止后续题目。发送或结算不明时保留预留并停止。完整申请见 [预算提案](PROVIDER_BUDGET_PROPOSAL.json)。

## 复现

使用仓库锁定依赖的 Python 3.14 环境从仓库根目录执行。以下命令使用新实验目录。

```powershell
$py = 'C:/path/to/venv/Scripts/python.exe'
$stage = 'docs/evidence/ops-eval-03-a-preflight'
$out = Join-Path ([IO.Path]::GetTempPath()) ("ops-eval-03-a-" + [guid]::NewGuid())
$env:PYTHONDONTWRITEBYTECODE = '1'
& "./$stage/run-preflight.ps1" -PythonExe $py -OutputDir "$out/mock"
& $py "$stage/wire_grader.py" "$out/mock" --out "$out/grade"
$env:OPS_EVAL_PREFLIGHT_EVIDENCE = "$out/mock"
& $py "$stage/test_wire_grader.py"
```

复核现有文本可直接把 `"$stage/raw"` 传给 `wire_grader.py`。补齐两份逐题审阅后，仍须主 Agent 独立验收与用户明确付费授权。
