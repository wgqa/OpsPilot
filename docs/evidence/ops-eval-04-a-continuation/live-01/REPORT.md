# Context 补充实验执行报告

**ACCEPTANCE_CANDIDATE · Context 真实实验收口**

| 固定项 | 核验值 |
| --- | --- |
| Runtime | `a0321d568033b0dfdcc40e527d743a698e418761` |
| 分支与执行前 HEAD | `codex/ops-eval-04-a-continuation` · `7123c7c82cbc11a19046f3c38dfd6ea87b1b0ba5` |
| 实际执行 SHA | `b70611151f3cc7da4cb615f1837554f7c5d2f220` |
| 远端 main | `60eee87bfe3cca522011316cb4cd2c0064ad291b` |
| 权限 | 新授权与独立 Readiness 原始文件，均在有效期内，凭据及核验摘要留在仓库外 |
| 官方模型及费率 | 北京时间 2026-12-02 核对 `deepseek-flash` 路由为 DeepSeek-V4.1-Flash-1017。每百万缓存命中输入、未命中输入、输出高峰分别 USD 0.006 / 0.30 / 1.20，非高峰 USD 0.003 / 0.15 / 0.60。[DeepSeek 官方文档](https://api-docs.deepseek.com/quick_start/pricing/) |

三份冻结摘要、两份 Claim 和启动器退出状态见 [执行核对](EXECUTION_CHECK.json)。按 [既有命令](../REPRODUCE.md) 在原仓库的干净 detached worktree 先运行 PrepareLocal，再用新的外部输出目录和一次性 Claim 正式启动。Python 3.14.0 及原实验关键依赖版本逐项相同。仅使用正式 Runtime Grant、模型工厂、Context 摘要及 Ledger。保持原始题面、29 条历史、权限和 Gold。运行命令传递的是本地文件路径，未直接在终端输出 key 或其摘要。

| 固定顺序 | 执行 | 摘要 / 回答请求 | 冻结评分与语义 |
| --- | --- | --- | --- |
| Q2-HYBRID | STOPPED | 1 / 0 | 冻结程序记录停止，语义 UNVERIFIED，无终答 |
| Q3-RECENT_WINDOW | NOT_RUN | 0 / 0 | 首题触发 Campaign 停止 |
| Q3-ROLLING_SUMMARY | NOT_RUN | 0 / 0 | 同上 |
| Q3-HYBRID | NOT_RUN | 0 / 0 | 同上 |

## 停止原因与逐代证据

Q2-HYBRID 实际进入首代压缩。SDK 送出带合法来源 seq 1–10 的消息，seq 3 和 7 包含旧、新 Request ID、来源和不变 Event。父摘要为空，压缩输入估算 5,713 Token，Assistant 预留 3,816 Token；实际请求无工具或 tool_choice。DeepSeek 200、finish_reason stop，输出保留关键值、CL-23/CL-27 和更正关系。五组列表字段返回字符串元素，`constraints` 首条在验证器处先被拒绝，错误为 `CONTEXT_SUMMARY_ITEM_INVALID`。`timeline` 和 `initial_goal` 的对象结构无法替代其余字段所需的来源对象。旧 Q2-ROLLING 则是字段值用了对象，未达到逐项校验。

Runtime 将压缩 Attempt 标为 FAILED，未产生持久摘要及来源依赖、第二代或回答请求，程序评分退出 1。应用账本仍已结算 DELIVERED。实际请求体、原始响应及 Completion ID 均与账本核对，标准 Request ID 缺失，传输层保留真实 Trace ID。原始来源与事实可见性矩阵保留；原输出中字符串字段出现正确值不构成已验证来源。Q2 两臂均真实走到压缩，各有独立结构错误；没有 Q2 的两条终答，无法比较有效策略优劣。[逐代取证](FACT_VISIBILITY_AND_COST.json) · [原始响应](raw/Q2-HYBRID/wire_responses/01.json) · [冻结程序评分](PROGRAM_SCORE.json)

## 费用、时间和保护边界

1 次真实摘要，0 次回答。输入 5,710、输出 303、合计 6,013。缓存命中 5,504、未命中 206。Campaign 预留上限 USD 0.048290，实际单请求预留 USD 0.004829，应用结算 USD 0.002077。按请求时刻非高峰和缓存分区估算供应商费用 USD 0.000229212，账单未核验。传输 1,704.9 ms，试验 4,279.0 ms。无未决结算、重试、MCP Tool Call 或生产业务写入。独立数据库前后读取显示保护表不变，旧 Answer 集不变。Python 网络拒绝日志未生成，不代表 OS 级沙箱。

[原始 UTF-8 证据](raw/)由启动器输出字节直接复制。SQLite 留在外部证据目录，提交中包含前后只读 Domain 快照。原始文件和冻结程序评分共 17 项可检验。执行 `python docs/evidence/ops-eval-04-a-continuation/live-01/inspect_archive.py` 重放摘要、用量、令牌、保护表和摘要链的只读核对。

两个 Campaign 的 Claim 均保留，本轮结束后停止一切 Context 付费请求。历史 Gold、评分、生产 Runtime 及 main 未修改。实际语义保留 UNVERIFIED 供主 Agent 审阅；AR-04B 保持 HOLD / UNVERIFIED。
