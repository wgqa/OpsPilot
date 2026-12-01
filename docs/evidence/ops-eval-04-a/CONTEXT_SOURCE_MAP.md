# 锁定 Runtime 的 Context 路径

Runtime 为 `a0321d568033b0dfdcc40e527d743a698e418761`。审计时核实关键文件 Blob 与开发父提交相同，完整 SHA 见 [冻结摘要](FROZEN_HASHES.json)。

| 环节 | 源码入口 | 对实验的影响 |
| --- | --- | --- |
| 策略和可用输入 | [context_budget_for_model](../../../opspilot/domain/context_engineering.py#L70)、[allocate_context_blocks](../../../opspilot/domain/context_engineering.py#L114)、[chat 分支](../../../opspilot/domain/chat.py#L2018) | `OPSPILOT_CONTEXT_STRATEGY` 缺省 HYBRID。窗口扣输出预留和安全边际，再应用输入上限。正式 Assistant 还为工具、控制等扣实际 reserve。必须报告有效输入与选择/排除块。 |
| 可信当前轮、Task 和用户锚点 | [_prepare_context](../../../opspilot/domain/chat.py#L1655)、[Task 锚点与历史](../../../opspilot/domain/chat.py#L1790)、[块选择](../../../opspilot/domain/chat.py#L2229) | 当前 Run 的受理消息固定为必选。绑定 Task 时先核对同租户 Session、owner 与 TaskBinding，注入可信状态和有效条件，保留创建 Task 和最新正式纠错的原文锚点。锚点是用户输入，当前有效条件是已确认用户要求，当前事实须另有授权 Evidence。 |
| 历史归属与证据 | [User 来源查询](../../../opspilot/domain/chat.py#L468)、[历史答复选择](../../../opspilot/domain/chat.py#L1824) | 用户行受来源 Run、Task 和 Session 约束。答复通过持久 `chat_run_answers → task_runs → messages` 等关联判断归属；普通历史答复附上历史标记，并保留已验证消息、模型尝试和相关来源。 |
| 摘要游标与当前性 | [_summary_is_current](../../../opspilot/domain/chat.py#L889)、[_latest_current_summary](../../../opspilot/domain/chat.py#L1031)、[读取历史](../../../opspilot/domain/chat.py#L1777) | 查询本 Task 或任务外 Session 的有效摘要，检查来源、摘要链和版本。摘要可用时从其覆盖上界之后查询，失效时排除并从原文重建。发现一个切换限制：RECENT 会禁发摘要，但选择历史之前仍可能用当前摘要的游标。同一 Session 内改环境变量会污染对照，必须使用独立初态。 |
| 压缩请求与落库 | [准备 Attempt](../../../opspilot/domain/chat.py#L2443)、[持久化提交](../../../opspilot/domain/chat.py#L2581)、[正式 SDK](../../../opspilot/assistant.py#L2602) | 每次读取旧摘要允许引用与未覆盖前缀，单次最多 6,000 输入，生成最多 1,024（受 Grant 更小上限限制），持久投影目标 512。合并或裁剪可丢信息。压缩用独立的 `CONTEXT_COMPRESSION` 请求结构、无工具 Schema，经正式 Grant 预留、发送许可、结算；来源和摘要链校验后保存，父摘要被替换。 |
| 出站及恢复 | [出站重校验](../../../opspilot/domain/chat.py#L2731)、[共享尝试上限](../../../opspilot/domain/chat.py#L2784)、[Assistant 出站流程](../../../opspilot/assistant.py#L2676) | 压缩和回答共享 3 次 Domain 尝试。正式回答重新构造同预算上下文并比对消息、块和来源，失效就阻止发送。Worker/恢复保留执行状态，可信来源按 Domain 重读。 |

| 配置策略 | 何时触发压缩 | 如何读最终 SDK |
| --- | --- | --- |
| RECENT_WINDOW | 从未生成新摘要 | fresh Session 用近期最多 12 条加必选锚点和当前轮。可再受 Token 预算削减；既有游标的影响见上表。 |
| ROLLING_SUMMARY | 窗口外有尚未处理的合法历史 | 有效摘要是高优先级的可选块，后接真实可见的近期后缀。没有未处理前缀时可直接回答。 |
| HYBRID | 同样存在未处理前缀，且完整预估大于有效输入预算 | 未超限就不触发，继续使用可纳入的原文与已有合法摘要。超限时可能与 ROLLING 的最终出站内容等价。 |

预算先保证必选块。历史摘要、近期消息、外部指导等属于可分配块；来源失效、输入上限、压缩前缀不可容纳和尝试耗尽都应分别从 Manifest、错误状态、Cursor、Ledger 与 SDK 判断，不依据配置字符串给策略命名。当前 Q1 无订单和 Task，保留三组一致的空业务状态与空 Memory。Task 当前性取证来自源码和既有负例，适用范围区别于新 Mock。 [Q1 逐代验证](mock_raw/CAPTURE_VERIFICATION.json)
