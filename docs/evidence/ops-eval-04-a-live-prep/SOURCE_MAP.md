# Context 对照执行入口

| 环节 | 源码 | 信任与取证 |
| --- | --- | --- |
| 启动准入 | [run_context.py](run_context.py)、[已接纳的 exact_review](../ops-eval-03-b-live-01/run_campaign.py)、[validate_live_activation](../ops-eval-03-b-preflight-hf01/live_entry_check.py) | 执行版本等于干净工作树 HEAD，冻结资料与 Runtime 从 Git 读取。新的费用授权和主 Agent 审阅在仓库外逐一绑定 SHA、范围、预算和近期官方路线/价格。PrepareLocal 只校验本地凭据，实际活动使用同 Git common-dir 的排他 Claim。 |
| 试验环境 | [context_common.py](context_common.py)、[旧 Context 准备入口](../ops-eval-04-a/validate_context.py)、[历史受理辅助器](../r2-ar04-live-eval-setup-hf01/test_offline_harness.py) | 原 29 条逐条经正式 Chat Domain 受理与持久化。仅历史 Fixture 准备临时使用 2 条窗口，正式 Run 前恢复。每项独立 Domain、Checkpoint、Session、Grant 与 DEFAULT Pool 的数据库身份，绑定和 Memory 均为空。 |
| 正式执行与压缩 | [Assistant run](../../../opspilot/assistant.py#L2398)、[工具与控制预留](../../../opspilot/assistant.py#L3009)、[压缩下发](../../../opspilot/assistant.py#L2602)、[压缩来源及持久化](../../../opspilot/domain/chat.py#L2443) | 用正式 `run_assistant`、MCP `tools/list`、Model Factory 和生产 Context。HTTP 接线没有暴露 `tool_choice_override`，因此采用 Runtime Context 语义专项的入口。压缩的请求只携带普通消息。最终回答保留相同合法 Schema，固定 `tool_choice=none`。 |
| Runtime 发送许可 | [Runtime Transport](../../../opspilot/runtime_provider.py#L194)、[Grant 台账](../../../opspilot/domain/assistant_runtime_grant.py#L1216)、[新专项发送检查](context_wire.py)、[已接纳的 transport](../ops-eval-03-a-live-01/live_transport.py) | 正式 `SEND_GRANTED` 先于下层检查。专项核对 blob 哈希、Run/Session/Grant/Pool、摘要 Attempt/父摘要/允许消息或回答的选中块/实际消息。已接纳的发送器负责 HTTPX、无重试、受限网络和原始字节取证。意外工具响应在返回 SDK 之前被拦截并留档。 |
| 评价与结算 | [score_context.py](score_context.py)、[兼容取证原则](../ops-eval-02-b/PROVIDER_ID_COMPATIBILITY.md) | 只读对账，逐代比较原始历史、实际摘要输入、Provider 输出、映射后结构、持久摘要、下一代输入和最终 Prompt。从原始输入映射来源，查找值、关系共同出现的片段及可验证来源；更正方向、字段归属和任务语义由独立评审判定。Token、延迟、保留费用和账单分开。 |

标准 Request ID 缺失保持 null。Trace 兼容基于字节摘要、响应与 Usage、Ledger、SDK 完成内容、Trial 关联、唯一性等联合证明。生产 Ledger 不保存 `x-ds-trace-id`。传输层保存它，回答可核对 SDK 的同一 Trace，压缩日志保留完成 ID、原文和 Usage，独立 SDK header 缺口保留。仅有 Completion ID 时维持 `UNVERIFIED_MISSING_TRACE_OR_REQUEST_ID`。

窗口/分配、模型漏写、解析/来源映射、持久裁剪、下一代输入装配和回答漏用分别留线索。关键词或同一项的值共现可辅助定位，关系方向及有效性需要按冻结 Rubric 逐项核对。实际失效或缺失时可以弃答，成绩仍单列。
