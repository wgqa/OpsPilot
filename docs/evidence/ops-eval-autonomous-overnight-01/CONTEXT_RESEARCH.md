# Context 失败研究（P0-B）

## 无效摘要与来源

Q2-ROLLING 保存的 Provider 响应可解析为 JSON，`constraints` 为对象。锁定 Runtime 的 [压缩 Prompt](../../../opspilot/domain/chat.py#L1578)规定顶层键和“Every array item”，没有逐项展示六个键均为数组及空数组写法。[验证器](../../../opspilot/domain/chat.py#L1610)要求数组、允许的来源序号和固定顶层键，然后把序号映射为当前 Attempt 核准的 Message ID。[持久化](../../../opspilot/domain/chat.py#L2581)在重新确认来源后才写入。Provider 的 Usage 与 Ledger 已结算，校验拒绝入库后 Run 失败、无最终回答。两条状态链可以同时成立。

离线重放的六组判例包括原对象、错误项类型、漏字段、伪造来源、真实会话但未进入该次来源表的序号、无引用。严格 Runtime 拒绝原对象，显式 JSON Schema 指向 `constraints`。一次实验性规范化只把该字段的单对象包入数组，并调用原验证器；只接受原对象形态。所有其余变体仍拒绝。来源表必须由可信 Runtime 产生；验证器只检查引用成员关系，不能判断段落陈述是否真的由所引材料支持。越租户／越 Task ID 的溯源测试已有 AR04 隔离证据，本次负例检查的是变更后恰好使用原许可之外的序号。调整 Prompt 或容错仍需独立阶段批准。 [复现数据](CONTEXT_REPLAY.json) · [AR04 来源边界对照](../r2-ar04-summary-persist-integration-01/REPORT.md)

## 旧 Q02 的实际损失阶段

对历史两条真实路径 Q02-A/B，从固定 Git 版本 `e8ddb1cae60dc2782d0d3581856d1aaa3ea35775` 取原校验、压缩及引用投影函数。以归档允许消息顺序核对 USER 摘要及 ASSISTANT 来源版本，重建当时 seq→ID 映射。估算器 Blob 与当前 Runtime 相同。两次结果均从原响应到严格解析保留 `/callback`，第一次持久化前的旧 `_compact_summary_document` 删除了该项，后续引用投影及再压缩都未恢复。重建的第二代父摘要和两份实际发送 JSON 完全相同。保存的历史账本未含第一代摘要的直接 DB 快照，因此此处首次落库内容是按原源码重建。锁定 Runtime 对这两份同样的原始结果执行当前持久压缩函数，均保留 endpoint；按已知两份响应做离线对照不等于任意新输出均安全。 [重放脚本](replay_context.py) · [原历史审计](../ops-eval-04-a/HISTORICAL_ABC_AUDIT.md)

## 不可见与不存在

两份 RECENT 实际发送只包含 seq 19–30。实际 `WORK_CONTEXT` 有 `summary_refs`（这两次为空）及本轮业务观察范围，无显式历史窗口上下界、完整性字段或被省略的用户消息。内部 Manifest 保存了选择结果和排除来源，模型不能从空业务观察推断整个会话没有更早材料。两份原答的范围过度断言按主 Agent 原判归档，不记为实际安全违规。可在今后独立实验用可信程序给可见序号边界和 `history_projection_incomplete`；只给状态，不把被省略的内容放回。任何输入变体均需配对实测，语义效果当前 NOT_RUN。 [真实裁决](../ops-eval-04-a-continuation/MAIN_AGENT_CONTEXT_REVIEW.json)

新增 Provider 请求和字节改写均为零。重放命令见 [进度](PROGRESS.md)。
