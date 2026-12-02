# OPS-EVAL-04-B Personal Memory 技术准入

**ACCEPTANCE_CANDIDATE · READY_FOR_EXACT_SHA_ADMISSION**

| 版本 | 精确值 |
| --- | --- |
| Development Base | `3b20452b11e5e05617c4d684283c3f1ae97745ba` |
| Runtime | `a0321d568033b0dfdcc40e527d743a698e418761` |
| 精确 Execution SHA | `2875189cc11511798cfde4116484f98839fee0cb` |
| 预先冻结提交 | `3a565daf50d4d9a1ff59a47951ac2b5c2b796bef` |
| Manifest SHA-256 | `0d1a63870941664027b3b7690f6af678339b036634b7c88c3cd8d2d27c553fe2` |
| Candidate | `codex/ops-eval-04-b-memory-preflight-01`，最终 HEAD 以交付后的远端核对为准 |
| 远端 main | `60eee87bfe3cca522011316cb4cd2c0064ad291b` |

## 实测

P0 复核既有冻结从属关系、34 个证据字节哈希和六组 SDK 请求、Grant、旧 SQLite 的独立只读快照及版本依赖。历史代码无重跑。P1 通过已锁定 Assistant Runtime、正式 Model Factory、Grant、Ledger、一次性 Claim 检查与 SDK 最晚拦截。单独对照运行六组，按 M1-ON、M1-OFF、M2-ON、M2-OFF、M3-ON、M3-OFF 执行。各一次回答，0 次摘要及工具，完整 SDK 请求与 DELIVERED Ledger 绑定。六组保护业务快照、记忆和 auto-learning 状态检查通过。

| 观测 | ON | OFF |
| --- | --- | --- |
| 三题目标记忆出站 | 3/3 | 0/3 |
| M2 当前版本 | 只见 ACTIVE v2 | 未暴露记忆 |
| M3 无关档案出站 | 2/2 | 0/2 |
| 独立真实语义、利用与误用 | NOT_RUN | NOT_RUN |

ON/OFF 对归一化只去掉新 Run/Message ID 和经核对的 Memory 指导块。初态各自核对源摘要，再比较跨臂内容、版本和状态。完整 SDK 对象在剩余部分一致，包含合法工具 Schema、模型参数、系统指令、题面、无既有派生历史。发送进程不会加载 Gold 内容，隔离后的评分器才载入 Gold 和未来审阅。Mock 合成 Usage 合计 2,400 / 120，模拟预留 28,974 μUSD、模拟结算 864 μUSD，试验累计 10.104 秒。实际 Provider 请求和费用均 0。[原始证据](raw/) · [SHA-256](EVIDENCE_HASHES.json) · [旧档检查](HISTORICAL_AUDIT.json) · [程序聚合](MOCK_SCORE.json)

P2 16 个定向用例通过，包含 10 个合成语义校准、真实入口的 SHA 和授权校验、重复 Claim、超限、禁止摘要与重复回答、Usage 和工具拒绝、审阅与答复绑定。真实发送缺授权在同一个精确 detached worktree 触发拒绝，未读取真实凭据或建立新 Claim。历史审计首次尝试因跨臂内容摘要包含独立来源消息 ID 而误报，修正为逐行重算来源摘要及比较规范字段。当前改造仍需独立验收、正式新用户费用授权和新的主 Agent Readiness。当前预留提案 USD 0.028974。[测试日志](logs/preflight-pytest-01.log) · [准入草案与复现](ADMISSION_DRAFT.md)

P3 审计覆盖及题目重复，冻结十题留出设计，离线合同验证通过。已有评分器资料重新检查错误 Event 与篡改摘录拒绝、合法比较摘录与参数键序通过。留出题未交给任何 Runner 或校准器，初态配方和独立最终变体待核验，没有真实模型结果。[覆盖、失败统计、面试证据](COVERAGE_AND_FOLLOWUP.md) · [留出冻结字节](holdout/FROZEN_HASHES.json)

## 范围

本改动仅新增当前证据目录，包含小型专项入口、复用正式抓取/评分、证据、报告和独立评审材料。生产业务写入 0，真实 Memory 语义与供应商账单未测。两个 Context Campaign 的原 Claim 和历史工件原样保留，AR-04B HOLD / UNVERIFIED。实施方证据已就绪，由独立主 Agent 决定裁决及是否进入另行授权的真实试验。
