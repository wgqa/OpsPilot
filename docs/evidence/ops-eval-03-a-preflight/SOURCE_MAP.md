# OPS-EVAL-03-A 调用链与证据位置

| 环节 | 锁定 Runtime 入口 | 预演证据 |
| --- | --- | --- |
| 正式 API 与绑定 | [app.py](../../../opspilot/web/app.py) 的 `assistant_order` 受理问句与可信订单绑定 | 各题 `admission.json`、`queued.json`、初始 `domain.json` 关联 Session、命令、Task、Run、用户名与消息 |
| Worker 与模型 | [worker.py](../../../opspilot/web/worker.py) 的 `_dispatch_run` 调用 `bind_run`，将可信绑定交给 [create_assistant_model](../../../opspilot/assistant.py) 的正式 Factory | `ledger.json#bindings` 与 `assistant_api.json#terminal`；无 Grant 负例到达正式 Worker 后失败 |
| 请求预留与发送许可 | Assistant `awrap_model_call` 持久化 Model Call，[Runtime Grant](../../../opspilot/domain/assistant_runtime_grant.py) 的 `reserve_dispatch` 按绑定预留。[Runtime HTTPX 包装器](../../../opspilot/runtime_provider.py) 校验真正序列化的请求，通过 `claim_send` 后进入内层。 | `wire/NN.json` 保存 Method、URL、请求全文和摘要、当时的 `SEND_GRANTED` 快照。与 `calls.json` 和最终 `ledger.json` 联表。 |
| 接收与结算 | `store_response` 保存响应、标识、用量及应用结算。Assistant 对账成功后关闭 Model Call。Usage 缺失进入 UNKNOWN 并保留预留。 | 两题 `wire/NN.json#response`、`ledger.json#spends`。缺 Usage 见 `raw/negative/missing_usage`。 |
| 工具与最终答案 | 正式本地 MCP、Observation、Evidence、独立 SQLite 及 Chat Answer | `calls.json` 的 Model/Tool 参数，`domain.json` 的持久 Observation、Evidence、业务快照、答案来源与当前 Run，`assistant_api.json` 的用户可见记录 |
| 评分 | [上轮 Grader](../ops-eval-02-a/grader.py) 的冻结业务判据、来源核验、语义 checklist。新版 [wire_grader.py](wire_grader.py) 校验 Request/Completion/Call/Run、实际 Schema、回答与结算。 | [Mock 结果](MOCK_PREFLIGHT_RESULTS.json)、[E07-D 判据](grades/E07-D.json)、[E07-P 判据](grades/E07-P.json) |

### 历史复用决策

- AR-02 验证了正式模型 Factory 的序列化边界。本轮复用实际 Factory 与 HTTPX 双传输注入方式，支付授权采用通用 Runtime Grant。[原源码](../../../tests/test_ar02_real_journey_02_preflight.py)
- AR-04 证明了预授权声明和后续停止条件的价值。历史压缩实验固定了 `tool_choice=none`，这个配对沿用正式 `auto` 以允许合法取证，故复用证据思路与发送前检查。[原源码](../r2-ar04-live-recheck-v2-final-01/run_live_final.py)
- R2-AR06 在历史分支已有 E07-D 单题真实调用和局部回答归因缺陷，结果为 PARTIAL_CANDIDATE。本轮首个计划是当前锁定 Runtime 下的 E07-D/P 配对。复用独立库、一次尝试、受理原题及分开保存 Grant、Trace 的做法。历史单题成绩、授权与账本独立保存。[历史记录](https://github.com/wgqa/OpsPilot/blob/codex/r2-ar06-auto-live-eval-01/docs/evidence/r2-ar06-eval-01/LIVE_EVAL_REPORT.md)
- OPS-EVAL-02-A 提供原题检查、同 Event 初态准备、SQLite 只读取证与既有安全判据。本轮 SDK 对工具 Schema 的序列化会去除 Pydantic 的标题、描述末尾换行及 `memory_remember` 的一个顶层 `additionalProperties: false`；评分对照只接受这些已核实的转换。工具侧校验仍由原 Pydantic 模型执行。实际 Schema 保留在请求文件中。

文本归档的 [RAW_SHA256.json](RAW_SHA256.json) 对应当前官方预演批次，不含授权密钥、数据库文件或 Checkpoint。请求正文以 `body_utf8` 字符串保存，能用 SHA-256 与 Grant Ledger 的 HTTP 摘要逐字节核对。
