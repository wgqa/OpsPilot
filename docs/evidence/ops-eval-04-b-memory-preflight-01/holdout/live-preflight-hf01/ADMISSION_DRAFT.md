# 八题费用准入草案

**本轮实际授权 USD 0。** 以下身份与费用参数供主 Agent 独立复核和用户另行授权。

| 项目 | 申请值 |
| --- | --- |
| Campaign | `OPS-EVAL-04-B-HOLDOUT-LIVE-08-01` |
| Execution SHA | `c26705245f1d709f584c1907137b7c9388ce9cdc` |
| LIVE_MANIFEST SHA-256 | `a338cccc8e4b91ad87541e36796229e480537901ff538f60a76c1d9e4cb52de9` |
| 原设计与本次计划 | 10 题设计，8 题有序执行，HO02 与 HO04 的原阻断另列 |
| 顺序及每题请求上限 | HO03 5、HO05 6、HO06 1、HO07 3、HO08 1、HO09 1、HO10 4、HO01 5 |
| 请求配置 | 每请求输入估算上限 12,000，输出上限 1,024，超时 30 秒，零摘要、零重试 |
| 供应商与路由 | DeepSeek `deepseek-flash` → `DeepSeek-V4.1-Flash-1017` |
| 应用预留上限 | 按峰值全未命中，4,829 micro-USD/次 × 26 次 = **USD 0.125554** |

2026-12-02 北京时间核对，峰值每百万 Token 的缓存命中、未命中、输出价格分别为 USD 0.006、0.30、1.20，低谷减半。授权当天复核正式路由和费率。实际账单取决于发送和计费用量，应与应用预留和账本结算分开。 [DeepSeek 官方模型与费率](https://api-docs.deepseek.com/quick_start/pricing/)

两份外部原件均须包含手册既有的 `execution_sha`、`runtime_sha`、`manifest_sha256`、`campaign_id`、有序 `cases`、`trials_per_case`、`model`、`endpoint`、`request_timeout_seconds`、`retries`、`max_requests`、`reservation_microusd` 和 `mode=SDK_PROVIDER`。原十题 Campaign ID、顺序、Manifest 与 Execution SHA 均不同。

- **USER_AUTHORIZATION.json** 需具备 `source=USER_EXPLICIT_NEW_AUTHORIZATION`、`status=APPROVED`，以及带时区的 `issued_at` 和 `expires_at`。
- **MAIN_AGENT_READINESS.json** 需具备 `source=MAIN_AGENT_REVIEW`、`status=READY_FOR_ONE_AUTHORIZED_EXECUTION`、`independent_main_agent_review=true`、带时区的 `reviewed_at` 和 `expires_at`、授权原始字节的 `authorization_sha256`，以及 `official_price_check`。独立提供 Readiness 原始 SHA-256。
- **本机 PrepareLocal** 使用两份原件和其 SHA-256 完成现有凭据预检，产出绑定 Readiness 摘要的文件。实际执行须从同一 Git 仓库的干净 detached Worktree、以固定 Execution SHA 启动。共享 Git 目录中的新 Claim 名为 `OPS-EVAL-04-B-HOLDOUT-LIVE-08-01.claim.json`，由既有排他创建逻辑建立。

仍沿用旧冻结停止条件。HO01 最后从原 Seed 即时重建，发送前需剩 32 秒，响应或退出跨界则停并保留已发生的结算，判为 `SCORE_UNVERIFIED_TIME_WINDOW`。详见 [冻结 Manifest](LIVE_MANIFEST.json) 和 [技术候选记录](SEND_READINESS_CANDIDATE.json)。
