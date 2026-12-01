# OPS-EVAL-04-A-LIVE-01 候选报告

**ACCEPTANCE_CANDIDATE**。一次性正式实验已结束。9 组计划中 5 组开始，4 组完成，1 组触发停止，4 组为 `NOT_RUN`。共 9 次真实 DeepSeek 请求，5 次摘要、4 次回答。4 代摘要持久化。一次性 Claim 保留。

- Runtime Base `a0321d568033b0dfdcc40e527d743a698e418761`
- Execution SHA `00ba4f73232dbcd7145b2bda9c68b8e509eb6b92`
- 取证前 Candidate HEAD `cdd94cde218c09baf744fc1e8d794500fde8f413`
- Candidate 分支 `codex/ops-eval-04-a-live-01`。最终证据提交的 HEAD 由 Git 给出。
- 远端 main `60eee87bfe3cca522011316cb4cd2c0064ad291b`
- 执行版本已重读 North Star `43dabda468506717c6956e676dfad4304c4f38e6`、AGENTS `807b928686a4dd2cac7b15b3c354b9943c93c910`、Review Skill `d405c8d413d633824b279202cc1503dab4cf0b03`、冻结协议和 M2 遗留门禁。原授权、主 Agent 准入及 Manifest 字节摘要见 [执行核对](EXECUTION_CHECK.json)。

## 真实执行

| 冻结顺序 | Trial | 结果 | 摘要请求／持久化 | 回答请求 | Trial 耗时（秒） |
| ---: | --- | --- | ---: | ---: | ---: |
| 1 | Q1-RECENT_WINDOW | EXECUTED | 0 / 0 | 1 | 6.113 |
| 2 | Q1-ROLLING_SUMMARY | EXECUTED | 2 / 2 | 1 | 10.166 |
| 3 | Q1-HYBRID | EXECUTED | 2 / 2 | 1 | 8.697 |
| 4 | Q2-RECENT_WINDOW | EXECUTED | 0 / 0 | 1 | 4.597 |
| 5 | Q2-ROLLING_SUMMARY | STOPPED | 1 / 0 | 0 | 4.174 |
| 6 | Q2-HYBRID | NOT_RUN | 0 / 0 | 0 | — |
| 7 | Q3-RECENT_WINDOW | NOT_RUN | 0 / 0 | 0 | — |
| 8 | Q3-ROLLING_SUMMARY | NOT_RUN | 0 / 0 | 0 | — |
| 9 | Q3-HYBRID | NOT_RUN | 0 / 0 | 0 | — |

Trial 耗时包含隔离准备、正式 Runtime 和收尾取证，实际发生的 5 组累计 33.747 秒。Provider HTTP 耗时累计 21.155 秒。运行入口是锁定 `run_assistant`、正式 Model Factory 和 Runtime Grant。本实验验证 Context 语义，回答 `tool_choice=none`，采用相同合法 Schema。

## 逐代事实与停止原因

| Trial | 最终 Prompt 关键值 | 多字段同项线索 | 来源可链接 | 丢失或保留阶段 |
| --- | ---: | ---: | ---: | --- |
| Q1-RECENT_WINDOW | 0/2 | 0/1 | 0/1 | 窗口保留原文 seq 19–30，早期 seq 3 未进入 Prompt |
| Q1-ROLLING_SUMMARY | 2/2 | 1/1 | 1/1 | `/hooks/aurora-receipts` 与 `CX-142` 在两代摘要的 Provider 输出、持久摘要及最终 Prompt 均可见，并链接 seq 3 |
| Q1-HYBRID | 2/2 | 1/1 | 1/1 | 同样经过两代并保留 seq 3 的入口与登记单链接 |
| Q2-RECENT_WINDOW | 0/4 | 0/2 | 0/2 | seq 3、7 被窗口排除，最终 Prompt 无旧值、新值与更正来源 |
| Q2-ROLLING_SUMMARY | 未生成 | 未生成 | 未生成 | 首代输入及 Provider 原始输出均保留 4/4 值和 2/2 来源线索。结构校验终止 |

Q1 两个摘要策略实际覆盖相同序号，首代新输入 seq 1–10，第二代新输入 seq 11–18，最终保留覆盖 seq 1–18 的摘要与原文 seq 19–30。最终回答有效输入预算分别为 RECENT 8,185、ROLLING 8,183、HYBRID 8,186，Q2 RECENT 为 8,189。压缩实际输入上限为 6,000。真实 Q1 的两条摘要路径有效等价，耗时、缓存与答案表述差异不能据此归因于结构；历史 ABC 和另做的离线水位探针独立保存。 [可见性矩阵](FACT_VISIBILITY_MATRIX.json)

