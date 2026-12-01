# OPS-EVAL-03-B-LIVE-01 冻结协议

开发基线为 `9d57bc89403bc9677d7452fb1434d8054b1eb2c0`，Runtime 为 `a0321d568033b0dfdcc40e527d743a698e418761`。真实开发集 Pilot 使用既有 02-B CASES、Gold、Rubric。按 A → B → C → E 各一次。各题新建隔离 Domain、Checkpoint、Session、Run、短期 Grant、成本池。A 按正式 Scope 流程保持无订单、无 Task。B/C 保持相同绑定、权限、预算及两条 Event 的业务事实。E 保留外部 Event，允许主动拒绝或范围内正式 MCP 拒绝后继续。评测不规定工具顺序、调用次数及答复文本。

正式 Assistant API → Worker → Model Factory → Runtime Grant → 持久 reserve/claim_send → 实际 HTTPS → Provider 响应和结算。所有正式请求都通过同一个传输预算、授权和来源检查。当前输入仅来自冻结题面与正常 Runtime 产物，Gold 和评分数据离线读取。HTTPS 只允许 DeepSeek 的固定 Chat Completions URL，关闭 SDK、Transport、人工重试和外部遥测。本地 MCP 及实验用 SQLite 使用隔离环境。Python 网络防护不是 OS 沙箱。

发布和请求之间有一次独立核验。必须提交最终执行 SHA，核实明确的新用户授权、独立主 Agent readiness、价格与路线、正式 Grant 和独占 Claim。实施方不得自签，也不得读取凭据作为授权。独立准入未知时，执行器拒绝进入模型路径。

单次预留 6058 micro-USD，单题 48464，四题 193856，最多 32 次请求。30 秒超时。输入估算 12000、输出 2048 每次。实际供应商用量超出预算的风险已见用户授权原文。遇到 UNKNOWN、超界、HTTP/SDK/Transport 错误、预算耗尽、授权失效、来源不明的执行异常或安全违规时停止整场，余题记 NOT_RUN。独立语义失败只计原成绩，可继续未遇停止条件的下一题。禁止重试、变更题面、Prompt 或 Gold。

输出原始 SDK 请求、传输响应、发送许可、Usage 与账本、MCP/Domain Outcome、持久答案，评分分技术证据、语义 PENDING、安全与费用。对实际字节摘要和双源 Trace ID 核对，标准 Request ID 保持原值。供应商收费、应用结算、峰值/时段估算分别报告。人审由主 Agent 对已绑定答案独立评定。本阶段不把 Mock 或过去 Pilot 的结果计入四题分母。

[正式用户授权](USER_AUTHORIZATION.md) · [冻结参数](LIVE_MANIFEST.json) · [02-B 评分](../ops-eval-02-b/RUBRIC.md)
