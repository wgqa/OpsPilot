# 预演失败、负例与准入缺口

| 项目 | 实际结果与处置 |
| --- | --- |
| 上一阶段逐题语义审阅 | 最新任务卡提供阶段级 `ACCEPT_WITH_LIMITS`。在开发 Base、现有评测资产及可用会话中未找到主 Agent 对两份 Fixture 答案的逐题结论。按原答案摘要登记为 `UNVERIFIED`，保留原机器评分。 |
| 首版离线 Grader | 首次重放时 CLI 缺仓库导入路径，评估器报 `ModuleNotFoundError: opspilot`。已修正 CLI 导入路径，原错误单独保留。见 [初始异常](failures/INITIAL_GRADER_IMPORT_ERROR.json)。 |
| 首版无 Grant 判据 | 首次评分把拒绝发送后的空调用流水视为该控制未通过。实际正式 Worker 已拒绝，传输与账本皆空。修正后分别核对明确拒绝码、业务保护快照、空调用、空发送及空答案。初始判定保留。见 [初始结果](failures/INITIAL_PREGRANT_CONTROL.json)。 |
| 无 Runtime Grant | 正式 API 接收订单调查，Worker 返回 `RUNTIME_GRANT_NOT_PROVISIONED`。MockTransport 收到 0 请求，零账本记录。见 [可见终态](raw/negative/no_grant/assistant_api.json) 和 [Ledger](raw/negative/no_grant/ledger.json)。 |
| 缺 Usage | 模拟 HTTP 200 的首个请求无 Usage。正式 Runtime 状态为 `UNKNOWN`，保留 6,058 micro-USD 预留，结算金额为 `null`，Run 失败，未发送第二次请求和未执行 MCP。见 [真实 SDK 序列化及模拟响应](raw/negative/missing_usage/wire/01.json) 和 [Ledger](raw/negative/missing_usage/ledger.json)。 |
| 真实模型与价格边界 | 真实模型语义、外部供应商 Request ID 和计费均为 `NOT_RUN`。预算基于官方公开别名及峰值价格。请求侧输入为估算值，实际 Usage 超上界会由正式 Runtime 记录为违规并暂停发送。 |
| AR-04B | `HOLD / UNVERIFIED`。 |
