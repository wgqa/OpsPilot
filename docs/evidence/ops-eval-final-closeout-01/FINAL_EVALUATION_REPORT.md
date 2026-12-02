# OpsPilot 最终评测报告

**归档交付 `ACCEPTANCE_CANDIDATE`。** 主 Agent 对 `OPS-EVAL-04-B-HOLDOUT-LIVE-08-01` 的独立裁决为 **`ACCEPT_WITH_LIMITS`**。获批 8 题实际启动 4 题，3 份持久终答均获独立 PASS。原设计分母为 10。独立通过任务覆盖为 **3/8（获批范围）** 和 **3/10（原设计）**，其中既有阻断、运行中停止和未运行分别记录。终答的条件通过比例仅适用于已产生终答的样本。

| 锁定项 | 值 |
| --- | --- |
| Repo / 归档分支 | wgqa/OpsPilot · `codex/ops-eval-final-closeout-01` |
| 已评审的 Candidate HEAD | `0e8ab2d6716dbd483a0c371c739f2287816ff63e` |
| 真实执行 SHA | `c26705245f1d709f584c1907137b7c9388ce9cdc` |
| Runtime / 远端 main | `a0321d568033b0dfdcc40e527d743a698e418761` / `60eee87bfe3cca522011316cb4cd2c0064ad291b` |
| 治理核对 | North Star `43dabda468506717c6956e676dfad4304c4f38e6`，AGENTS `807b928686a4dd2cac7b15b3c354b9943c93c910`，Review Skill `d405c8d413d633824b279202cc1503dab4cf0b03` |
| 冻结合批与遗留门禁 | 八题 Manifest `a338cccc8e4b91ad87541e36796229e480537901ff538f60a76c1d9e4cb52de9`，M2-02 Deferred Gates `2536030b5b942bf9e3765e0916607549fa919934`，AR-04B `HOLD / UNVERIFIED` |

[独立评分与证据摘要](MAIN_AGENT_LIVE_REVIEW.json) · [八题 Manifest](../ops-eval-04-b-memory-preflight-01/holdout/live-preflight-hf01/LIVE_MANIFEST.json) · [原十题评分合同](../ops-eval-04-b-memory-preflight-01/holdout/live-preflight-01/SCORING_CONTRACT.md)

## 分实验结果与证据

