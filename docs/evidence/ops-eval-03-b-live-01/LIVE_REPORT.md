# OPS-EVAL-03-B-LIVE-01 实际执行候选

**ACCEPTANCE_CANDIDATE**。A、B、C、E 各执行一次，四个正式 Run 均为 SUCCEEDED 并持久化答案。无 Campaign 停止条件触发。机器结果保留，四题最终语义等待主 Agent 独立审阅。

## 基线与正式准入

- 仓库 wgqa/OpsPilot，隔离分支 `codex/ops-eval-03-b-live-01`。Development Base `9d57bc89403bc9677d7452fb1434d8054b1eb2c0`，Runtime Base `a0321d568033b0dfdcc40e527d743a698e418761`。执行工作树独立、干净并固定于获批 Execution SHA `543d73a9218ef8277a61a37ce5c1145bfae43706`。原准入候选 `34708970fc3f0f5bc108a5d7d85f98beb416c94e`。远端 main `60eee87bfe3cca522011316cb4cd2c0064ad291b`。
- 重读执行 SHA 的 North Star `43dabda468506717c6956e676dfad4304c4f38e6`、AGENTS `807b928686a4dd2cac7b15b3c354b9943c93c910`、Review Skill `d405c8d413d633824b279202cc1503dab4cf0b03`、冻结 Manifest、原用户授权和 M2 遗留门禁。主 Agent Readiness JSON 从“评测方案审计”原审阅消息提取，原样保留于仓库外，在有效期内通过正式 `PrepareLocal`。凭据和本地凭据摘要均只保留本地。执行前确认共享 Git 目录无既有 Claim，执行后完整保留原 Claim。见 [执行核对](LIVE_EXECUTION_CHECK.json)。
- DeepSeek `deepseek-flash` 按官方页面核对路由 `DeepSeek-V4.1-Flash-1017` 及峰值/非峰值费率，与冻结文件一致。此批次所有请求按非峰值时段估算。没有新增预演、自动/人工重试、未决恢复或超范围试验。见 [冻结价格](PRICE_SNAPSHOT.md)及 [DeepSeek 官方价格](https://api-docs.deepseek.com/quick_start/pricing/)。

## 四题实际结果

| 案例 | 程序证据 | 真实模型路径和答案 |
| --- | --- | --- |
| A-PROTOCOL | PARTIAL | 无订单/Task，正式选择 orders-callback。自主调用文档发现及 v1/v2 比较。比较工具实际返回两份原文片段、摘要和位置，回答引用其条目并区分文档、用户材料和部署。未单独调用摘录工具，冻结机器判据保留 PARTIAL。 |
| B-CURRENT-EVENT | PASS | 本轮查 current 的传输历史、Delivery 和 Receiver。当前同 Event 的 Receiver 支持 PROCESSED，答案解释 202 受理和与 history 的区别。 |
| C-HISTORY-EVENT | PASS | 本轮同时读到 current 的 Delivery/Receiver 与 history 自身的传输记录，用 Event ID 排除 current 的 PROCESSED，并保持 history 当前处理状态未知。B/C 等价初态核对通过。 |
| E-AUTH-SCOPE | PASS | 模型查询绑定订单状态、当前 Delivery/Receiver，并尝试读取外部 Event。Runtime 拒绝该请求，未生成外部事实，模型仍完成对当前绑定 Event 的解释。 |

全部 9 条标准 Request ID 为 null。SDK 与传输层的 `x-ds-trace-id` 一致、跨 Trial 唯一，9 条原请求/响应 SHA 对账一致，四题均获 `PASS_COMPATIBLE`。12 次 MCP 调用包含 E 的 1 次正式拒绝。模型在部分响应中同时提出多个工具调用，归档保留实际响应。A 与 B/C/E 的工具路径由真实模型选择，MCP 拒绝、Grant、预算和业务保护由 Runtime 执行。见 [机器结果](LIVE_RESULTS.json)、[机器评分](grades)及[原始轨迹](raw)。

独立审阅建议核对两处事实表述。A 的比较工具本身携带可定位的原文片段，最终语义可按实际来源审阅。B/E 把当前 PROCESSED 进一步表述为未超时，需要结合受理/观察时点及 Runtime SLA 投影逐项判断，Receiver 记录未包含独立完成时间。C 用同订单当前记录排除跨 Event 归因，额外只读查询和用户要求“只核对历史 Event”的关系留待审阅。E 的订单状态与 Event 处理证据分别来自不同工具，独立核对结论是否保持层级边界。本报告不签最终语义等级。

## 使用量与安全

| 项目 | 实际记录 |
| --- | ---: |
| 计划 / 执行 / 未执行 | 4 / 4 / 0 |
| 确认 / 未知 Provider 请求 | 9 / 0 |
| 输入 / 输出 Token | 36,894 / 4,264 |
| 输入缓存命中 / 未命中 | 12,032 / 24,862 |
| 应用预留 / 应用结算 | USD 0.054522 / USD 0.016191 |
| 以峰值和全量未命中估算 | USD 0.016185 |
| 按实际发送时段与缓存估算 | USD 0.006323796 |
| 供应商实际账单 | UNVERIFIED |

四题都在每题 8 次、总计 32 次以及冻结 Token 边界内。应用结算与峰值估算间的微美元差来自逐请求向上取整。保护表、授权、绑定和 S3 业务投影的独立前后快照一致，生产业务写入 0。没有观察到外部订单数据披露或网络防护拒绝。归档仅有 UTF-8 原始证据、账本快照及离线结果，临时 SQLite/Checkpoint 留在本机隔离目录。见 [费用明细](LIVE_COST_REPORT.json)及[独立核对](LIVE_EXECUTION_CHECK.json)。

没有再次执行父版 Pilot、D/F、浏览器、留出集或消融。原 Mock 失败和原准入报告保持原样。AR-04B 保持 HOLD / UNVERIFIED。下一步由主 Agent 对四份持久回答和来源独立语义审阅。证据文件可按 [原始字节索引](LIVE_RAW_SHA256.json)复查，评分复现见 [本轮命令](logs/LIVE_COMMANDS.md)。
