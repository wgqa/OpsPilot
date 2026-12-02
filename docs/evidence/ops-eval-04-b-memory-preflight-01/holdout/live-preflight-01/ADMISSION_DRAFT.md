# 正式费用准入草案

**待独立审阅。当前授权 USD 0。** 技术准入实测中 HO02、HO04 在冻结 S1 绑定下被正式 Assistant 拒绝。十题 Manifest 保持锁定，其启动器在读取凭据与建立 Claim 前阻断真实执行。八个具备 Mock 证据的槽位也不由本次 Candidate 擅自启用。若接受八题范围，应另立范围和新 Manifest，原十题分母及两个阻断继续独立记录。若仍要求十题，同一个正式受理与 Grant 路径需通过后再追加费用提案。

| 项目 | 草案 |
|---|---|
| 路由 | DeepSeek `deepseek-flash`，`DeepSeek-V4.1-Flash-1017`，OpenAI 兼容 Chat Completions |
| 价格核对 | 2026-12-02 北京时间。峰值每百万 Token USD 0.006 缓存命中、0.30 未命中、1.20 输出，低谷减半。正式独立授权当天复核。 |
| 配置 | Temperature 0，Thinking disabled，非流式，冻结工具集合，模型在允许的题目自由选择顺序、补查、澄清、结束 |
| 运行上限 | 每请求估算输入 12,000，输出 1,024，30 秒。Runtime 还有单 Trial Graph 60 秒上限。SDK、HTTPX、人工重试均 0。 |
| 预留 | 按峰值全未命中向上取整，每请求 4,829 micro-USD。26 次上界，312,000 输入、26,624 输出，总应用预留 USD 0.125554。 |
| 适用槽位 | HO01 5、HO02 0、HO03 5、HO04 0、HO05 6、HO06 1、HO07 3、HO08 1、HO09 1、HO10 4。各题额度不可挪用。 |
| 另行授权风险 | 实际 Usage 超界或未知可能导致账单金额与预留不同，立即停止后续真实请求。账本与供应商发票单独报告。 |

[DeepSeek 官方模型与费率](https://api-docs.deepseek.com/quick_start/pricing/) · [LIVE_MANIFEST](LIVE_MANIFEST.json)

## 外部原件字段

两份文件均需位于仓库外。共用身份字段：`execution_sha`、`runtime_sha`、`manifest_sha256`、`campaign_id`、有序 `cases`、`trials_per_case`、`model`、`endpoint`、`request_timeout_seconds`、`retries`、`max_requests`、`reservation_microusd`、`mode=SDK_PROVIDER`。本次确定的 SHA 与实际零费用证据见 [候选准入记录](SEND_READINESS_CANDIDATE.json)。

- **USER_AUTHORIZATION.json** 由用户明确授权后出具。另含 `source=USER_EXPLICIT_NEW_AUTHORIZATION`、`status=APPROVED`、带时区的 `issued_at`、`expires_at`。
- **MAIN_AGENT_READINESS.json** 由主 Agent 独立签发。另含 `source=MAIN_AGENT_REVIEW`、`status=READY_FOR_ONE_AUTHORIZED_EXECUTION`、`independent_main_agent_review=true`、`reviewed_at`、`expires_at`、`authorization_sha256` 与 `official_price_check`。价格对象包括官方来源、北京时间核对日期、模型、路由和峰谷费率。独立给出 Readiness 原始字节 SHA-256 供启动器核对。
- **本地 PrepareLocal** 在全部身份和有效期检查后才读取凭据。产物只保存于用户本地，绑定授权摘要、Readiness 摘要及凭据摘要。Execute 使用同一 Git 仓库的干净 detached Worktree，在运行前用共用 Git 目录排他写入正式 Claim。

停止条件详见 Manifest。HO01 从冻结 Seed 在同一 Trial 内即时构建，任何请求发送前至少保留 32 秒，实际响应、终止均要落时钟证据。越界按 SCORE_UNVERIFIED_TIME_WINDOW 单列，已发生的成本、安全或结算照实保留。若需让多次合法请求都能覆盖完整 30 秒超时，提议另行冻结只调整兄弟 Event retry offset 的 Seed 变体，例如 120 秒，以容纳 Runtime 60 秒 Graph 上限和发送余量；这涉及新的 Fixture 哈希和耗时分布，题面与 Gold 语义沿用，需独立裁决。本轮未采用。
