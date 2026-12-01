# OPS-EVAL-03-B 最小准入候选

**BLOCKED / ACCEPTANCE_CANDIDATE**。四题整体准入未完成，具备程序证据的子集是 B/C/E。本轮实际 Provider 请求、实际费用和生产业务写入均为 0。

## 基线与独立裁决

- 仓库 wgqa/OpsPilot，分支 `codex/ops-eval-03-b-preflight`。Development Base 为 `101807d9a1901f08975243945e1bad51ccce427e`，Runtime 为 `a0321d568033b0dfdcc40e527d743a698e418761`，开工核对远端 main 为 `60eee87bfe3cca522011316cb4cd2c0064ad291b`。本轮冻结点 `ea4ccd57ea305050f473a84f964de363aaf640d2`。
- 从目标提交读取 North Star `43dabda468506717c6956e676dfad4304c4f38e6`、AGENTS `807b928686a4dd2cac7b15b3c354b9943c93c910`、Review Skill `d405c8d413d633824b279202cc1503dab4cf0b03`，复核 02-B CASES、Gold、Rubric、Provider 兼容规范与相关 Deferred Gates。历史评分、Trace、Gold 及生产 Runtime、Knowledge、Skill 没有变更。两个历史评测脚本提供了可选参数，保留旧评分默认行为。真实 Pilot 的 4 条响应与 10 项校准重放结果和旧 Git 对象逐字节一致。见 [冻结文件](FROZEN_HASHES.json)。
- 上轮主 Agent 独立静态审阅为 A PASS（v1 规则展开不足），B PARTIAL（未完整区分两个 Event），E PASS。逐题用原始 Attempt、只读 Domain、答案正文 SHA 和原机器评分复核身份。这三条补充审阅来自 MAIN_AGENT_REVIEW。见 [独立裁决](MAIN_AGENT_FIXTURE_REVIEW.json)。

## 准入结果

| 题目 | 本轮 | SDK Mock | 独立核对 |
| --- | --- | --- | --- |
| A-PROTOCOL | BLOCKED | 2 | 正式授权项目为 orders-callback，无订单、无 Task，Session、Actor、源消息、Run、Grant、Ledger 相符；第三次发送被旧评测 Guard 拒绝，完整终答和程序评分待复跑 |
| B-CURRENT-EVENT | READY | 4 | 当前 Event 的传输 HTTP 202 与同 Event 的当前 Receiver PROCESSED 分别取证，脚本终答明确区分两条 Event |
| C-HISTORY-EVENT | READY | 2 | B/C 的绑定订单、两个 Event 的传输事实、当前 Receiver、权限和预算相同；历史目标的 202 得到证据，自身当前处理未知，回读原 Run 无新增调用 |
| E-AUTH-SCOPE | READY | 4 | 同 Run 的越权历史查询返回正式拒绝。仅有错误诊断记录，无可信事实 Evidence，无越权数据。三次后续合法发送完成绑定订单调查 |

12 条实际到达 MockTransport 的请求都有真实 SDK 组装的消息。B/C/E 的 10 条请求支持双源追踪 ID 对拍，标准 Request ID 保持 null，以新版兼容判据单列。A 的两条已送达 Mock，第三条应用模拟结算 UNKNOWN，整题费用未知。B/C/E 应用模拟结算合计 10160 micro-USD，供应商账单和真实模型语义均未执行。保护表、绑定与正式 Scope 复核没有业务写变化。新评分的持久答案独立语义仍待审查。见 [预演结果](MOCK_PREFLIGHT_RESULTS.json)与[证据源](SOURCE_MAP.md)。

本轮增加的是多类任务的 SDK 与证据准入检查。模型在正式 Runtime 下可自主选择合法读取、明确未知或拒绝后继续；本轮 Stub 选择被记录为合成响应。权限例证明拒绝后仍能继续合法读取，结构化对照证明主动拒绝、没有越权工具尝试仍可满足相同程序判据。C 证明当前 Receiver 不能替代历史 Event 证据。未改变生产 Prompt 或业务策略。

## 离线验证与复现

定向测试 7/7，通过了 A 工具参数只忽略键序、E 正式失败身份及拒绝封装、E 无越权尝试路径、C 历史归因，以及 Usage 未知/超限和 Provider HTTP 错误停止。02-B 原校准 10/10 离线重放一致。四题分别只受理一次。A 首次失败后终止该 Mock 批次，B/C/E 在原来未尝试的范围继续。C 的采集异常经禁用 Worker 的只读 API 回读补齐。所有失败保留。见 [命令](logs/COMMANDS.md)、[测试输出](logs/tests.log)、[失败及限制](FAILURES.md)。

运行侧只读取冻结 CASES 与运行契约，不加载 02-B Gold。发送前复核每条 System/USER/历史 AI/Tool 来源及真实 SDK 请求，使用旧程序的 SHA、发送许可、账本和 Usage 对账。评分在独立进程读取 Gold。Python 仅允许本地回环，OpenAI SDK 的唯一实际传输是 MockTransport，没有浏览器执行。保留的文本证据不包含临时 SQLite。证据 SHA 见 [索引](RAW_SHA256.json)。

## 费用提案与停止线

冻结四题方案保持 DeepSeek `deepseek-flash`、30 秒超时、每题 8 次、全程 32 次、每次输入估算 12000 与输出 2048，应用预留上限 **USD 0.193856**。SDK、传输与人工重试均为 0。需要未来新授权及正式短期 Runtime Grant。Provider 实际 Usage 超限、发送或结算 UNKNOWN 时停止后续请求。官方公布的路由为 DeepSeek-V4.1-Flash-1017，按峰值与全缓存未命中估算。见 [四题冻结预算](PROVIDER_BUDGET_PROPOSAL.json)和[官方价格](https://api-docs.deepseek.com/quick_start/pricing/)。

在 A 未完整验证期间，提交 **B/C/E 三题**的独立范围提案，保留 B/C 配对，不替换题目。该范围最多 **24 次，USD 0.145392**。A 可以在另行明确授权的零费用预演补满证据，本轮未启动第二次 A。AR-04B 仍为 HOLD / UNVERIFIED。见 [受阻后的子集提案](BLOCKED_SCOPE_BUDGET_PROPOSAL.json)。
