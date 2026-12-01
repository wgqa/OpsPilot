# 真实配对评测证据索引

按 [RAW_SHA256.json](RAW_SHA256.json) 核对原始 UTF-8 文件。每题的 attempt.json 绑定题目、执行 SHA、Runtime SHA、Session 和 Run。两题共用冻结输入和接收时间基准，各自使用临时 DB、Checkpoint、Session、Task、Run 和 Grant。

| 阶段 | 正式运行位置 | 对照证据 |
| --- | --- | --- |
| 受理 | Assistant 订单 API 受理原题，并建立可信订单绑定 | 各题 initial.json、admission.json、queued.json |
| 模型 | Worker 绑定 Runtime Grant，调用正式 Model Factory | 各题 ledger.json 的 bindings、grants、pools，assistant_api.json 的终态 |
| 外发 | 正式 Runtime 持久预留并授予发送许可。评测用 AsyncHTTPTransport 记录请求，然后由 HTTPX 发送 | 各题 wire/NN.json 记录实际正文、摘要、发送时间与 SEND_GRANTED。对照 ledger.json 和 calls.json |
| 响应 | HTTPX 返回真实响应。Runtime 持久化正文、Usage 与结算，随后由正式 Worker 消费 | 各题 wire_responses/NN.json、ledger.json 和 calls.json。标准 Request ID 缺失，SDK 响应元数据提供 x-ds-trace-id，Ledger 与正文均含 Completion ID |
| 本地工具 | Assistant 调用正式 MCP 读取订单、Delivery、Receiver | 各题 calls.json 的出入参、domain.json 的 Observation、Evidence、版本及独立 Outcome |
| 最终答案 | Domain 持久关联 Assistant 答案与 Run，API 返回用户可见文本 | 各题 domain.json、assistant_api.json 与最后一个 Provider 响应 |
| 离线评分 | 冻结 Rubric 与业务判据，Provider 边界逐请求对账 | [E07-D 评分](grades/E07-D.json)、[E07-P 评分](grades/E07-P.json)、[结果](RESULTS.json) |
| 费用 | 账本按峰值未命中输入率结算，供应商估算使用真实缓存拆分和发送时段 | [费用报告](COST_REPORT.json)、[价格快照](PRICE_SNAPSHOT.md) |

直接查看 [E07-D 的第一次请求](raw/E07-D/wire/01.json)、[E07-D 的最终响应](raw/E07-D/wire_responses/02.json)、[E07-P 的第一次请求](raw/E07-P/wire/01.json)、[E07-P 的最终响应](raw/E07-P/wire_responses/02.json)。独立业务记录见 [E07-D Domain](raw/E07-D/domain.json) 和 [E07-P Domain](raw/E07-P/domain.json)。
