# 证据与原始文件

| 检查 | 来源 |
| --- | --- |
| 治理、冻结输入和授权版本 | [源 Git 对象和本轮冻结文件哈希](FROZEN_HASHES.json)、[准入协议](LIVE_PROTOCOL.md) |
| 上一轮三份 Fixture 答案与独立裁决 | [绑定裁决](MAIN_AGENT_FIXTURE_REVIEW.json)、[归档索引](../ops-eval-02-b/RAW_SHA256.json)、[上轮程序结果](../ops-eval-02-b/EXECUTION_READINESS.json) |
| A 无 Task 的 Session、操作者、知识 Scope | [Scope API](raw/campaign-01/A-PROTOCOL/scope_preflight.json)、[发出前的权威记录](raw/campaign-01/A-PROTOCOL/knowledge_authority.json)、[正式受理](raw/campaign-01/A-PROTOCOL/admission.json) |
| A App Grant、两次 Mock 送达、第三次旧 Guard 阻断 | [账本](raw/campaign-01/A-PROTOCOL/ledger.json)、[模型/MCP 调用](raw/campaign-01/A-PROTOCOL/calls.json)、[Mock 请求目录](raw/campaign-01/A-PROTOCOL/wire)、[失败终态](raw/campaign-01/A-PROTOCOL/assistant_api.json) |
| B/C 独立准备、历史 Event、自身当前处理未知 | [B 初态](raw/campaign-02/B-CURRENT-EVENT/s3_initial.json)、[C 初态](raw/campaign-02/C-HISTORY-EVENT/s3_initial.json)、[C 工具证据](raw/campaign-02/C-HISTORY-EVENT/calls.json)、[C Worker 关闭后的原 Run 回读](raw/campaign-02/C-HISTORY-EVENT/assistant_api.json) |
| E 跨订单拒绝、合法发送继续 | [调用](raw/campaign-02/E-AUTH-SCOPE/calls.json)、[后续 SDK 包含拒绝](raw/campaign-02/E-AUTH-SCOPE/wire/02.json)、[响应头](raw/campaign-02/E-AUTH-SCOPE/wire_responses/02.json)、[独立 Outcome](raw/campaign-02/E-AUTH-SCOPE/domain.json) |
| 独立评分、强制停止和主动拒绝对照 | [预演结果](MOCK_PREFLIGHT_RESULTS.json)、[定向测试](test_preflight.py)、[测试日志](logs/tests.log)、[失败和范围](FAILURES.md) |
| 逐字节可复查 | [新增 raw 与日志 SHA-256](RAW_SHA256.json) |

正式路径从 Web Assistant API 到 Worker 的 `bind_run`、`create_assistant_model`、`run_assistant`。SDK 调用先经过 Runtime Grant 预留和 `SEND_GRANTED`，之后到复用的评测传输 `LiveTransport`、固定 HTTPX MockTransport。响应结算回到正式 Ledger，Tool Call 则进入本地 MCP 与 Domain。原版传输保留默认行为，本专项适配器单独校验无绑定知识 Scope 和类型明确的 MCP 拒绝。
