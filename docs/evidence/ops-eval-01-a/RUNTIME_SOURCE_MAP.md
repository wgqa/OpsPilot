# 正式运行链路到 Outcome

以下定位以 `a0321d568033b0dfdcc40e527d743a698e418761` 为准。首条路径由本轮 J1/J2/J3 的 API、Worker、MCP 和持久 Trace 验证。语义来自 Fixture。Investigator、受控交接、Provider 及浏览器路径本轮只读检查或引用历史证据。

```text
POST /api/sessions/{id}/assistant/messages
  -> write_user / require_task_reader / get_s3_binding（已绑定时）
  -> admit_task_message(..., assistant_core=True)
  -> Command / Message / task_runs / outbox
  -> Worker claim_task_run / _dispatch_run / Assistant register record
  -> run_assistant -> _prepare_assistant_context -> _prepare_context
  -> if needed: compaction Attempt and source recheck, then chat attempt
  -> create_agent(..., middleware=[Loop], checkpointer=AsyncSqliteSaver)
  -> Loop.awrap_model_call -> model response -> Loop.awrap_tool_call
  -> MCP stdio -> authorized Knowledge/Skill or Domain -> Observation/Evidence
  -> next model step / stop -> complete_chat_attempt -> stored message and links
  -> visible answer / read-only facts

Formal investigate, approval and handoff use separately admitted Domain commands
  -> Worker _process_run_inner -> run_investigation -> evidence + Gate
  -> verified diagnostic / handoff receipt, or trusted approval -> Intent / Ledger / Receipt
```

