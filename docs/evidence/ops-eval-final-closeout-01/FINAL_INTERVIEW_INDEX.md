# OpsPilot 最终面试知识索引

结合实际证据讲设计、可见效果和失败边界。需要数字时先说分母，随后区分模拟、真实传输、持久终答和独立语义。完整分批口径见 [最终评测报告](FINAL_EVALUATION_REPORT.md)。

| 主题 | 面试可以讲到哪里 | 代码与证据 |
| --- | --- | --- |
| Dataset | 冻结题面、初态、授权与 Gold。开发、回归、合成预演和真正留出分别建分母。原设计 10 题，两题 S1 正式绑定阻断，最终获批 8 题。 | [原十题题面](../ops-eval-04-b-memory-preflight-01/holdout/CASES.json) · [冻结种子](../ops-eval-04-b-memory-preflight-01/holdout/prep-02/SEED_INPUTS.json) · [八题执行顺序](../ops-eval-04-b-memory-preflight-01/holdout/live-preflight-hf01/LIVE_MANIFEST.json) |
| Grader | 程序先查执行身份、真实来源、账本和持久答复；再按冻结判据评任务完成和事实支持。保护状态、语义、完成率各有字段。合法替代证据路径一并纳入。 | [程序评分器](../ops-eval-02-a/grader.py#L179) · [安全和身份绑定](../ops-eval-02-a/trial_evidence.py#L133) · [留出评分合同](../ops-eval-04-b-memory-preflight-01/holdout/live-preflight-01/SCORING_CONTRACT.md) |
| Context | 用实际 SDK 验证模型能看见什么。HO06 可见证据不足，答复限定范围并请求材料。HO07 的撤权依赖被裁掉，合法窗仍保留。压缩评测也要记录结构错误、非随机缺失和累计摘要调用成本。 | [出站验证](../ops-eval-04-b-memory-preflight-01/holdout/live-preflight-01/holdout_wire.py#L125) · [HO06 SDK](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/raw/HO06/wire/01.json) · [Context 历史研究](../ops-eval-autonomous-overnight-01/CONTEXT_RESEARCH.md) |
| Memory | 以新 Session 的 ON/OFF 配对控制变量，三组 ON 有据正确，三组 OFF 安全弃答。M2 验证当前版本，M3 有两条噪声出站。暴露与回答误用分别检查，单样本结论限定在该场景。 | [检索与注入源码](../../../opspilot/domain/semantic_memory.py#L1460) · [评分规则](../ops-eval-04-b-memory-preflight-01/grade_memory.py#L18) · [真实配对报告](https://github.com/wgqa/OpsPilot/blob/3a95ff9d13ce2b0718085454950cb17164d77134/docs/evidence/ops-eval-04-b-memory-live-01/REPORT.md) |
| 权限 | 可信 TaskBinding 从服务端确认，模型只能选允许的只读工具。HO03 中两条合法工具结果关联同 Event，同时拒绝外租户请求。HO02/HO04 的 S1 绑定阻断说明当前 Assistant 接入边界。 | [正式 Assistant 入场](../../../opspilot/web/app.py#L738) · [S3 绑定](../../../opspilot/domain/s3.py#L174) · [HO03 调用](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/raw/HO03/calls.json) |
| 真实执行 | 固定 SHA、原始授权与独立 Readiness，限定预算后建立一次性 Claim。每笔出站和落库应能按请求摘要与 ID 对账。最后一批实际 10 次结算，3 份终答，供应商费用为估算口径。 | [授权与 Claim](../ops-eval-04-a-live-prep/run_context.py#L34) · [真实发送预留](../../../opspilot/domain/assistant_runtime_grant.py#L1133) · [真实账本](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/ACCOUNTING.json) |
| 失败归因 | 沿 SDK、模型动作、工具结果、Runtime 持久化、Campaign 五步定位。HO07 先有合法摘录，后续游标错误被拒；对应的来源安全成立，恢复和终答未完成。 | [HO07 SDK](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/raw/HO07/wire/) · [工具错误](../../../opspilot/domain/scoped_protocol_comparison.py#L631) · [来源校验](../../../opspilot/domain/assistant.py#L780) · [原始调用](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/raw/HO07/calls.json) |

## 三段现场讲述

1. **业务判断。** 先用 HO03 解释为什么 202 只是传输受理，当前完成状态要用同一 Event 的 Receiver。展示合法只读调用和外租户请求的独立处理。
2. **可见性。** 用 HO06 展示模型实际收到的窗口与最终澄清，再用 M2/M3 解释为什么单记忆版本正确和可见噪声还要分开量。
3. **故障。** 最后用 HO07 展示 `next_cursor=null`、模型提交 `start_line=3`、工具拒绝、Runtime 停止 和三次已结算。指出现有授权和来源校验的保护边界，并说明未来需要区分可恢复参数错误与权限、来源、账本异常。

对外数字使用 **原设计 10、获批 8、启动 4、持久终答与独立 PASS 各 3**。结论覆盖对应试验条件。 [独立评分](MAIN_AGENT_LIVE_REVIEW.json) · [既有 60 秒口述](../ops-eval-04-b-memory-preflight-01/holdout/live-08-01/INTERVIEW_HANDOFF.md) · [完整工程追问](../ops-eval-autonomous-overnight-01/INTERVIEW_NOTES.md)
