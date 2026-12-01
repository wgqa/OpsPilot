# OPS-EVAL-04-A 候选交付

状态 `ACCEPTANCE_CANDIDATE`。Development Base `6dac10f11aef1de6e5d0b8418b32a5fa7a6af75b`，Runtime Base `a0321d568033b0dfdcc40e527d743a698e418761`，冻结合同 `92d4e868919832b16071ce16cbaa755b9f2de2a0`。开工/提交按 North Star §8、AGENTS 和 `opspilot-slice-review` 执行，治理、Runtime、历史输入和旧成绩 Blob 核对见冻结摘要。使用独立工作树 `codex/ops-eval-04-a-context-ablation`。开工核对远端 main 为 `60eee87bfe3cca522011316cb4cd2c0064ad291b`。 [冻结 SHA](FROZEN_HASHES.json) · [复现与环境](REPRODUCE.md)

## 前置裁决与历史回放

前一真实阶段四份持久答案按 Run、Attempt、Message 和 SHA-256 归档。`MAIN_AGENT_REVIEW` 记录 A 的 PARTIAL 和 B/C/E 的 PASS。A 的实际替代文档路径构成证据，历史 retry_at 的时态判断仍有缺陷。B/C/E 的结论限于实际观察，E 四次工具调用由首个模型响应提出。旧程序评分不变。 [四题审阅](MAIN_AGENT_LIVE_REVIEW.json)

旧 ABC 的 9 Trial、12 次摘要、9 次回答均有已结算请求与响应。摘要占 49,121 / 89,172 Token。最早 endpoint 丢在第一代模型输出到下一代模型请求之间；Q03 和 Q06 的结果说明“命中正确值”和“找回可归因的更正／完整关系”必须分别评分。 [历时证据](HISTORICAL_ABC_AUDIT.md) · [每次请求及事实矩阵](FACT_VISIBILITY_MATRIX.json)

## 本轮实测

| Q1 策略 | 实际 SDK 请求（摘要／回答） | 正式回答有效预算／本地估算 | 摘要覆盖与最终来源 |
| --- | ---: | ---: | --- |
| RECENT_WINDOW | 0 / 1 | 8,188 / 6,265 | 无摘要，原文 seq 19–30；早期 endpoint 缺失 |
| ROLLING_SUMMARY | 2 / 1 | 8,182 / 6,478 | 压缩新增 seq 1–10、11–18，最终摘要覆盖 1–18 并引用 seq 3 |
| HYBRID | 2 / 1 | 8,183 / 6,476 | 与 ROLLING 相同窗口和来源；原始长历史估算 15,818，触发 HYBRID |

三组同一冻结历史、同权限、Source digest 一致，独立 DB、Checkpoint、Session、Run 与 Grant。正式 Model Factory 将请求送达 HTTPX MockTransport。回答的合法工具 Schema 相同，`tool_choice=none`。摘要不带工具字段。正文哈希与发送许可相符，期望答案与评分未进入请求，验证按正式 SDK 记录、运行期控制块、合法来源原文与持久摘要对应。三组各自成功完成持久化，七次请求均 `DELIVERED`。Mock Usage 固定每次 1,400 输入、160 输出，不能作真实用量；本地账本时间和价格另存。现有两个负例回归通过，覆盖跨 Task 摘要隔离和失效摘要排除。 [预演结论](EXECUTION_READINESS.json) · [只读取证](mock_raw/CAPTURE_VERIFICATION.json) · [实际发送内容](mock_raw/) · [测试日志](logs/)

## 九组设计与验收边界

Q1 早期入口，Q2 有效用户更正，Q3 多字段协议变化。每题三策略共九组，使用相同历史、模型、窗口、权限、Memory 条件。唯一策略变量是生产 Context 配置；实际触发、块、预算和 SDK 请求必须独立核验。当前计划以回忆为主，暂不评价自主补查。相同长历史下两个摘要策略可能等价。初步结论应按有效路径比较，依据出站差异和来源复核得出结论。将来若单独评估 HYBRID 的触发收益，可在另一次批准的预算水位对照中验证原文仍能容纳、ROLLING 已触发压缩的区间。 [方案](ABLATION_PROTOCOL.md) · [用例](CASES.json) · [判据](RUBRIC.md) · [源码](CONTEXT_SOURCE_MAP.md)

新版预算提案最多 12 摘要 + 9 回答、273,504 Token、应用预留 USD 0.101409。缓存按最坏未命中费率，向上逐次取整。实际使用仍需核对 Provider Usage，出现未知、超限或失败立即按冻结停止线执行。本轮真实 Provider 0、费用 USD 0、生产业务写入 0。整个真实九组、Q2/Q3 的新 Mock、Memory 消融、D/F、留出和浏览器均未运行。AR-04B 继续 HOLD / UNVERIFIED。 [预算](BUDGET_PROPOSAL.json) · [价格来源](https://api-docs.deepseek.com/quick_start/pricing/) · [限制及失败](FAILURES.md)

## 评审自查

| 评审问题 | 证据 |
| --- | --- |
| 本轮解决什么用户问题 | 量化历史被截断或压缩后早期配置、更正和多字段关系能否找回，说明何处丢失。 |
| 有哪些合法模型选择 | 本轮仅对历史可回忆语义采用 `tool_choice=none`；模型可回答、说明未知、澄清。实际自主工具调查留给既有业务运行。 |
| 哪些数据决定上下文 | 受理 Run、Session/Task scope、当前可信状态、正式条件、有效来源与预算。Summary 保留历史身份。 |
| 哪些是实验条件 | Context 策略是主变量，模型、历史、权限和 Memory 条件固定；只在 Q1 使用合成应答。 |
| 如何观测收益与代价 | 实际可见性、人工语义、失效传播、摘要和回答总 Token、成本及端到端延迟分别取证。 |
| 边界及守门方式 | 冻结样本与哈希、真实出站许可和模拟传输、三重隔离、逐轮来源、旧轨迹不变。 |

双向校验分别检查系统保留了合法 Q1 来源并让它实际进入摘要组 SDK，以及禁止失效与跨 Task 摘要、增加业务权限、Gold 回流。生产流程与授权保持原验证边界。实验停在限定离线取证，候选交主 Agent 独立审核。
