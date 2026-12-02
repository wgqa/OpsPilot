# 执行进度

## 基线与预先冻结

- 分支 codex/ops-eval-04-b-memory-preflight-01，Base 3b20452b11e5e05617c4d684283c3f1ae97745ba，Runtime a0321d568033b0dfdcc40e527d743a698e418761。远端 main 60eee87bfe3cca522011316cb4cd2c0064ad291b，原分支 HEAD 已核对，原工作树不用于本轮执行。
- 实际重读项目总纲、AGENTS、Review Skill、M2 Deferred Gates、MORNING_REPORT 和上轮 ACCEPT_WITH_LIMITS。首三个 Blob 分别 43dabda468506717c6956e676dfad4304c4f38e6、807b928686a4dd2cac7b15b3c354b9943c93c910、d405c8d413d633824b279202cc1503dab4cf0b03。
- 优先验证跨会话指定偏好、用户更正、档案噪声；Agent 在冻结 SDK 试验内决定回答或澄清。保留合法 Memory 与工具 Schema，测错误来源和无法满足约束时的停止路径。复用正式 Grant、Ledger、一次性 Claim 和 SDK 校验。
- 先冻结六组和上游输入，再实现入口。下一步核对原始工件、完成 SDK Mock 和授权正反路径。实际真实请求 USD 0，AR-04B HOLD / UNVERIFIED。

## P0–P2 准入证据

- 冻结提交 3a565daf 在运行前，精确执行 2875189c。旧档 34 个哈希和六组 wire/ledger 核验；初次审计把含独立 source ID 的行摘要当跨臂等价键而误报，改为逐行重算摘要及跨臂比较内容、类型、状态和版本。
- 六组冻结顺序经正式 SDK Mock。各一答复、无摘要和工具，实际 Provider 0，语义 NOT_RUN。16 个定向校准通过，正式入口在精确 detached worktree 缺批准时拒绝，真实 Claim 未创建。
- 下一步完成覆盖度、重复性与留出集隔离验证。候选草案见 ADMISSION_DRAFT.md，新增运行证据见 EVIDENCE_HASHES.json。

## P3 已完成

- 冻结十题留出 1e990032。可复现的覆盖审计确认题面无完全重复，实验和评分入口没有导入留出资产，E07 按预定相同题面配对。留出无执行，独立 Fixture 和最终选种待审。
- 整理严重程度、评分器双向证据、可复现入口和面试证据。REPORT.md 为入口，ADMISSION_DRAFT.md 包含精确 SHA 和复现，COVERAGE_AND_FOLLOWUP.md 包含后续验证。
- 准入草案依据 2026-12-02 北京时间 DeepSeek 官方路由和费率。实际费授权仍为 USD 0，签发日由独立审阅刷新定价。两个 Context Campaign 无新增发送，AR-04B HOLD / UNVERIFIED。
- 候选完成后只待远端核对与独立验收。恢复点为当前报告和精确 Execution SHA 2875189c。
