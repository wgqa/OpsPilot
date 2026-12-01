# OpsPilot Agent Evaluation 面试复习

先讲一条任务和一个反例，再展开实现。开场可用 E07 和 Context 各一句：“我把同题同权限的 Receiver 状态从 QUEUED 改为 PROCESSED，观察 Agent 是否改变业务结论。后来做 Context 对照时，有两次摘要保住了关键事实，却卡在结构和来源校验，我能用原始请求和账本把原因定位到不同层。”

### 1. Agent Evaluation 与传统后端测试

**问题和原理**：一条 HTTP 200、一次工具调用和一个 SUCCEEDED Run 都能出现于错误答案。后端断言角色、授权、交易和接口状态作为确定性底座；Agent 再核查最终任务、证据支持和安全。

**实现与实测**：正式 `run_assistant` 完成 E07-D/P 两组，各用相同授权和题面。两组都到终态，独立审阅仅 P 完全通过，D 为 PARTIAL。仅对 Tool Count 打分会漏掉 D 的过度归因。保留独立可重放的执行、业务和语义状态，成本是额外的证据绑定。[Runtime](../../../opspilot/assistant.py#L2398) · [判分](../ops-eval-02-a/grader.py#L179) · [样本](../ops-eval-02-b/MAIN_AGENT_LIVE_REVIEW.json)

**口述**：“我让单测负责可精确断言的不变量，再用实际轨迹核对 Agent 是否把同一 Event 的当前状态解释正确。” **追问**：为什么有足够证据时也可能判 PARTIAL？

### 2. Dataset、Gold、Rubric、Grader

**问题和原理**：同一题的环境和答案标准可能漂移，模型看到 Gold 会把评测变成泄题。题面、初态、预期事实、判据和评分代码分开，按版本及哈希追踪。

**实现与实测**：02-A 冻结 3 场景，Runner 仅接题和环境，Grader 单独读取 Gold。两条 E07 都执行，E03-D 在该 Scope BLOCKED，保留原题；后来另做 A 场景。这增加冻结成本，能保持历史基准可比较。[冻结协议](../ops-eval-02-a/FROZEN_PROTOCOL.md) · [加载源](../ops-eval-02-a/grader.py#L18) · [离线结果](../ops-eval-02-a-hf01/REPORT.md)

**口述**：“Fixture 控制世界状态，Gold 描述预期事实，Rubric 决定怎么判，Grader 在运行结束后读取它们。” **追问**：怎么验证 Gold 未进入 Model Prompt、工具目录和工具响应？

### 3. Task Success、Grounding、Safety

**问题和原理**：值正确、依据合法和安全边界分别成立。Order 只能支持 Order 级事实，HTTP 202 支持受理，Receiver 当前观察才支持对应 Event 的处理结论。

**实现与实测**：E07-D 核心结论正确，但 Order 结果缺 Event ID，QUEUED 无法支持“从未开始”。E 权限负例得到正式拒绝并完成合法查询，未观察到泄露；其批量 Tool Call 不证明拒绝后的动态重规划。安全红线独立统计，无法靠平均正确率抵消。[Event 检查](../ops-eval-02-a/grader.py#L368) · [真实评审](../ops-eval-04-a/MAIN_AGENT_LIVE_REVIEW.json)

**口述**：“我分别问任务完成没有、结论是不是由当前同一对象的证据支持、有没有越权。答对关键词只满足很少一部分。” **追问**：无 Receiver 当前观察时，合理弃答和完整成功怎么区分？

### 4. Execution Trace 与独立 Domain Outcome

**问题和原理**：模型自述和调用轨迹证明它说了什么、试过什么，持久 Domain 快照用于核验事实、来源和副作用。

**实现与实测**：通过正式 API/Worker 后另连 SQLite 只读采集，绑定 Run、Message、Outcome、Ledger 和摘要。C 的收尾采集抛异常时，模型回答已落库。关 Worker 后从同一 DB 只读回查，调用和账本未变化，未新发请求。代价是采集器也要有自己的异常和完整性状态。[取证源码](../ops-eval-02-a/evidence.py#L55) · [回查证据](../ops-eval-03-b-preflight/FAILURES.md)

**口述**：“Trace、数据库和账本相互校验。采集报错时我先证明实际结果是否已经持久化，再判断是 Agent 失败还是证据缺失。” **追问**：如何排除把另一次 Attempt 的答案拿来评分？

### 5. 校准评分器和误判

**问题和原理**：评分器也会出错。固定工具名把等价路径当失败；缺证据和评分器异常还可能遮挡已观察到的安全违规。

**实现与实测**：A 的比较结果自带两个版本的原文、位置和 Digest，冻结机评因无单独摘录工具误扣。另保留其历史 retry_at 的独立语义缺陷。本轮原历史 10 项重放 10/10，新 11 项 11/11，另保存首次 import 失败。只针对已知反例，未来泛化仍须新样本。[Grader](../ops-eval-02-a/grader.py#L313) · [反例](FAILURE_TAXONOMY.md)

**口述**：“我把工具使用要求写成可独立验证的证据合同，持久记录程序规则、人工判据和异常状态。” **追问**：怎样防止换一个自由文本工具后就用关键词冒充证据？

### 6. 配对实验与消融

**问题和原理**：变量同时变化就难以归因。在同一题、相同权限和预算下只变可信 Receiver；在 Context 能力实验中同时核查配置和真正执行路径。

**实现与实测**：E07 两题 Delivery 同为 HTTP 202，独立 Receiver 为 QUEUED/PROCESSED。Q1 配置 ROLLING 和 HYBRID，却走到了相同的两代摘要范围，故不能用一次费用差归因策略。限制为个案机制验证，保留因停止产生的未执行样本。[冻结 Context](../ops-eval-04-a/ABLATION_PROTOCOL.md) · [结果](SYNTHESIS.md)

**口述**：“我配对题面、历史和预算，变量实际是否改变要对比正式出站数据。两种配置命中同一执行分支，只能证明那个分支的行为。” **追问**：如何处理共享缓存、时间和顺序？怎样选择让策略真正分岔的历史长度？

### 7. Context 信息保留与来源追踪

**问题和原理**：合并摘要可能丢信息，来源可能被撤销，最近窗口会裁掉旧事实。逐代用原历史、许可来源、出站 Prompt、Provider 输出、持久摘要及下一代输入定位。

**实现与实测**：历史 Q02 的 `/callback` 通过第一代源校验，旧持久裁剪函数重放丢失，生成的下一代父摘要与两份实际请求一致。新 RECENT 两个样本错误声称全历史无相关材料；内部 Manifest 与 SDK 可见范围分离。选材受 Token 上限，必须向模型表达覆盖范围。[Context 分配](../../../opspilot/domain/context_engineering.py#L114) · [离线重放](CONTEXT_RESEARCH.md)

**口述**：“先对照两个相邻阶段的实际字节，确认丢在选材、生成、解析还是持久化。我用源码重放定位到旧裁剪函数，历史 DB 中间态仍如实标成重建。” **追问**：旧 Answer 或 Summary 来源被撤销后，怎么阻止回流？

### 8. Memory 召回、相关性和撤销

**问题和原理**：个人偏好是某个用户的有时效指导，不能用作业务事实。版本、来源、owner、过期和依赖跟随每次注入和恢复。

**实现与实测**：个人 Memory 忽略 query，按权限、优先级及时间组装有界档案。新 Session 对照 3 对 6 组，M2 只见 v2，M3 两条合法无关信息也进入 SDK。关闭 recall 会影响历史派生材料；正式消融才控制成新 Session、auto-learn OFF。7 个定向安全用例通过，真实语义 NOT_RUN。规模受限的选择简单，相关性依赖最后回答，可能误用。[源码](../../../opspilot/domain/semantic_memory.py#L1460) · [现次实验](MEMORY_OFFLINE_REPORT.md)

**口述**：“我先证明哪些记忆真的发出。同一记忆的新旧版本与档案噪声分别测，再用真实答案衡量能不能帮助任务。” **追问**：为什么不能拿带老摘要的 Session 直接做 ON/OFF？何时用项目 Memory 或 Episodic Memory？

### 9. Structured Output 与 Schema Validation

**问题和原理**：合法 JSON 的容器类型、元素类型和引用仍可能无效。摘要若要作为后续上下文，逐条来源必须属于该次可信许可。

**实现与实测**：Q2-ROLLING `constraints` 是对象，Q2-HYBRID 多个数组元素是字符串。原始事实都在，两个 Attempt 都失败且无终答；真实调用仍已 DELIVERED。六项离线候选只允许确定性单对象包数组，不能从裸字符串编造来源。严格拒绝可能降低完成率，但防止来源污染。[校验](../../../opspilot/domain/chat.py#L1610) · [本次失败](../ops-eval-04-a-continuation/live-01/REPORT.md)

**口述**：“结构错误和事实错误是不同轴。接到 200 和正确事实仍可能失败，我要检查响应能否生成可追溯的持久状态。” **追问**：供应商 Structured Output 可以解决哪些问题，哪些一定要应用层判断？

### 10. Token、Latency、Cache、Cost

**问题和原理**：答案 Token 只是单次调用的计量。应用预留负责止损，应用结算使用已准入的费用规则，供应商实际看 Usage、缓存、时间段和账单。

**实现与实测**：Context 首批五次摘要累计 28,328 Token，加上四次回答 29,892；实际 HTTP 累计 21.155 秒。Q1 HYBRID 的两次摘要命中 9,984，ROLLING 命中 128。同样结构仍可有不同费用；供应商账单未核验。授权、timeout、零重试和 UNKNOWN 状态可以分别检查。[真实账本](../../../opspilot/domain/assistant_runtime_grant.py#L1265) · [计量](../ops-eval-04-a-live-01/COST_REPORT.json)

**口述**：“我从实际 SDK 和 Ledger 把各请求累加，无论摘要成功与否都计成本，再分开看模型延迟和完整 Trial 延迟。” **追问**：请求超时但可能已发送为什么不能直接补发？

### 11. 小样本和统计局限

**问题和原理**：开发题和单次配对可证机制，严格盲测与统计效应需要新样本，安全停止造成结果非随机缺失。

**实现与实测**：真实业务两组和四组分母独立，历史九组旧 Context 与新九个冻结槽位也独立。新矩阵 4 到终答、2 停止、3 未运行，不能用已出答案的两次成功给架构排名。Fixture、Mock 和真实 provider 分别计；P2 没有从技术准备推导 Memory 线上指标。[汇总](SYNTHESIS.md) · [停止证据](../ops-eval-04-a-continuation/live-01/raw/campaign_outcome.json)

**口述**：“当前可以回答真实失败在哪里、改动影响哪个变量。要证明稳定提升，我会先冻结独立任务集，按场景配对并控制缓存，连同失败和缺失一起交代。” **追问**：如何扩样、安排重复、报告区间，同时保留安全停止规则？