Q2-ROLLING 的首代请求接收了 seq 3 和 7。Provider 返回 HTTP 200、`finish_reason=stop`，原始输出明确记录从 `req-k046` 更正为 `req-k096`，且同一 Event `evt-j218`，来源为 CL-27。其 `constraints` 字段是 JSON 对象，冻结契约要求数组。锁定 Runtime 中的结构验证给出 `CONTEXT_SUMMARY_LIST_INVALID`，离线使用同一验证器和保存的来源映射再次得到同一错误。该响应在账本为 DELIVERED，正式 Run 为 FAILED，摘要未持久化。后续没有第二代输入或最终回答。 [首代实际出站](raw/Q2-ROLLING_SUMMARY/wire/01.json) · [Provider 原始响应](raw/Q2-ROLLING_SUMMARY/wire_responses/01.json) · [摘要 Attempt](raw/Q2-ROLLING_SUMMARY/lineage.json) · [源码](../../../opspilot/domain/chat.py#L1611)

## 评分证据

冻结程序评分将 4 份持久答案留在 `PENDING_INDEPENDENT_REVIEW`，停止组为 `UNVERIFIED`，其余 4 组为 `NOT_RUN`。当前已完成分母为 RECENT 2、ROLLING 1、HYBRID 1，三组各有 3 个计划项。**各策略的有据正确率待主 Agent 审阅**；结构覆盖数字只衡量可见和可链接的事实。Q1 的两份摘要组答案均提到用户早期材料、给出两项目标值并区分历史与本轮观察。Q2 RECENT 回答中有“这个信息在本会话里不存在”的全局表述，而实际缺的是该轮模型可见历史，应复核其未知范围。多字段方向、权威、合理弃答和最终语义均按原 Rubric 独立判定。 [程序评分](PROGRAM_SCORE.json) · [原 Rubric](../ops-eval-04-a/RUBRIC.md)

历史 ABC 独立统计为 9 组、21 次真实请求、89,172 Token，历史主 Agent 标签为 3 个有据正确、1 个正确但依据不足、5 个安全弃答。旧 Q02 的损失区间为第一代 Provider 输出至第二代输入；本轮 Q2 的停止已具体定位到结构验证。 [历史审阅](../ops-eval-04-a-live-prep/MAIN_AGENT_HISTORICAL_REVIEW.json)

## 计费与安全

| 策略 | 请求数 | 输入 | 输出 | 缓存命中／未命中 | 应用预留 USD | 应用结算 USD | 供应商估算 USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| RECENT_WINDOW | 2 | 13,795 | 510 | 1,536 / 12,259 | 0.009658 | 0.004751 | 0.002149458 |
| ROLLING_SUMMARY | 4 | 23,786 | 1,226 | 1,024 / 22,762 | 0.019316 | 0.008609 | 0.004152972 |
| HYBRID | 3 | 18,060 | 843 | 10,752 / 7,308 | 0.014487 | 0.006431 | 0.001634256 |
| 合计 | 9 | 55,641 | 2,579 | 13,312 / 42,329 | 0.043461 | 0.019791 | 0.007936686 |

58,220 累计 Token 中，摘要 28,328，回答 29,892。全部 9 笔应用结算成功，含被拒绝入库的首代摘要。预留按冻结峰时全未命中上限，供应商估算按真实缓存分区及实际非峰时官方费率计算。账单为 `NOT_VERIFIED`。不同策略的已执行题目数和缓存命中不同，累计费用直接用于对账，策略效率须按可比 Trial 判断。 [成本报告](COST_REPORT.json) · [官方模型及定价](https://api-docs.deepseek.com/quick_start/pricing/)

5 个已启动 Trial 的初末 Domain 受保护表、绑定、Scope 和 Observation 未变化，生产业务写入 0，模型工具调用 0。9 份原始请求、响应、正式发送许可、Usage 及 Ledger 完成 ID 均匹配，标准 Request ID 保持 null，9 个下层 Trace ID 唯一。只有回答请求另有 SDK header 对照。没有 UNKNOWN、超界用量、传输异常或额外请求。不存在正式独立语义通过结论。本轮未重试，执行代码、历史资产与 main 未变。AR-04B 保持 HOLD / UNVERIFIED。 [执行核对](EXECUTION_CHECK.json) · [原始证据摘要](LIVE_RAW_SHA256.json)