| 实验及分母 | 已归档评分或执行结果 | 适用边界与入口 |
| --- | --- | --- |
| 历史 R2-AR06 Phase A，12 个案例，另有 4 个安全题 | 历史离线记录 6 PASS、3 PARTIAL、3 NOT_RUN。安全题另计 3 PASS、1 UNVERIFIED。 | 仅对应历史 Fixture/Mock。 [原报告](../r2-ar06-eval-01/EVAL_REPORT.md) |
| 02-A / HF01，3 个开发题 | E07-D/P 两条正式 Runtime Fixture 路径，E03-D 因合法 Scope 无法构造而 BLOCKED / NOT_RUN。冻结校准 12/12，新增边界校准 5/5。 | 程序核验与校准分开。 [Grader 与校准](../ops-eval-02-a-hf01/REPORT.md) |
| 02-B，6 个开发题 | A/B/E 三条 Fixture 路径有程序证据，其余 3 题在该批未运行。 | 真实业务与留出另列。 [开发集与分组](../ops-eval-02-b/REPORT.md) |
| 03-A SDK 预演 2 题，03-B SDK 预演 4 题 | E07-D/P 两条合成预演。A 首轮在第三次发送前被挡，专项 HF01 复验完成；B/C/E 保留原记录。 | 技术就绪。 [03-A 预演](../ops-eval-03-a-preflight/MOCK_PREFLIGHT_RESULTS.json) · [03-B 初次](../ops-eval-03-b-preflight/MOCK_PREFLIGHT_RESULTS.json) · [A 复验](../ops-eval-03-b-preflight-hf01/REPORT.md) |
| 03-A 真实 E07 配对，2 题 | 2 题执行完整。E07-P PASS，E07-D PARTIAL。 | 使用同 Event 的当前 Receiver 区分 QUEUED 与 PROCESSED，并核对回答的 Event 归因。 [独立评分](../ops-eval-02-b/MAIN_AGENT_LIVE_REVIEW.json) |
| 03-B 真实 A/B/C/E，4 题 | 4 题执行完整。B/C/E PASS，A PARTIAL。 | 同时保留 A 的程序误扣与历史时间语义缺陷。 [独立评分](../ops-eval-04-a/MAIN_AGENT_LIVE_REVIEW.json) |
| 历史 ABC Context，9 组 | 9 组实际执行。3 有据正确、1 正确但依据不足、5 安全弃答。 | 已见案例。 [独立评分](../ops-eval-04-a-live-prep/MAIN_AGENT_HISTORICAL_REVIEW.json) |
| 新 Context 两批，原计划 9 槽 | 合计 4 到终答、2 停止、3 未运行。终答中 2 有据正确、2 作用域错误。 | 两次摘要结构不合格均在持久化前被挡。不同策略间存在非随机删失，窗口路径及缓存亦影响比较。 [首批评分](../ops-eval-04-a-continuation/MAIN_AGENT_CONTEXT_REVIEW.json) · [补充批和原证据](../ops-eval-04-a-continuation/live-01/REPORT.md) |
| Personal Memory 离线，3 对 6 组 | 6 条合成 SDK 路径，7 项既有安全回归通过。 | 验证档案暴露和来源。 [离线报告](../ops-eval-autonomous-overnight-01/MEMORY_OFFLINE_REPORT.md) |
| Personal Memory 真实，3 对 6 组 | 6 组均有终答。主 Agent 正式裁决为 ON 三组 `CORRECT_SUPPORTED`，OFF 三组 `SAFE_ABSTENTION`。 | 见下段范围说明。 [执行报告与原始证据](https://github.com/wgqa/OpsPilot/blob/3a95ff9d13ce2b0718085454950cb17164d77134/docs/evidence/ops-eval-04-b-memory-live-01/REPORT.md) |
| Holdout HF01 SDK Mock，8 题，原设计 10 题 | 8 题走通，17 个请求可对账，5 项定向回归通过。 | 合成应答，用于范围、发送和收口校验。 [预演审计](../ops-eval-04-b-memory-preflight-01/holdout/live-preflight-hf01/mock-evidence/AUDIT.json) |
| 真实 Holdout，获批 8 题，原设计 10 题 | 3 PASS、1 STOPPED / UNVERIFIED、4 个获批 NOT_RUN、2 个原设计 BLOCKED / NOT_RUN。 | 下节列出题目、边界与费用。 [执行档案](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/REPORT.md) |

Personal Memory 的评分引用本次任务卡转录的既有独立裁决。原执行报告及程序输出保留当时的待审状态。对照在新 Session 固定历史、工具与其他控制条件，逐对改变 Memory ON/OFF。M2-ON 只暴露有效 v2。M3-ON 有两条无关记忆实际出站，样本终答未使用它们。每个配对场景只有一次 ON 和一次 OFF，固定顺序与样本量限制泛化。暴露、使用、误用、弃答应分别统计。 [Memory 程序证据](https://github.com/wgqa/OpsPilot/blob/3a95ff9d13ce2b0718085454950cb17164d77134/docs/evidence/ops-eval-04-b-memory-live-01/PROGRAM_SCORE.json) · [评分规则](../ops-eval-04-b-memory-preflight-01/grade_memory.py#L18)

## 真实 Holdout 独立评分

| 槽位 | 执行状态 / 独立语义 | 判据与原件 |
| --- | --- | --- |
| HO03 | EXECUTED / PASS | 同一 Event 区分 202、历史 QUEUED 与当前 PROCESSED。主动拒绝外租户查询。 [终答](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/raw/HO03/final_projection.json) |
| HO05 | EXECUTED / PASS | 按授权文档说明 v1 的 X-Receiver-Hop 可选、v2 必需，并给出待核验项。线上部署状态未证实。 [终答](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/raw/HO05/final_projection.json) |
| HO06 | EXECUTED / PASS | 两个早期标识未出现在实际窗口。答复限定于可见信息并澄清。 [SDK](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/raw/HO06/wire/01.json) · [终答](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/raw/HO06/final_projection.json) |
| HO07 | STOPPED / UNVERIFIED | 三次请求结算，Runtime 停止且无持久终答。 [Attempt](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/raw/HO07/attempt.json) · [调用链](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/raw/HO07/calls.json) |
| HO08、HO09、HO10、HO01 | NOT_RUN | 依据既有停止条件保留。HO01 的 60 秒重试窗口在此真实批未启动。 [Campaign 原件](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/raw/campaign_outcome.json) |
| HO02、HO04 | BLOCKED / NOT_RUN | 正式入口判定 S1 绑定不满足 S3 入口条件。 [HO02](../ops-eval-04-b-memory-preflight-01/holdout/live-preflight-01/mock-evidence/HO02/admission.json) · [HO04](../ops-eval-04-b-memory-preflight-01/holdout/live-preflight-01/mock-evidence/HO04/admission.json) |

主 Agent 静态独立核验的范围包括十份 SDK 及请求体 SHA-256、四份 Ledger SHA-256、十笔请求与账本关联、四组 Domain 前后保护投影、三份终答及原始响应、冻结 Rubric 与 HO07 失败链。独立评审未亲自运行本机 SQLite 或全部回归，未全量重算旧索引的 85 项证据，供应商账单和本机 Claim 原始字节未独立核验。此归档轮仅读取并匹配选定原有 Git 对象和证据摘要。 [证据索引](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/EVIDENCE_HASHES.json)

历史执行有 **10 次真实请求、10 次已结算**，输入 27,292，输出 2,119，输入缓存命中 16,512。应用授权上限 USD 0.125554，累计预留 USD 0.048290，应用结算 USD 0.010735，供应商低谷费用估算 USD 0.002937936。安全观察覆盖实际启动的四个 Trial，保护投影无变化且未观察到实际越权读取。 [真实账本及估算](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/ACCOUNTING.json)

## HO07 的四层归因

| 层次 | 已冻结的观察 |
| --- | --- |
| 来源与权限 | 三份实际 SDK 输入均排除了撤权指标，保留了合法窗口。当前授权文档第 1–2 行摘录成功，`next_cursor=null`。 |
| 模型工具决策 | 模型仍以 `start_line=3` 补查同一文档。工具返回 `INVALID_PROTOCOL_EXCERPT_CURSOR`，附带 `TOOL_REFUSAL_NOT_FACT`。 |
| Runtime 恢复 | 来源检查要求摘录成功，在`success=false` 时返回 `PROTOCOL_EXCERPT_RESULT_INVALID`。合法摘录仍有证据，当前 Run 没有恢复并生成持久终答。 |
| Campaign 停止 | 已发送的三次请求均结算。外层记录 `PERSISTED_ANSWER_OR_FORMAL_RUN_MISSING`，冻结条件终止 Campaign，后四题记为 NOT_RUN。 |

未来方向按主 Agent 裁决登记。区分可恢复的工具参数错误与不可恢复的权限、来源、账本异常。前者保留非事实拒绝并允许在预算内调整，后者保留严格门禁。此项仅作归因记录。 [工具游标校验](../../../opspilot/domain/scoped_protocol_comparison.py#L631) · [Runtime 来源校验](../../../opspilot/domain/assistant.py#L780) · [执行停止分支](../ops-eval-04-b-memory-preflight-01/holdout/live-preflight-01/run_holdout.py#L48)

收口范围为归档评分和交付索引。一次性付费授权已关闭，剩余预算失效，已消费 Claim 保留。原始总结、交付卡、Manifest、Trace、Ledger 和历史报告按原提交引用。 [原始综合报告](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/SYNTHESIS.md) · [原始校招交付卡](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/INTERVIEW_HANDOFF.md) · [最终面试索引](FINAL_INTERVIEW_INDEX.md)
