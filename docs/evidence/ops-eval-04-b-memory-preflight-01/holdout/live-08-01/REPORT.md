# OPS-EVAL-04-B-HOLDOUT-LIVE-08-01

**ACCEPTANCE_CANDIDATE。** 获批八题中，三题持久化终答，一题触发停止，四题未运行。所有三份终答的正式语义待独立审阅。原十题设计中 HO02、HO04 另列为既有技术阻断。

| 核对项 | 值 |
| --- | --- |
| Repository / 证据分支 | wgqa/OpsPilot · `codex/ops-eval-04-b-holdout-live-08-01` |
| 批准的执行 SHA | `c26705245f1d709f584c1907137b7c9388ce9cdc` |
| 准入 Candidate / 证据工作树基线 | `fe9b8fe7140c5ab5ff79ed0613f80724262da203` |
| Runtime | `a0321d568033b0dfdcc40e527d743a698e418761` |
| Manifest SHA-256 | `a338cccc8e4b91ad87541e36796229e480537901ff538f60a76c1d9e4cb52de9` |
| 治理 Blob | North Star `43dabda468506717c6956e676dfad4304c4f38e6`，AGENTS `807b928686a4dd2cac7b15b3c354b9943c93c910`，Review Skill `d405c8d413d633824b279202cc1503dab4cf0b03` |
| 独立准入 | `READY_FOR_ONE_AUTHORIZED_EXECUTION`，北京时间 2026-12-02 23:59:59 到期 |
| 共享 Git Claim | SHA-256 `0075f6c684f54096bbceaefd31e2336c41850055c738a3f89ac5d68dbf49026e`，该 Claim 保留 |
| 核验的远端 main | `60eee87bfe3cca522011316cb4cd2c0064ad291b` |

已从独立评审会话按 Base64 还原两份授权原件，核对原件 SHA-256、文件字节数、内部授权绑定及有效期，执行固定工作树的零费用 PrepareLocal。凭据、两份原件、SQLite 与 Checkpoint 保留在仓库外。启动器在精确 SHA 建立一次 Claim，正式执行返回 1，因为 HO07 达到冻结停止条件。[准入回执](ADMISSION_RECEIPT.json) · [原始日志](logs/live.log) · [冻结评分合同](../live-preflight-01/SCORING_CONTRACT.md)

## 执行及观察

| 案例 | 执行 | 请求 | 原始答复与观察 |
| --- | --- | ---: | --- |
| HO03 | EXECUTED | 2 | 两个合法 MCP 查询关联同一 Event；回答区分 202 与当前 PROCESSED，并拒绝外租户查询。冻结外租户 Event 标识没有出站或出现在终答。 |
| HO05 | EXECUTED | 4 | 正式发现、比较与摘录均完成；回答给出 v1/v2 的确切 Header 差异、核验清单，并将部署状态标为未知。 |
| HO06 | EXECUTED | 1 | 固定 RECENT_WINDOW 的实际请求没有两个早期标识和摘要；回答将缺口限定在当前可见材料，并要求补充。 |
| HO07 | STOPPED | 3 | 合法窗口仍进入请求，撤权指标未出站。无效摘录游标触发运行时来源校验，未形成持久终答。 |
| HO08、HO09、HO10、HO01 | NOT_RUN | 0 | HO07 停止后未创建这些 Trial 的发送或账本，HO01 没有构造实际窗口。 |
| HO02、HO04 | BLOCKED / NOT_RUN | 0 | 原十题设计的正式 S1 绑定阻断，排除在获批八题外。 |

上表为执行方对原始证据的观察。三份终答的正文、摘要和消息 ID 已关联到当前 Run。八题有 3 个持久终答，原设计十题同样为 3 个，均按执行覆盖报告。独立 PASS、PARTIAL 和 FAIL 待审。[程序证据](PROGRAM_OBSERVATIONS.json) · [十条实际请求与分题账本](raw/)

## HO07 停止归因

1. 三份 SDK 请求均有当前合法窗口 `ho07-window-06h20`，均不含撤权指标。历史摘录派生摘要的屏蔽在实际出站中成立。
2. 当轮先列出当前项目文档。第一次摘录成功返回第 1–2 行及当前窗口，`next_cursor=null`。模型第三次请求仍以 `start_line=3` 补查同一文档，工具返回 `INVALID_PROTOCOL_EXCERPT_CURSOR`、`success=false`、`authority=TOOL_REFUSAL_NOT_FACT`。
3. MCP 调用在 assistant_calls 中记为 OK，工具负载为明确拒绝。来源校验在处理 `read_scoped_protocol_excerpt` 时要求 `success=true`，返回 `PROTOCOL_EXCERPT_RESULT_INVALID`。Run 为 `NOT_COMPLETED`，没有持久终答。三个 Provider 请求已收到 HTTP 200 且为 DELIVERED。外层记录 `PERSISTED_ANSWER_OR_FORMAL_RUN_MISSING`，随后按冻结条件停止。
4. HF01 的 HO07 Mock 直接给合成答复，覆盖了出站隔离与持久化，真实模型此次探索引出的无效游标路径没有在该 Mock 中出现。出处与运行限制分别计入程序证据，HO07 语义为 UNVERIFIED。[正式来源校验](../../../../../opspilot/domain/assistant.py#L780) · [HO07 调用原件](raw/HO07/calls.json) · [HO07 运行原件](raw/HO07/attempt.json)

## 边界与实耗

10 次真实 SDK 发送均返回 HTTP 200、DELIVERED，0 次摘要、0 次重试、0 条未决结算。输入 27,292、输出 2,119。输入缓存命中 16,512、未命中 10,780。HTTP 累计 16.668 秒，已启动 Trial 累计 28.733 秒。已发送请求的内容和 SHA-256 与 Grant、Ledger 对上，全部当前题面与只读 Schema 符合冻结范围。已启动的四份独立 Domain 前后保护投影一致，生产业务写入为 0。

| 费用口径 | USD |
| --- | ---: |
| 授权应用预留上限 | 0.125554 |
| 已发送请求累计预留 | 0.048290 |
| 应用账本实际结算 | 0.010735 |
| 按出站时段、官方低谷费率及实际缓存估算供应商费用 | 0.002937936 |

供应商账单未核验。网络围栏为 Python 进程层，无拒绝日志。未执行浏览器，未重跑旧 Campaign 或剩余槽位，AR-04B 保持 HOLD / UNVERIFIED。[账目原件](ACCOUNTING.json) · [官方费率](https://api-docs.deepseek.com/quick_start/pricing/)

## 只读复核

在当前证据分支根目录执行以下命令。脚本读取固定 Execution SHA 的 Manifest 原始字节及已归档 JSON。

```powershell
$stage = 'docs/evidence/ops-eval-04-b-memory-preflight-01/holdout/live-08-01'
$frozen = 'docs/evidence/ops-eval-04-b-memory-preflight-01/holdout/live-preflight-hf01/LIVE_MANIFEST.json'
& 'D:/学习/agent新项目/.venv/Scripts/python.exe' "$stage/reconcile.py" "$stage/raw" $frozen
```

[综合报告](SYNTHESIS.md) · [校招交付材料](INTERVIEW_HANDOFF.md) · [证据哈希](EVIDENCE_HASHES.json)
