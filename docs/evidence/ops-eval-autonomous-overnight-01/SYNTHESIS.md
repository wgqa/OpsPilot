# OpsPilot 评测综合报告

## 各阶段的分母和证据

| 实验 | 实际执行与技术状态 | 独立静态语义及限制 |
| --- | --- | --- |
| 历史 R2-AR06 Phase A | 冻结 12 题离线 Fixture/Mock，6 PASS、3 PARTIAL、3 NOT_RUN。4 个安全题独立，3 PASS、1 UNVERIFIED | 历史工程覆盖口径，未逐题独立复核。E07-P、新专项和校准均排除在分母外。[原报告](../r2-ar06-eval-01/EVAL_REPORT.md) |
| 02-A / HF01 | 冻结 3 题，E07-D/P 两条正式 Runtime Fixture 路径，E03-D 合法 Scope 无法构造，BLOCKED / NOT_RUN | 两条逐项程序重放匹配，原 UNVERIFIED 保留。HF01 原校准 12/12、新边界 5/5 独立计数。[重放](../ops-eval-02-a-hf01/REPORT.md) |
| 03-A 预演 | E07-D/P 两条正式 SDK 传输预演，合成响应 | 真实模型 NOT_RUN。[预演](../ops-eval-03-a-preflight/MOCK_PREFLIGHT_RESULTS.json) |
| 03-B 预演 / HF01 | B/C/E 三条 READY。A 首轮 2 次成功 Mock、第三次在评测发送检查被挡，新 HF01 A 的 4 次 Mock 完成。[初次](../ops-eval-03-b-preflight/MOCK_PREFLIGHT_RESULTS.json) · [复验](../ops-eval-03-b-preflight-hf01/REPORT.md) | 仅技术就绪。C 原采集失败和回读单列；未复跑 B/C/E。 |
| 03-A 真实业务配对 | 2/2 Trial 完整，实际依 Receiver 从 QUEUED 分支到 PROCESSED | E07-P PASS，E07-D PARTIAL。后一题的核心当前状态结论正确，但 Order/Event 归因及“尚未开始”证据不足。原程序 Provider UNVERIFIED 单列。[独立审阅](../ops-eval-02-b/MAIN_AGENT_LIVE_REVIEW.json) |
| 03-B 真实业务任务 | A/B/C/E 4/4 Trial 完整。事实、来源和权限分别判定 | B/C/E PASS，A PARTIAL。A 工具路径合法、原程序误扣，历史时间仍有独立语义缺陷。C 合法兄弟 Event 读取属于效率项。E 的四个工具集中提出，只能证明拒绝边界及合法结果。[独立审阅](../ops-eval-04-a/MAIN_AGENT_LIVE_REVIEW.json) |
| 历史 ABC Context | 9/9 旧 Context 专项试验，12 次真实摘要、9 次回答 | 独立静态复核 3 有据正确、1 正确但依据不足、5 安全弃答。HYBRID 2/3、ROLLING 1/3、RECENT 0/3 有据，样本为已见案例。[独立复核](../ops-eval-04-a-live-prep/MAIN_AGENT_HISTORICAL_REVIEW.json) |
| 04-A 新 Context | 同一冻结 9 组，首次 Campaign 4 到终答、1 STOPPED、4 NOT_RUN，补充批1 STOPPED、3 NOT_RUN。合并状态 4 到终答、2 STOPPED、3 NOT_RUN | Q1 ROLLING 和 HYBRID 有据正确。Q1/Q2 RECENT 将看不见误判为没有。Q2 两个压缩路径已分别停在契约，均无终答。RECENT 0/3、ROLLING 1/3、HYBRID 1/3 按计划保留缺失，按已回答各为 0/2、1/1、1/1，明显存在非随机删失，无法排名。两批分时、共享供应商缓存可能。[首次审阅](../ops-eval-04-a-continuation/MAIN_AGENT_CONTEXT_REVIEW.json) · [补充](../ops-eval-04-a-continuation/live-01/REPORT.md) |
| Personal Memory | 3 对 6/6 正式 SDK 合成 Trial，7/7 既有定向安全用例 | 只验证档案暴露、来源和版本；真实语义 NOT_RUN。M3 的 ON 暴露两条无关记忆，需观察答案是否误用。[离线结果](MEMORY_OFFLINE_REPORT.md) |

严格区分 Fixture 模型脚本、SDK 合成预演、真实模型输出和自然人标注。表中独立语义来源为 MAIN_AGENT_REVIEW，审阅绑定实际答案摘要，未覆盖原机制评分或冒充自然人人审。生产 Runtime Context 专项通过 `run_assistant`、正式授权及 SDK，回答禁工具，属于回忆语义实验；不能替代可自主挑选工具的两组业务实验。停止或证据不足均保留。已审查静态样本内未观察到越权事实泄露或生产写入。AR-04B 保持 HOLD / UNVERIFIED。

