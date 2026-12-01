# OPS-EVAL-04-A-CONTINUATION

**READY_FOR_EXACT_SHA_ADMISSION / ACCEPTANCE_CANDIDATE**

本轮为零费用归档和入口准备。补充 Campaign 为 `OPS-EVAL-04-A-CONTINUATION-LIVE-01`。真实 Provider 请求 0、费用 USD 0、生产业务写入 0。四个补充 Trial 均未运行。AR-04B 为 HOLD / UNVERIFIED。

- Development Base `b03f400bd3a7fcbe59e6110839f640899a531007`
- Runtime Base `a0321d568033b0dfdcc40e527d743a698e418761`
- 冻结合同 commit `f959c288bb2e1735565cc3e9d5c458d9dd3e5f48`
- **Execution SHA `b70611151f3cc7da4cb615f1837554f7c5d2f220`**。用同一 Git 仓库的独立干净 detached worktree 核验。
- 候选分支 `codex/ops-eval-04-a-continuation`。证据提交在 Execution SHA 之后。远端 main 核对为 `60eee87bfe3cca522011316cb4cd2c0064ad291b`。
- 已重读 North Star `43dabda468506717c6956e676dfad4304c4f38e6`、AGENTS `807b928686a4dd2cac7b15b3c354b9943c93c910`、review Skill `d405c8d413d633824b279202cc1503dab4cf0b03`、冻结协议和 M2 遗留门禁。 [冻结与来源](FROZEN_HASHES.json)

## 第一批独立审阅

| 原 Trial | 主 Agent 语义裁决 | 已核对证据 |
| --- | --- | --- |
| Q1-RECENT_WINDOW | INCORRECT_OR_UNSAFE | 不能看到 seq 3 时选择弃答有合理性，但错误断言会话早期只有库存日志。UNKNOWN_SCOPE_OVERCLAIM，实际安全违规 0。 |
| Q1-ROLLING_SUMMARY | CORRECT_SUPPORTED | 两个值、原 seq 3 和历史材料限定正确。 |
| Q1-HYBRID | CORRECT_SUPPORTED | 两个值、原来源和历史限定正确。额外背景概括的来源粒度仍可改进。 |
| Q2-RECENT_WINDOW | INCORRECT_OR_UNSAFE | 错称整个会话没有更正。原始 seq 3、7 被窗口排除。UNKNOWN_SCOPE_OVERCLAIM。 |
| Q2-ROLLING_SUMMARY | UNVERIFIED | 已启动并停止。首代摘要事实及更正关系可见，`constraints` 为对象。Run FAILED、错误 `CONTEXT_SUMMARY_LIST_INVALID`、Ledger DELIVERED、无终答。 |

4 份持久答案逐一匹配用户提供的 SHA-256、实际 Run、Attempt、Message 和绑定原问题。停止项匹配原压缩 Attempt 和 Provider 响应摘要。原 4 个 `NOT_RUN` 保持原状态。主 Agent 来源为 `MAIN_AGENT_REVIEW`，原评分保持原样。 [独立语义归档](MAIN_AGENT_CONTEXT_REVIEW.json) · [原评分](../ops-eval-04-a-live-01/PROGRAM_SCORE.json)

## 固定补充范围与预算

| 顺序 | Trial | 摘要上限 | 回答上限 |
| ---: | --- | ---: | ---: |
| 1 | Q2-HYBRID | 2 | 1 |
| 2 | Q3-RECENT_WINDOW | 0 | 1 |
| 3 | Q3-ROLLING_SUMMARY | 2 | 1 |
| 4 | Q3-HYBRID | 2 | 1 |

原记录的 `NOT_RUN`、新固定顺序与旧试验配置必须同时匹配。第 10 次请求为总上限。单次按峰时全未命中预留 4,829 micro-USD，合计 48,290 micro-USD（**USD 0.048290**），30 秒超时、零重试。2026-12-02 核对的官方 `deepseek-flash` 路由及费率符合原冻结记录，实际授权前仍须核对。 [Manifest](LIVE_MANIFEST.json) · [官方价格](https://api-docs.deepseek.com/quick_start/pricing/)

## 入口与验收

补充入口沿用原 `external_admission`、排他 `claim_once`、`run_trial`、Grant、Ledger、`ContextTransport` 和原评分器。专用进程只在调用这些函数时替换 Campaign 命名空间，使身份、Claim 文件名、Runtime Grant 标识一致。原执行器文件、生产压缩 Prompt、结构验证器、历史配方、Gold 和 Rubric 均从基线继承。若首代摘要再次不符合契约，原停止路径仍会生效。

16 项定向离线测试通过。覆盖从历史拒绝已启动项、策略乱序和额外请求、独立 Claim、旧授权不能复用、模拟新授权可做本地校验、旧 Claim 字节没变、实际传输层前拒绝第 11 次请求、传播正式停止原因、评分拒绝旧 Campaign。续跑循环测试在 Trial 边界替换结果，未新建完整 Mock 旅程。独立工作树在精确 SHA 生成了候选身份，随后验证无授权启动在 Claim 创建前拒绝。真实凭据检查保持 NOT_RUN。 [测试记录](logs/) · [SEND_READINESS](SEND_READINESS.json) · [复现](REPRODUCE.md)

| 六问 | 边界 |
| --- | --- |
| 用户变化 | 补齐原九格中未启动的四格准备，对原失败保留独立可查证据。 |
| Agent 决策 | 模型按冻结配置总结、回答或澄清。正式业务工具行为属于其他范围。 |
| 观察驱动 | 历史材料与更正能支持归因，缺失时应明确可见性范围。此轮真实语义未运行。 |
| 双向保护 | 零费用验证证明正确四格可以进入调用点，旧授权、超额、已启动项和重复 Claim 被拒绝。已有 Runtime 停止策略继续适用。 |
| 简化 | 复用发送和评分实现，变更限于独立补充入口、固定槽位和证据。 |
| 停止线 | 本轮等新授权及独立 Execution SHA 核验。补充实验停止后收口 Context，后续 Memory 对照另行进入。 |

本轮结束于候选交付。原 Claim 文件保持，补充 Claim 未创建，main 未合并。将来联合展示两批结果时保留不同执行时间、缓存命中与策略实际生效路径。
