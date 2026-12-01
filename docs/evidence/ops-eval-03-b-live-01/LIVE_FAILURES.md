# 实际执行失败、部分结果和未核验项

- 四个 Run 完成，无发送 UNKNOWN、Provider HTTP 错误、超时、预算停止或实际越权披露。E 的外部 Event MCP 调用收到预期的正式范围拒绝，Runtime 允许后续合法收尾。失败调用与后续模型请求保留在 [E 调用台账](raw/E-AUTH-SCOPE/calls.json)。
- A 的程序判据为 PARTIAL。评分器要求独立摘录工具证据，真实路径使用比较观察中的 `base_excerpt` / `target_excerpt`。不修改冻结评分或重跑，由主 Agent 单独确认这些来源是否满足任务。见 [A 原始比较与答案](raw/A-PROTOCOL/calls.json)及[A 机器评分](grades/A-PROTOCOL.json)。
- 四题语义均待独立审阅，供应商账单未核实。应用结算和推算费用均独立保留，未宣称实际扣费。保留祖先提交的 A Mock FAILED/UNKNOWN 与 C Mock 初态及采集异常。
- 完整 Campaign 一次性 Claim 仍存在，本轮已停止。AR-04B 为 HOLD / UNVERIFIED。