| 模块 | 入口和实际调用者 | 触发、Trace/持久证据与边界 | 切换和缺口 |
|---|---|---|---|
| Session、Run 与任务归属 | `web/app.py:737 post_assistant_message`、`:763 assistant_order` → `domain/task_control.py:admit_task_message,create_task_with_initial_run` → `web/worker.py:524 _dispatch_run`。普通 `/messages` 在 `:713`，可分流到旧 Chat 或更新分类。 | session owner、tenant、已注册 Assistant Run 决定入口。关联 `command_id/source_message_id/run_id/task_id/control_revision`，公开 context/runs/messages 可核对。 `assistant_order` 是先由用户受理的可信绑定。 | 不用前端状态或 Fixture 标志代替真实受理。J1 无 Task，J2 经受理绑定，J3 拒绝越租户。 |
| Context 与当前条件 | `domain/chat.py:485 _scoped_user_message, :1655 _prepare_context`，由准备 attempt、压缩、`Loop.context` 调用。 `task_conditions.py:current_conditions` 与 `condition_review.py:reserve_review/settle_review` 进入追加的发现/确认支路。 | 按真实 Command/Run 来源过滤，选当前消息、历史、Summary、工作状态、记忆和当前条件。 `selected_message_ids, summary_refs, memory_refs, context_budget, context_blocks, excluded_sources`；SDK 请求在 P0 MockTransport 有证据。不存在授权的条件分类器时记录明确不可用。 | Context 可选 `RECENT_WINDOW / ROLLING_SUMMARY / HYBRID`，工作状态与权限不能关。独立旧选材和真实 SDK 证据区别输出。 |
| 压缩 | `assistant.py:2602 _prepare_assistant_context_impl` → `chat.py:2443 prepare_chat_compression_attempt` → `:2540 assert_chat_compression_sources_current` → 模型 → `:2581 complete_chat_compression_attempt`。 | 有可压缩旧材料且策略/预算触发。记录 `context_compression_attempts` 的 prompt/dependency digest、序号、Usage、状态和 `context_summaries` 的代际。失效则重新装配，不能拿历史回答作当前事实。 | `RECENT_WINDOW` 是有界替代策略。可做同预算端到端对比。历史 E09 的无效 JSON 已留存，当前真实语义未重测。 |
| Personal Memory | `domain/semantic_memory.py:1460 personal_memory_context` 由 `_prepare_context` 调用。 `assistant.py` 内 `memory_remember` 只保存当前用户明确允许的逐字内容。 `web/worker.py:618` 附近执行可选的归纳任务。 | owner、source digest、活动版本、撤销/过期、选用记录和 prompt memory refs。 `_assert_memories_current` 在发送/恢复前重核。自动归纳来自符合条件的普通会话，不是 Task 条件。 | 独立用户 recall/learning 设置。只测读取收益时冻结写入和归纳，单独核对抑制旧派生文本的副作用。 |
| Episodic / 项目 Semantic Memory | `chat.py:394 _current_memories` 和 Investigator 的 `load_investigation_context`、`investigator.py:1432` 附近的再验证。对应 `domain/episodic_memory.py` 和 `domain/semantic_memory.py`。 | Task/项目权限、来源与可信结果约束；准入仅作方法提示。记录 memory ID、版本、scope、include/exclude reason。E10 是项目 Semantic，M3-01 是 Episodic。 | `assistant_memory_enabled_for_experiment` 的 ON/OFF 限 AR-04C 版本化实验，普通 Assistant 默认开启该选择逻辑。当前没有统一、干净的三类 Memory 消融。 |
| Knowledge、Skill | `assistant_mcp.py` 的 `search_project_knowledge/list_scoped_protocol_documents/compare_scoped_protocols/read_scoped_protocol_excerpt/load_protocol_upgrade_skill` → `domain/assistant_knowledge.py` 和 `scoped_protocol_comparison.py`。 | 模型选择已暴露工具，Domain 校验项目授权。J1 记录实际 `assistant_calls.request/result`、source refs 与 diff。方法提示与实际部署版本分开。 | AR-03 material 专用 Skill OFF 受实验身份约束。普通产品没有全局等价开关。 |
| Loop、Middleware、MCP | `assistant.py:1450 Loop(AgentMiddleware)`、`:1957 awrap_model_call`、`awrap_tool_call`、`:3057 create_agent`。工具适配以可信 Run/actor 建 stdio session。 | 每轮重建当前 prefix，保留同 Run AI/Tool 配对。model 账本有 request digest、选中来源与工具投影，MCP 有调用、状态、result/evidence/observation ID。已绑定 J2 的 Delivery/Receiver 是真实本地 MCP 调用。 | 用观察对照评估语义选择。Fixture 切换选择路径只是程序覆盖，不能证明自主决策收益。 |
| Checkpoint、恢复、取消 | `assistant.py:3056` 用 SQLite saver，未完成模型结果经账本恢复；`domain/task_control.py:1618 abort_task, :1832 resume_task_run`，Worker slot/epoch 和 LangGraph thread 区分。 | 旧已绑定历史和当前性在 graph 恢复前重验。读取中断后的 attempt 与 action 分开对账。信号和取消分支记录 interrupted/blocked/unknown，Checkpoint 无权替代 receipt。 | 无通用暂停/切换开关用于公平实验。记录实际恢复方式。AR-04B 的旧客户端退出停滞保持单独。 |
| Runtime Grant、Budget | `worker._dispatch_run` 可调用 `domain/assistant_runtime_grant.py:bind_run`。 `reserve_dispatch`、`claim_send`、`require_stored_response` 与 HTTP transport 状态协同。 `context_engineering.py:context_budget_for_model` 与 Run 执行预算并存。 | 明确 Runtime 授权、当前配额、输入/工具/调用次数。Trace 区分 send permit、stored response、UNKNOWN、绝不能凭 fixture token 算钱。超预算 Stop 与业务结论分开。 | 测试工厂可以注入 Fixture。关真实 Provider 是测试模式，禁止把它当 A/B Memory 隔离开关。 |
| Evidence、持久回答、Outcome | `domain/assistant.py:sources_current,history_sources`，`chat.py:complete_chat_attempt`。 `worker._process_run_inner` 才进入 `investigator.py:build_investigation_graph`。审批与交接走单独 API 和 Domain。 | 回答、Tool Observation、Evidence、TaskControl、Approval、ActionIntent、Ledger、Handoff/VerificationReceipt 都有独立来源。只读 Assistant 不能凭文本收尾业务。J2 为同 Event 的只读观察，未生成诊断/工单。 | 评分器读当前 Domain/真实服务结果，Run=SUCCEEDED 仅表示执行状态。S2 权限授予未开放。 |

源日志与聚合没有覆盖所有传输情况。生产 Provider 的最终请求、实际授权、真实重试以及浏览器显示本轮均未执行。
