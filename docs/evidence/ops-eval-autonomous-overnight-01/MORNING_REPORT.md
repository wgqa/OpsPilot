# OpsPilot 评测交付

**ACCEPTANCE_CANDIDATE · 2026-12-02（北京时间）**

Context 补充实验已按冻结规则结束。Q2-HYBRID 发送一次真实摘要后遇到条目结构错误，其余三组 NOT_RUN。Memory 已完成源码审计、三对正式 Runtime SDK Mock 对照和安全回归，真实 Memory 尚无执行入口或授权。

## 基线与候选

| 项目 | 实际值 |
| --- | --- |
| 仓库 | wgqa/OpsPilot |
| Development Base | `b03f400bd3a7fcbe59e6110839f640899a531007` |
| 锁定 Runtime | `a0321d568033b0dfdcc40e527d743a698e418761` |
| Context 实际 Execution SHA | `b70611151f3cc7da4cb615f1837554f7c5d2f220` |
| Context 证据分支与 Candidate HEAD | `codex/ops-eval-04-a-continuation@f58ad487419e93e664a827dfc43f9ed5b7b44592` |
| 自主推进候选 | [codex/ops-eval-autonomous-overnight-01](https://github.com/wgqa/OpsPilot/tree/codex/ops-eval-autonomous-overnight-01)，最终 HEAD 以提交本报告后的远端核对为准 |
| 远端 main | `60eee87bfe3cca522011316cb4cd2c0064ad291b` |
| 治理 Blob | 实际从目标提交读取 North Star `43dabda468506717c6956e676dfad4304c4f38e6`，AGENTS `807b928686a4dd2cac7b15b3c354b9943c93c910`，Review Skill `d405c8d413d633824b279202cc1503dab4cf0b03` |
| Diff | 只新增两个评测证据目录内的文件。Context 证据分支合入隔离候选，零生产文件与历史资产改动，无 main 合并。 |

## 结果与索引

| 工作 | 结果 | 复核入口 |
| --- | --- | --- |
| P0-A Context 批次收口 | 原批次主 Agent 绑定 4 条答案并保留原 Q2-ROLLING 失败。补充按精确 SHA、原授权字节、独立 Readiness、原 Claim 和新 Claim 执行。共 1 摘要请求、0 回答、1 STOPPED、3 NOT_RUN。原停止和本次停止均不重跑。 | [原批审阅](../ops-eval-04-a-continuation/MAIN_AGENT_CONTEXT_REVIEW.json) · [补充原始归档](../ops-eval-04-a-continuation/live-01/REPORT.md) |
| P0-B Context 失败研究 | 历史 ABC Q02 的 `/callback` 在第一次持久化前的旧压缩函数中丢失，两条实际父摘要均被精确重建。新 Q2 两臂均保留事实但拒绝持久化，首批是列表容器错误，补充是列表项字符串。RECENT 的两条答案把不可见误说成全会话不存在。 | [源码与重放](CONTEXT_RESEARCH.md) · [六项契约变体](CONTEXT_REPLAY.json) |
| P0-C/D Memory 机制和配对设计 | 当前个人档案选择忽略 query。关闭 recall 会影响历史派生块，正式对照以新 Session 首轮、auto-learn OFF、同初始档案控制差异。三个开发配对场景在试验前冻结。 | [源码审计](MEMORY_AUDIT.md) · [冻结合同](MEMORY_PROTOCOL.md) · [SHA](MEMORY_FROZEN_HASHES.json) |
| P1-A Memory 离线正式运行 | 6/6 Synthetic SDK，7/7 既有定向安全测试。ON 目标 3/3 暴露，OFF 0/3。更正只见 v2。M3 的两条无关记忆都到达 ON 的 SDK。归一化新 ID 并移除 Memory 后，实际成对请求内容和工具 Schema 一致。 | [离线报告](MEMORY_OFFLINE_REPORT.md) · [原始请求](memory_raw/) · [新准入草案](MEMORY_ADMISSION_DRAFT.md) |
| P1-B 评分校准 | 历史簇 28 个证据哈希复核，兼容重放 10/10；新 11 项通过；首次独立工具 import 失败保留。历史评分保留。 | [归因、命令及日志](FAILURE_TAXONOMY.md) |
| P1-C 综合评估 | 旧 ABC、新 Context 以及 03-A/B 真实业务任务和所有离线成绩分别统计。新 Context 固定九组累计 4 到终答、2 停止、3 未运行。独立语义对已返回的四题为 2 有据正确、2 范围错误；两条停止无终答。 | [综合报告](SYNTHESIS.md) |
| P2 校招知识资产 | 11 个问题，每项包括当前源码、实验、局限、口述答案和追问。 | [面试复习](INTERVIEW_NOTES.md) |

## 运行账与未完成项

- **授权的 Context 续跑**。DeepSeek `deepseek-flash`，1 次正式 SDK 请求，输入 5,710、输出 303、缓存命中 5,504、未命中 206。绝对预留上限 USD 0.048290，实际预留 USD 0.004829，应用已结算 USD 0.002077。供应商费用估算 USD 0.000229212，账单未核验。响应完成且账本 DELIVERED，压缩 Attempt FAILED。无终答供语义评分，其余三题 NOT_RUN。无重试，无生产写入。两个一次性 Claim 保留。[支出与来源矩阵](../ops-eval-04-a-continuation/live-01/FACT_VISIBILITY_AND_COST.json)
- **Memory**。真实请求 0，USD 0，真实语义 NOT_RUN。6 个合成请求支持隔离与取证。正式实验提案 3 对 6 次，按相同峰值限额预留 USD 0.028974。先由主 Agent 核验用途、冻结顺序、当前报价与未来精确执行入口，再按新授权执行。若要优先改善用户体验，先验证档案相关性噪声是否实际改变答案。[预算和停止条件](MEMORY_BUDGET_PROPOSAL.json)
- **范围与缺失**。真实 Memory、D/F、留出集、浏览器、全量 Runtime 回归均为本轮 NOT_RUN。AR-04B 保持 HOLD / UNVERIFIED，不计入通过。旧 Q02 第一份持久摘要缺数据库实物，报告中的中间内容为绑定旧源码及原始输入的重放。Q1 的 ROLLING 和 HYBRID 走同一实际压缩路径，缓存和执行顺序可能影响费用。小样本和未运行项限制策略比较。

## 实施方自检

1. **用户变化**。本轮评测确定了实际失败发生的阶段，生产端未交付新的用户能力。
2. **Agent 决策**。业务历史允许合法工具自主选择。本轮 Context 回忆实验固定 `tool_choice=none`，合成 Memory 也只确认实际输入路径。
3. **观察驱动**。E07 的 QUEUED 与 PROCESSED 支持不同结论。新 Memory 观察只证明出站内容变化，任务收益待真实验证。
4. **双向限制**。正式发送许可允许已授权的实际摘要，拒绝无来源摘要；关闭个人 recall 隐藏依赖历史，合法 ACTIVE v2 和保护记录得到验证。
5. **职责**。复用 Assistant Runtime、Grant、Ledger、SDK 与独立只读证据。所有新增实现位于评测目录。
6. **停止线**。无第三轮 Context 付费实验。原题、Gold、Trace、历史成绩、保护合同和 main 均原样。下一步由主 Agent 复核真实失败的来源字节和独立评分，另决定 Memory 实验是否准入。[恢复记录](PROGRESS.md)
