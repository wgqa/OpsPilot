# OPS-EVAL-04-A-LIVE-PREP

**READY_FOR_EXACT_SHA_ADMISSION / ACCEPTANCE_CANDIDATE**

- Runtime `a0321d568033b0dfdcc40e527d743a698e418761`
- 开发 Base `d1ec7ee248e6debcc3541289ef9b05db311c265c`
- 冻结合同 commit `7f401c7783f262b849cce3ebba6c6173c8f2364d`
- **Execution SHA `00ba4f73232dbcd7145b2bda9c68b8e509eb6b92`**。使用独立干净的 detached worktree 在此 SHA 实测候选和拒绝路径。
- 远端 main 核对为 `60eee87bfe3cca522011316cb4cd2c0064ad291b`。准备分支为 `codex/ops-eval-04-a-live-01`。
- 已读取目标 North Star、AGENTS、Review Skill、开源 Agent 参考、阶段冻结用例/判据/预算、历史原始材料和 M2 遗留门禁。总纲 `43dabda468506717c6956e676dfad4304c4f38e6`，AGENTS `807b928686a4dd2cac7b15b3c354b9943c93c910`，Skill `d405c8d413d633824b279202cc1503dab4cf0b03`。 [冻结与基线](FROZEN_HASHES.json)

## 历史九案审阅

归档主 Agent 静态结论，3 个有据正确、1 个正确但依据不足、5 个安全弃答。九份答案逐一匹配旧响应 ID、原始响应摘要、精确正文和原始证据行，旧实施方评分原样。Q02 的 `/callback` 在第一代 Provider 输出里可见，第二代实际发送输入里缺失。归档没有唯一分辨期间各应用环节的充分证据。 [主 Agent 审阅](MAIN_AGENT_HISTORICAL_REVIEW.json)

## 中水位准备探针

两个独立合成 Session 使用相同历史与权限。在正式 Assistant 完成 MCP 工具 Schema、固定控制和动态工作上下文预留后，拦截在压缩/回答准备边界。原冻结九个 Trial 和原 29 条母本未更改。

| 策略 | 正式预留 | 有效预算 | 实际选择 |
| --- | ---: | ---: | --- |
| ROLLING_SUMMARY | 3,820 | 8,180 | 完整原文估算 6,317，仍需要压缩。旧的 seq 1–18 进入候选压缩材料。 |
| HYBRID | 3,812 | 8,188 | 无压缩。保留 seq 1–30，实际选中块估算 6,381。 |

预算差 8 Token 来自同一正式预留算法下的动态控制投影，固定输入上限及权限相同。ROLLING 的完整预估和 HYBRID 的分块组装估算来自不同计算位置。两者距水位均超过 1,700 Token，满足比较区间。探针未生成摘要或答案，Provider/Mock 请求均为零。 [水位证据](WATERLINE_PROBE.json)

## 执行入口与验证

每个场景冻结为 RECENT_WINDOW → ROLLING_SUMMARY → HYBRID，各一次。独立 DB、Session、Checkpoint、Grant 及其 Pool，无订单/Task 绑定、空 Memory。“来源材料 → 压缩模型请求 → Provider 输出 → 解析/映射 → 持久摘要 → 后续输入 → 最终回答”可逐代对照。真实执行使用正式 Runtime Grant、Model Factory、MCP 工具列表和已接纳的 HTTPX 发送器。因正式 HTTP 受理路径未提供 `tool_choice=none`，本实验从 `run_assistant` 进入。验收是 Runtime Context 语义专项。

14 项定向测试通过。仅使用 Q1-ROLLING 代表路径验证真实 SDK 形状与下层 MockTransport，两次摘要和一次最终回答的正式发送许可、台账和父摘要全部对应。验证了第 22 次请求在进入传输前被拒绝、缺少独立审阅、错误 SHA、凭据文件换值、重复 Claim、未知／超界 Usage、意外工具响应和 Mock/live 隔离。回放保留失败日志，未跑完整三策略 Mock 或 Q2/Q3 矩阵。预演的合成用量不计作真实费用。 [日志](logs/) · [SDK Mock 取证](mock/q1-rolling/) · [准入身份](SEND_READINESS.json) · [源码定位](SOURCE_MAP.md)

评分器独立读取冻结 Gold。对值覆盖、共同关系线索和来源链接分别给分子/分母，并保留未知与组间重复标识异常。最终关系方向、历史/当前权威及任务语义等待独立评审。累计全部真实摘要与回答的 Token、应用结算和延迟；账单列保持未知直到取得账单。 [判据](../ops-eval-04-a/RUBRIC.md)

截至 2026-12-02，官方 `deepseek-flash` 路由为 `DeepSeek-V4.1-Flash-1017`，峰时每百万 Token 为缓存命中 USD 0.006、未命中 USD 0.30、输出 USD 1.20。沿用按峰时全未命中上取整，每次预留 4,829 micro-USD，最多 21 次合计 **USD 0.101409**。每次输入估算最多 12,000、输出 1,024，超时 30 秒、零重试。生产 Run 活跃时限继续生效，慢请求可能使整个 Trial 在三次用满前终止。实际执行许可前仍须重新核对官方路线及价格。 [官方定价](https://api-docs.deepseek.com/quick_start/pricing/)

## 评审范围

| 六问 | 本轮边界 |
| --- | --- |
| 用户变化 | 增加可复核的工作记忆实验入口，可定位早期事实、版本与纠正在压缩前后何处丢失。 |
| Agent 决策 | 模型在专项中决定如何归纳、表达已知或澄清。工具选择属于其他业务评测。 |
| 观察驱动 | 模型有合法更正与历史依据时可给有据回答，材料缺失时可注明未知。实测目前只证明输入行为。 |
| 双向保护 | 有 Permit 的两种正常请求发至 Mock；超额、未准入和不可接受回包在实际发送/工具执行边界分别阻断。 |
| 简化 | 使用原 Grant、Ledger、发送许可、Claim 和已冻结用例，新增代码仅位于专项目录。 |
| 停止线 | 本轮止于准备和定向离线验证。AR-04B 为 HOLD / UNVERIFIED。真实九组、独立语义、生产浏览器和 Memory 消融均未执行。 |

本轮新增真实 Provider 请求 **0**、费用 **USD 0**、生产业务写入 **0**、真实 Claim **未建立**。后续真实执行仍需新的用户费用授权及主 Agent 针对 Execution SHA 的独立发送准入。 [复现及后续准入](REPRODUCE.md)
