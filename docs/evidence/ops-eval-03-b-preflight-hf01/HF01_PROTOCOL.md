# OPS-EVAL-03-B-PREFLIGHT-HF01 冻结协议

本轮承接 OPS-EVAL-03-B-PREFLIGHT 的 `ACCEPT_WITH_LIMITS`。只允许一次 A-PROTOCOL 的新隔离 Mock Trial，使用 a0321d56 锁定 Runtime。B/C/E 技术准入已获接纳，读取其不可变归档记录本轮主 Agent 的独立静态语义裁决。保持历史程序评分和人审状态，保留原 A 失败以及 C 的初态拦截、采集错误和 Worker 关闭时的原 Run 回读。

- 与上次 A 使用完全相同的冻结题面、知识项目、工具权限、模型配置、30 秒超时与 8 次单题调用上限。新 Trial 使用独立 SQLite Domain/Checkpoint、Session、Run、Grant 及新 Attempt ID。只读原 A 旧台账，无恢复、无备份写回、无重试。
- 复用已修正的 SDK 消息比较、正式 Grant/账本以及真实 MCP 工具的正式执行链。Mock 只替换 HTTP 客户端最内层，Gold 不进入模型输入。对照原始请求字节签名、逐次发送授权、逐次结算、文档发现/比较/原文摘录和持久答案。至少一条本轮实际请求应证明 JSON 参数键序变化的正例，参数值变更等仍拒绝。保留真实原始键序和摘要。
- 正式 Runner 与验收前的模拟模式中严格分离。HF01 真实 Provider 调用、真实费用、生产写入均为 0。任何未知或错误只记录并停止。本轮不运行 B/C/E、D/F、历史真实 Pilot、留出题、浏览器及消融。
- A 程序路径完整时提案范围是 A/B/C/E，各一次，最多 32 次请求，应用总预留 USD 0.193856。A 再次受阻时保存失败并保持 B/C/E，最多 24 次，应用总预留 USD 0.145392。每次输入估算上限 12000、输出上限 2048。两种范围都保持 30 秒请求超时和零重试。付费前由主 Agent 独立验收，用户另行明确授权并重新核对官方路由和价格。AR-04B 保持 HOLD / UNVERIFIED。

[父版冻结协议](../ops-eval-03-b-preflight/LIVE_PROTOCOL.md) · [父版模型和预算](../ops-eval-03-b-preflight/LIVE_MANIFEST.json) · [冻结判据](../ops-eval-02-b/RUBRIC.md)
