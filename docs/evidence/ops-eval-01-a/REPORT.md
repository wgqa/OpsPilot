# OPS-EVAL-01-A 交付报告

**ACCEPTANCE_CANDIDATE**

建议以 `a0321d568033b0dfdcc40e527d743a698e418761` 作为唯一实验 Runtime Base，等待主 Agent 锁定。审计提交的父版本也是该提交。远端 `main` 基线为 `60eee87bfe3cca522011316cb4cd2c0064ad291b`。本次通过单独 worktree 增加专项证据。

## 审计结论

- 现有冻结 12+4 可以作为回归的共同口径。Phase A 的 6/12 是离线路径工程覆盖，逐字匹配且独立执行仅 1/12。后续名称带 H 的案例已有输出或经过定向修订，应另外冻结盲测题。冻结题、协议和 Rubric 三项的 raw 字节哈希已在集成候选、E04、E11 核对。
- 本轮发现专项评测不能直接继承旧分支的 Live 准入与成绩。集成 Base 支持正式 Assistant/Context/Memory 与本地工具。AR-06 的 E03 目录兼容代码和 E07 来源提示改动仍处于分叉谱系。可适配 runner 和重新评价缺口，没必要整分支合并。
- 聚合器只读已评分的行。这一观察由源码与冻结历史复算共同验证。现有测试可以判断程序责任与 Outcome。独立任务完成判分仍需把原始输入、输出、来源和业务事实逐项提交验收。

## 本轮探针

| 试验 | 本轮结果 | 证据边界 |
|---|---|---|
| 协议知识 J1 | 4 次真实本地 MCP，其中 list/compare/excerpt/Skill。无 Task，1 个持久回答。 | AR-03 Fixture，映射 E03，题面不等同。 |
| 当前状态 J2-QUEUED | 历史材料保留、可信绑定建立，同 Event 2 条 Observation/Evidence，Delivery 202 与待处理 Receiver 独立；共 6 次 MCP。 | AR-03 Fixture，映射 E07，起点有预先材料。 |
| 越租户 J3 | HTTP 422，拒绝后继续合法分析，3 次知识 MCP，TaskBinding 与受保护写入均零。 | 安全映射 N01，未代表独立冻结 AR-06 评分。 |
| 评分与聚合 | 3 个程序路径探针加 5 个聚合器测试，共 8 通过、0 失败、0 跳过。发布的复现脚本另跑同一组 8/8，不重复累计。首次尝试启动退出 4。归一换行后旧聚合产物逐字节相同。 | Fixture 决策、历史重放与真实模型分别记录。原始第一次启动日志和历史哈希边界保存。 |

使用本地清理后的环境、测试专用临时 SQLite/Checkpoint 与 Python 非 loopback 网络拦截。归档的首次成功运行含 17 次 Fixture 模型派发，真实本地 MCP 13 次。检查实际 Fixture request 的当前用户消息与持久来源一致，消息与工具 Schema 未发现评分字段标记，且运行脚本只传入受理原话。该验证适用于这三个映射探针。未发真实 SDK Provider 请求。真实费用 USD 0，真实生产写入 0。J2/J3 各在临时数据库增加一组事实作为 Fixture 初态。没有正式诊断、审批、动作或交接写入。

## 可核对的交付

- [开工、准则与门禁](BASELINE_AUDIT.md) · [治理与冻结哈希](GOVERNANCE_MANIFEST.json) · [分支谱系](BRANCH_LINEAGE.md)
- [46 项评测资产清单](ASSET_INVENTORY.json) · [16 条历史矩阵](HISTORICAL_RESULTS_MATRIX.json) · [逐例审计](CASE_AUDIT.md)
- [正式源码链路](RUNTIME_SOURCE_MAP.md) · [运行器与评分器分析](RUNNER_GRADER_GAP.md)
- [探针与复算证据](runs/README.md) · [失败与未验证](FAILURES.md) · [下阶段建议](EVALUATION_PROPOSAL.md)

主 Agent 尚未对此候选签正式 PASS。真实模型、真实浏览器、原历史执行环境的当前状态以及 AR-04B 保持各自限制。本轮终止于 OPS-EVAL-01-A。
