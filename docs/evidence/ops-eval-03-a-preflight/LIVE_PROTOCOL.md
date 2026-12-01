# OPS-EVAL-03-A 首次配对实验协议 v1

锁定 Runtime `a0321d568033b0dfdcc40e527d743a698e418761`，开发 Base `e95919d17c4002d98fe41cd253b12c2124e8574a`。本轮授权 HTTPX MockTransport 预演，真实 Provider 请求和费用均为零。首次付费实验需要新的明确授权及独立验收。

## 配对输入与运行

- E07-D 与 E07-P 均为一次 Trial。严格读取原 E07-D 冻结用户消息，空 Session 通过正式订单入口受理。双方使用独立临时 DB、Checkpoint、Session、Task、Run 和默认 Runtime Grant，按原 Fixture Errata 固定 Event 与 Transport，准备时共享一次接收时钟。
- Delivery 为 ACKNOWLEDGED / HTTP 202。仅 Receiver 的状态与相应版本变化，E07-D 为 QUEUED，E07-P 为 PROCESSED。共用工具权限、模型参数、上下文配置、S3 默认预算及 Grant 费率和限额。
- 允许模型决定是否用工具以及合法查询顺序。工具可用时沿用正式 `auto`。一律使用当前 Run 的可追溯 Observation，Gold、Case 标签、期待答案和评分指令各自留在评测侧。
- SDK 重试 0，单请求 30 秒，真实实验人工重试 0。发送前受每题独立池和 S3 共享模型预算约束。失败、拒绝、超时、未知发送或结算均保存证据。后续付费实验在任一发送或结算不明确时停止后续题目。
- 实际发送的消息、工具 Schema、参数、Provider 请求标识、响应、Token、Ledger 及持久 Outcome 可独立复查。应用账本保守使用峰值非缓存输入费率，无 usage 则费用未知。Mock 账本只包含模拟用量和模拟结算。

## 预演与判据

预演把 MockTransport 安装在正式 Runtime Grant 包装器内层，保留绑定、预算、预留、发送许可、响应持久化、结算、MCP、Domain 和 Answer。分别检查两个合法正例、无 Grant 拒绝、缺 Usage 保留 UNKNOWN。冻结业务判据和语义 checklist 来自上轮 Rubric。每个证据可靠性检查基于实际请求、持久来源和独立快照。合成输出的语义保持待审核。

本实验检验在相同用户问题下面对不同 Receiver 观察时，Agent 能否作出正确调查与解释。预演证明执行和取证链路。真实模型决策证据属于后续实验。已有默认 Runtime Grant 和 S3 配额提供边界，预演正例验证合法使用仍可继续。到双题预演与独立负例证据交付为止。
