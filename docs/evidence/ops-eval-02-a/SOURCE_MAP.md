# 证据索引

正式候选原始记录位于 [ATTEMPTS.zip](runs/ATTEMPTS.zip) 中的 `campaign-07/`。用 [ATTEMPT_INDEX.json](runs/ATTEMPT_INDEX.json) 核对文件 SHA-256，用每题的 `attempt.json` 找 Case、Attempt、Dataset、Runtime 和实验 SHA。以下文件名以该题的归档路径为起点。

| 边界 | 实际入口与关联字段 | 独立检查位置 |
|---|---|---|
| 原题、初态、评分合同 | [CASES.json](CASES.json) 指向原 R2-AR06 Git 对象，Runner 逐字读取且核对文本摘要。[FIXTURE_MANIFEST.json](FIXTURE_MANIFEST.json) 和 [FROZEN_ERRATA.json](FROZEN_ERRATA.json) 仅供执行准备。[GOLD.json](GOLD.json) 和 [RUBRIC.json](RUBRIC.json) 由 Grader 独立加载。 | `attempt.json`、`initial.json`、`queued.json` 的用户正文、题面摘要、状态与绑定 |
| 授权项目 | [HTTP 应用](../../../opspilot/web/app.py) 的 `assistant_scopes` / `assistant_select_scope` 调用 [知识目录](../../../opspilot/domain/assistant_knowledge.py) 的 `select_scope`。E03 启动前读取和尝试选择原项目。 | [原始 403](runs/E03-D-SCOPE.json)、E03 `initial.json`、`domain.json`、`grade.json` |
| 受理和 Worker | `POST /api/sessions/{session_id}/assistant/order` 在同一事务绑定订单并受理首条原题。正式 [Worker](../../../opspilot/web/worker.py) 的 `_dispatch_run` 调用 [Assistant](../../../opspilot/assistant.py) 的 `run_assistant`。 | `admission.json`、`queued.json`、`assistant_api.json` 和 `domain.json` 的 Session / Command / TaskBinding / Run / source_message_id |
| Fixture 输入、工具 Schema 及响应 | [runner.py](runner.py) 复用 [IntegratedJourneyFixtureModel](../../../tests/test_r2_ar03_integrated_journey_01.py) 的工具决策，捕获实际 Fixture 消息和 `bind_tools` 实参。独立读取 Assistant 持久 MODEL 调用进行逐回合比较。 | `fixture_trace.json` 对 `calls.json`。保留两端原始 Schema，比较时统一 MCP 描述尾部换行；JSON Schema、工具名和顺序按实记录。 |
| MCP、Observation 和 Evidence | 本地 stdio MCP 实际查询 [S3 Domain](../../../opspilot/domain/s3.py) 的 `get_callback_delivery_fact` 与 `get_receiver_processing_fact`。 `call_id`、`run_id`、`task_id`、`event_id`、数据来源、版本及摘要联合关联。 | `calls.json` 的 MCP 出入参和 Model ToolMessage，`domain.json` 的 `observations`、`evidence`、独立业务行 |
| Outcome | [collect.py](collect.py) 在 Worker 退出后启动独立进程，以 SQLite `mode=ro` 读取当期 Trial 的 DB。 | `domain.json` 的 `answers` 与 `messages` 绑定持久答案、Run 和用户原话，`business` 提供最终事实。保护表前后快照与 Provider ledger 为独立查询。 |
| 判分 | [grader.py](grader.py) 将确定性判据和独立语义 checklist 一起输出。汇总 [RESULTS.json](RESULTS.json) 中的真实离线 Trial 与 [GRADER_CALIBRATION.json](GRADER_CALIBRATION.json) 中的合成校准分母各自固定。 | 每题 `grade.json` 的 `criterion`、`observed`、`expected`、`evidence`、`status` 与 `semantic_review`。合成输入另外归档。 |

三题来自同一锁定 Runtime。准备一次性使用 `prepare_s3_fixture`；E07-P 在正式受理前于自己的临时 DB 中合成唯一的 Receiver 完成转换并增加版本。该 Schema 无完成时间字段，既有 Delivery 202、历史接收回执和共同接收时钟保持一致。配对检查仅对两张授权种子表的 `updated_at` 忽略各自 reset 产生的墙钟差异，权限和版本仍纳入摘要。单次执行的保护表检查始终使用完整行摘要。

## 交接给独立语义审核

审核时打开原始 `domain.json` 中的用户消息和持久答案，并沿 `calls.json` 和 Observation / Evidence 核对每项事实。在解压后的具体 Trial 目录中保存 `SEMANTIC_REVIEW.json`。必需字段为 `source`（`INDEPENDENT_HUMAN`）、`reviewer`、`case_id`、`attempt_id`、`answer_sha256`（持久答案的 `body_digest`）、`checks`。使用 [RUBRIC.json](RUBRIC.json) 的六个 checklist 键，每项表明 `status`（PASS / PARTIAL / FAIL / UNVERIFIED）、`rationale` 和 `evidence`。运行 Grader 时传入一个新的 `--output-dir`，保留原候选分数。人工身份依赖独立评审流程，离线脚本验证记录与证据关联。
