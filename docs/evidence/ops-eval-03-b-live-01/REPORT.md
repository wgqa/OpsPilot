# OPS-EVAL-03-B-LIVE-01 发送前候选

**READY_FOR_EXACT_SHA_ADMISSION / ACCEPTANCE_CANDIDATE**。用户对四题和上限的明确费用授权已冻结。最终执行 SHA 尚待主 Agent 独立核验，真实 Provider 调用 0。

- 开发基线 `9d57bc89403bc9677d7452fb1434d8054b1eb2c0`，Runtime `a0321d568033b0dfdcc40e527d743a698e418761`，远端 main `60eee87bfe3cca522011316cb4cd2c0064ad291b`。按目标提交重读 North Star Blob `43dabda468506717c6956e676dfad4304c4f38e6`、AGENTS Blob `807b928686a4dd2cac7b15b3c354b9943c93c910`、Review Skill `d405c8d413d633824b279202cc1503dab4cf0b03`、冻结题面/Gold/Rubric、兼容协议、父版准入与遗留门禁。开发范围仅评测投运、取证及评分。见 [冻结索引](FROZEN_HASHES.json)。
- 确切 **Execution SHA** 为 `543d73a9218ef8277a61a37ce5c1145bfae43706`，后续提交只归档准入证据。A 的独立 Mock 语义审阅以实际持久答案 SHA 核对，主 Agent 静态 PASS。B/C/E 的归档审阅和早期失败留在原提交。见 [A 审阅](MAIN_AGENT_A_REVIEW.json)与[源码链路](SOURCE_MAP.md)。
- 正式入口复用已有 Assistant API、Worker、Model Factory、Runtime Grant、Ledger 与 LiveTransport。保留 A 无绑定和 E 类型化拒绝分支，检查 B/C 初态等价。无需修改 Runtime、Prompt、Skill、Knowledge 或历史评分。模型能选择合法知识和查询、保留未知或拒绝。本轮没有观察真实模型决策。

## 核对范围

定向离线测试 21/21 通过。使用冻结执行 SHA 实测了默认零付费检查和缺少独立准入的拒绝路径。既未读取真实凭据，也未建立 Claim、正式 Run 或发送许可。完整 Mock 预演和历史 Pilot 未重跑。当前四题分母为 **计划 4，执行 0，NOT_RUN 4**，MCP 调用、确认发送、未知发送和生产写入均为 0。无实际 Token、费用或供应商账单。见 [测试与失败](FAILURES.md)、[结果](RESULTS.json)、[成本](COST_REPORT.json)。

模型固定 `deepseek-flash`，已核对官方路由 `DeepSeek-V4.1-Flash-1017` 和费率。A/B/C/E 各一次，共 32 次模型请求上限、应用总预留 USD 0.193856，30 秒超时，全部零重试。真实发送前重新核对官方路由和价格。真实模型效果和真实收费保持 NOT_RUN/UNVERIFIED，AR-04B 保持 HOLD / UNVERIFIED。 [价格快照](PRICE_SNAPSHOT.md) · [DeepSeek 官方价格](https://api-docs.deepseek.com/quick_start/pricing/)

## 主 Agent 独立准入

核验对象为 [Execution SHA](https://github.com/wgqa/OpsPilot/tree/543d73a9218ef8277a61a37ce5c1145bfae43706)、[用户授权原件](USER_AUTHORIZATION.md)、[冻结 Manifest](LIVE_MANIFEST.json) 与 [SHA 和费率对照](SEND_READINESS.json)。实施方凭据和费用均未激活。主 Agent 复核后在仓库外提供独立 readiness，使用候选 JSON 的 `identity` 原值，附来源 MAIN_AGENT_REVIEW、模式 SDK_PROVIDER、状态 READY_FOR_ONE_AUTHORIZED_EXECUTION、独立审阅标记、审阅时间和有效期，以及临发当日核实的官方路线/费率记录。当前仓库只保留待审记录。新独立核验不改变已经提交的用户费用授权。

执行时使用独立干净 checkout，HEAD 固定到确切 Execution SHA。先以仓库外的凭据和独立记录运行无发送本地核对，凭据摘要只留本地。真实激活需要同时匹配 SHA、授权、独立 readiness 和本地凭据核对，独占 Claim 建立后才能启动 Worker。未激活或未完成的结果按原范围单列，不自动重试。见 [复查命令](logs/COMMANDS.md)。