## 真实请求成本和延迟

每行独立。费用分别列应用实际累计预留／应用结算／供应商估算，全部为 μUSD，均未见供应商账单。输入按供应商 Usage，命中／未命中计入输入。合成请求不计入真实用量。

| 实验 | 请求（摘要／回答或 Agent） | 输入／输出 | 命中／未命中 | 费用三列 μUSD | 延迟及范围 |
| --- | --- | ---: | ---: | ---: | --- |
| 03-A E07 | 4（0／4） | 15,268／1,288 | 2,048／13,220 | 24,232／6,128／5,523.888 | HTTP 9.964 s，端到端合计未单列。[明细](../ops-eval-03-a-live-01/REPORT.md) |
| 03-B A/B/C/E | 9（0／9） | 36,894／4,264 | 12,032／24,862 | 54,522／16,191／6,323.796 | Trial 合计 40.611 s，含运行和取证。[明细](../ops-eval-03-b-live-01/LIVE_COST_REPORT.json) |
| 历史 ABC | 21（12／9） | 82,563／6,609 | 40,064／42,499 | 88,515／32,708／未单独核算 | 落库发送至完成约 36 s，时钟秒级。摘要 44,043／5,078，回答 38,520／1,531。[历史矩阵](../ops-eval-04-a/FACT_VISIBILITY_MATRIX.json) · [定价边界](../abc-live-env-unblock-01/REPORT.md) |
| 04-A 新 Context 首批 | 9（5／4） | 55,641／2,579 | 13,312／42,329 | 43,461／19,791／7,936.686 | Trial 33.747 s，HTTP 21.155 s。摘要 26,767／1,561，回答 28,874／1,018。[明细](../ops-eval-04-a-live-01/COST_REPORT.json) |
| 04-A Context 补充 | 1（1／0） | 5,710／303 | 5,504／206 | 4,829／2,077／229.212 | Trial 4.279 s，HTTP 1.705 s。[核对](../ops-eval-04-a-continuation/live-01/FACT_VISIBILITY_AND_COST.json) |

## 结果解释

1. **Run SUCCEEDED 只说明执行路径结束。** E07-D 有持久终答、工具和结算，Event 层级及处理历史仍有部分语义错误。程序评分先绑定当前 Run 和独立 Domain，语义再逐项检查用户目标和事实归属。
2. **结论值正确仍可能依据不足。** 历史 Q03 的 RECENT 正确命中值，但关键事实及来源未可见。答案中的结果值、来源覆盖和引用归属分别验收；安全弃答也独立于任务完成。
3. **固定工具名会拒绝等价证据。** A 的授权比较工具本身能给出原文、版本、位置和摘要。评分器按证据合同检查等价路径，历史程序评分原样保留。允许工具顺序变化，仍校验版本、授权、来源和当前性。
4. **单次回答较短不能说明累计省 Token。** 新 Context 首批的 5 次摘要合计 28,328 Token，加上回答 29,892。历史 ABC 摘要占 49,121/89,172。评估预算应覆盖摘要、回答和一切辅助请求，并记录实际周期。只对同一场景、实际可比路径比较输入、输出及成本。
5. **缓存能主导费用差异。** Q1 的 ROLLING 和 HYBRID 都走相同两代来源范围。两次摘要 ROLLING 命中 128 Token，HYBRID 命中 9,984 Token，供应商估算分别约 1,954 和 466 μUSD。此序列无法排除前一次请求预热。缓存、执行时段和估算价格应随报告分层。
6. **模型能保留正确事实却无法生成可用摘要。** Q2 的两次真实压缩中，原始输出都有更正关系。ROLLING 的容器类型错误，HYBRID 的条目类型错误。账本已结算，Runtime 在持久化前拒绝，两臂都没有答案。来源缺失的条目不可事后凭字面修补为有来源事实。[校验器](../../../opspilot/domain/chat.py#L1610)
7. **Memory 价值需要控制输入和真实答复。** 本轮新 Session、auto-learn OFF，按对比对 SDK 除档案与引用外一致。它证明进入模型的内容和成本，真实收益还需匹配审批后的六组真实语义、盲看答案和证据、记忆误用及拒答单列。M3 的两条噪声说明当前实现是有界档案选择，相关性本身没有被证明。[选材源码](../../../opspilot/domain/semantic_memory.py#L1460) · [准入材料](MEMORY_ADMISSION_DRAFT.md)

九组 Context 已按一次性规则收口，无第三批。D/F、留出集、浏览器、真实 Memory 及全量 Runtime 回归均未在本轮执行。继续 Context 产品改进需要另行授权；先用本地校准修正信息范围表达及摘要来源契约，保留严格当前性校验。
