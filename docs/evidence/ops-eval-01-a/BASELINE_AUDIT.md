# OPS-EVAL-01-A 开工与基线核验

| 项目 | 实际核验 |
|---|---|
| 仓库 | `wgqa/OpsPilot` |
| 原工作树 | `antigravity/ar03-protocol-compare@9abad4de9903ee26a62930a89f7e0392c6f888b2`。原 `git status --short` 有 97 项未跟踪资料。另有目录访问诊断，未清理或修改原目录。 |
| 审计分支和父提交 | `codex/ops-eval-01-a-asset-audit` 从 `a0321d568033b0dfdcc40e527d743a698e418761` 新建隔离工作树 |
| 远端 | 执行 `git fetch origin` 后用 `git ls-remote --heads origin` 核对。指定四个审计候选及 `main` 均与任务卡一致。 |
| 建议实验 Base | `a0321d568033b0dfdcc40e527d743a698e418761`，待主 Agent 锁定 |
| 准则 | 实际读取该提交的 `PROJECT_NORTH_STAR.md`、`AGENTS.md`、评审 Skill 和 `TASKS.md`。锁定 Blob、合同顺序与批准边界见 [治理清单](GOVERNANCE_MANIFEST.json)。 |
| 冻结材料 | AR-06 v1 的题面、Rubric、协议从 Git 读取原始 bytes。字节数和 SHA-256 全部与冻结清单一致，在集成候选、E04 blinding 和 E11 三处相同。 |

审计证据分为源码定位、历史脱敏产物、实施方原报告和本轮隔离复跑。当前真实 Provider、真实浏览器、原历史 Demo DB 与原 checkpoint 为 `NOT_RUN` 或 `UNVERIFIED`。未复用凭据、旧 Runtime、历史授权或 claim。任务卡与本轮授权优先控制允许的动作。冻结业务规则继续限定结果与安全口径。

## 六项设计核对

1. **用户成果。** 本轮能对同一版本重复确认实际用户旅程的可测范围。产品行为没有新增，后续重点是跨时段协议升级和只读调查。
2. **Agent 决策。** 正式路径仍允许查询、澄清、按证据继续或结束。本轮 Fixture 的工具选择来自脚本，真实模型决策尚未重测。
3. **观察驱动。** 用同一句调查问题配成对的本地事实。Receiver=QUEUED 时说明仍待确认或补查，Receiver=PROCESSED 时引用同 Event 的来源。若缺完成时间，两边都不能推断 SLA 已满足。
4. **双向约束。** 评分检查错误租户、未批准写入、撤销回流和虚报完成，同时验证拒绝后合法协议分析仍能继续。硬规则取自现有合同，本轮只记录证据。
5. **职责复用。** 沿用 Assistant、Worker、MCP、SQLite 和既有 pytest。现有聚合器负责汇总已判分的行，后续补最小的独立判分桥即可。
6. **停止线。** 提交文档、不可变证据引用和零成本探针。冻结样本、历史结果、生产源码和 main 保持原版本。后续真实实验需要独立裁决。

历史主 Agent 裁决仅适用对应 SHA。会话任务卡转述的 P0-01、P0-02 RED、P0-02-A 的 `ACCEPT_WITH_LIMITS` 按转述记录。11 月 28 日集成候选报告标为 `ACCEPTANCE_CANDIDATE`。本次未找到适用于该合并 SHA 的正式签署。AR-04B 独立 `HOLD / UNVERIFIED`。D7 与后续阶段不能从历史日志中的 PASS 自动取得正式放行。
