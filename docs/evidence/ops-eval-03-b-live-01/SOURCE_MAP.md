# 源码与准入证据

| 项 | 证据 |
| --- | --- |
| 用户授权、冻结范围与价格 | [授权原文](USER_AUTHORIZATION.md)、[Manifest](LIVE_MANIFEST.json)、[冻结索引](FROZEN_HASHES.json)、[价格](PRICE_SNAPSHOT.md) |
| A Mock 审阅及 B/C/E 准入 | [本轮 A 独立审阅](MAIN_AGENT_A_REVIEW.json)、[父版结果](../ops-eval-03-b-preflight-hf01/HF01_RESULTS.json)、[原 B/C/E 审阅](../ops-eval-03-b-preflight-hf01/MAIN_AGENT_MOCK_REVIEW.json) |
| 正式执行 | [入口及实际 HTTPS 适配器](run_campaign.py)、[复用 Assistant API/Worker/Grant/准备与采集](../ops-eval-03-b-preflight/run_mock_campaign.py)、[原用发送器](../ops-eval-03-a-live-01/live_transport.py) |
| 发送约束 | [CaseSendChecks](../ops-eval-03-b-preflight/transport.py)、[激活与 Grant](../ops-eval-03-b-preflight-hf01/live_entry_check.py)、[冻结 Runtime Ledger](../../../opspilot/domain/assistant_runtime_grant.py) |
| 评分与费用 | [仅文本读取](score_campaign.py)、[同版本 Provider 兼容判据](../ops-eval-02-b/PROVIDER_ID_COMPATIBILITY.md)、[空结果记录](RESULTS.json)、[未执行费用](COST_REPORT.json) |
| 准入实测 | [候选身份](SEND_READINESS.json)、[零付费检查](raw/pre-send/exact_sha_candidate.json)、[实际拒绝日志](logs/refused.log)、[21 项测试](logs/tests-final.log)、[原始字节索引](RAW_SHA256.json) |

Runtime 实验只加载原冻结 user turns 与程序设定，事后评分才读取原 Gold。SDK 发送器对拍原始请求、最近正式调用、源消息上下文和工具 Schema。A 不伪造 Binding。E 仅识别已验证的同 Run 受限工具拒绝，也允许直接拒绝后的合法调查。无法可信核验的上下文和结果按执行链路异常保留，整个 Campaign 停止，评审时单独归因。结果和原始请求目前均未执行。原 C 采集失败、同 Run 回读和 A 旧 UNKNOWN 保持在父版。
