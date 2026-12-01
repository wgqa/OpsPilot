# 下一轮真实入口准备

本轮提案为 A/B/C/E 的技术准入，付费授权为 USD 0。新增检查函数不构造 HTTP 连接。本轮唯一执行器是 HF01 的 A Mock，需显式注入 `httpx.MockTransport`。没有读取真实凭据，没有启用新的多场景真实 CLI。

| 需求 | 已有落点与本轮准备 |
| --- | --- |
| 真实入口和模拟分离 | 复用 [03-A one-shot Runner](../ops-eval-03-a-live-01/run_live.py) 独占 Claim、精确 SHA 和正式 SDK 工厂模式。其旧入口绑定 E07-D/P，不能承载本轮新题或复用旧付费授权。此后只在新授权入口使用 [LiveTransport](../ops-eval-03-a-live-01/live_transport.py) 的真实 HTTPX 分支，零重试，不接管 Mock 入口。 |
| 案例发送检查 | [CaseSendChecks](../ops-eval-03-b-preflight/transport.py) 从 Mock 外壳中提取原有检查，供未来真实适配器与 LiveTransport 组合。检查 A 无绑定的可信 Session/Actor/Knowledge Scope、E 唯一可识别的正式拒绝、请求参数 JSON 同值和消息来源。CandidateTransport 仍只接受 MockTransport。 |
| 发送前的授权和执行身份 | [非发送检查](live_entry_check.py) 提供 scope、精确执行 SHA、授权原件摘要、Manifest SHA、上限和新授权有效期核对，再与主 Agent 核验的 readiness 和本机配置对拍。凭据摘要只留本地。下一轮入口须用实际 Git HEAD、冻结 Manifest 原始字节和经过核验的用户授权原件构建身份，原件的 SHA 由调用方计算，授权状态不能由配置文件或模型提供。 |
| 请求级 Grant | 正式 Worker 继续使用 Runtime Grant 的 `bind_run` 与 `SEND_GRANTED`。本轮新增离线可测试的 Grant/Pool 对账函数，对比 Run、Session、源消息、Task（可为 null）、Authority、Grant 版本、计费版本、模型与逐次/逐题上限。下一轮调用须放在独占一次性 Claim 成立之后及实际发送之前。 |
| 停止语义 | SDK 保留 30 秒和零重试。请求后必须复核状态、Usage、模型和工具归属。未知发送/结算、Usage 超界、权限失败或无可信来源的结果都终止后续请求。E 的合法拒绝是唯一已验证允许继续的特定正式 MCP 错误。 |
| 费用与留痕 | Mock 模拟结算独立列为 `synthetic_settlement_microusd`。真实运行要按真实响应 Usage/缓存明细与实际 Ledger 分开报告应用预留、应用结算、基于官方费率的估算和供应商账单确认值。缺 Usage 或供应商账单分别标 UNKNOWN 或未核验。保留标准 Request ID 原值、SDK/传输追踪 ID、请求和响应原文摘要，剔除 Authorization、Cookie 和凭据。 |

集成顺序是冻结候选 SHA 后获取本轮之后的新用户授权，匹配独立 readiness，落地一次性 Claim，逐题创建独立 DB、Checkpoint、Session 与 Grant，再使用正式 Assistant API 和 Worker。真实出站前应用预算、来源、安全及权限由正式 Runtime 和评测发送器共同校验。当前准备只验证这些检查函数及四题 Mock 证据，真实凭据、网络、供应商计费和下一轮入口的一次性激活均未执行。
