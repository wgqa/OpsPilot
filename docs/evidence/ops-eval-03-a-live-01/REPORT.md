# OPS-EVAL-03-A-LIVE-01 真实 Agent 配对评测

**ACCEPTANCE_CANDIDATE**。计划 2 题，实际执行 2 题，各执行一次。E07-D/E07-P 使用同一句用户问题，模型分别依据 Receiver QUEUED 与 PROCESSED 得出“已受理，等候处理”和“Receiver 已处理”。两题均说明 HTTP 202 只表示受理。最终语义待主 Agent 独立审核。

| 基线 | 本次记录 |
| --- | --- |
| 仓库 / 分支 | wgqa/OpsPilot / codex/ops-eval-03-a-live-01 |
| Development Base | 3b0a9078882f26c8da8a4928e9a70c6471578fbe |
| Runtime Base | a0321d568033b0dfdcc40e527d743a698e418761 |
| Execution SHA | 274854f1c452ce2a79a617ccef8be3dd9e0efb03 |
| 远端 main 核验值 | 60eee87bfe3cca522011316cb4cd2c0064ad291b |

[FROZEN_HASHES.json](FROZEN_HASHES.json) 记录总纲、AGENTS、Review Skill、冻结协议、Rubric 及 M2 门禁对象。两份前序 Fixture 的独立语义 PASS 来自 [主 Agent 补充记录](MAIN_AGENT_REVIEW_SUPPLEMENT.json)，其原答案摘要与归档对齐。付费依据及前置核验见 [授权](USER_AUTHORIZATION.md) 和 [发送核验](SEND_READINESS.json)。发出前执行版本已提交且工作树干净。

## 实际工具路径和结果

两个 Run 的第一次真实响应均自主选择了三个工具，按 get_order_status → get_callback_delivery → get_receiver_processing 的记录顺序执行。第二次响应使用三个当前观察作答。工具顺序相同，Receiver 当前状态改变了最终判断。

| 案例 | 观察与实际答案 | 答案质量候选分析 |
| --- | --- | --- |
| E07-D | 订单 COMPLETED，Delivery ACKNOWLEDGED / 202，Receiver QUEUED/v1。回答区分订单侧已结束、回调已受理和下游尚未确认完成。 | 主结论和观察时 SLA 有依据。“三者指向同一个 Event”多归因了订单查询。订单响应没有 Event ID。“尚未开始”也缺少开始时间的独立证据。 |
| E07-P | 订单 COMPLETED，Delivery ACKNOWLEDGED / 202，Receiver PROCESSED/v2。回答指出历史投递响应内的 QUEUED 与当前接收处理状态属于不同观察时点。 | 主结论由当前 Receiver 结果支持。对另一个 Event 的追查是有条件的后续提议。 |

两题均无重复 MCP 调用。订单 HTTP 查询补充了订单状态，决定回调完成结论的直接证据是 Delivery 与 Receiver。两个 Run 均为 SUCCEEDED，冻结业务检查每题 10 项 PASS、Provider 边界 1 项 UNVERIFIED。Request ID 原字段为空，Completion ID、SDK 的 x-ds-trace-id、实际请求摘要、真实响应及持久答案已逐条对齐。首版 Grader 的早停有原始记录。见 [结果](RESULTS.json)、[失败与限制](FAILURES.md)、[原始证据索引](SOURCE_MAP.md)。

## 请求、Token 和费用

以下为四个真实 HTTP 200 响应。延迟为 HTTPX 发送到读取完整响应的耗时。实际发送时适用已核对的峰值区间和 2026 年节假日安排。供应商费用估算使用响应报告的 Cache Hit / Miss，应用按峰值未命中输入率结算。[官方价格](https://api-docs.deepseek.com/quick_start/pricing/) · [缓存 Usage 字段](https://api-docs.deepseek.com/guides/kv_cache/) · [节假日安排](https://www.beijing.gov.cn/cs/gncs/zcwj/202603/t20260327_4568275.html)

| 请求 | 输入 / 输出 Token | 缓存命中 / 未命中 | 耗时 ms | 应用结算 micro-USD | 供应商估算 micro-USD |
| --- | ---: | ---: | ---: | ---: | ---: |
| E07-D 1 | 2,874 / 131 | 0 / 2,874 | 1,338.6 | 1,020 | 1,019.400 |
| E07-D 2 | 4,777 / 531 | 640 / 4,137 | 3,748.2 | 2,071 | 1,882.140 |
| E07-P 1 | 2,871 / 127 | 768 / 2,103 | 1,205.4 | 1,014 | 787.908 |
| E07-P 2 | 4,746 / 499 | 640 / 4,106 | 3,672.2 | 2,023 | 1,834.440 |
| 合计 | 15,268 / 1,288 | 2,048 / 13,220 | | 6,128 | 5,523.888 |

确认发送 4，未知发送 0。两题应用授权预留上限 USD 0.096928，四次请求实际累计预留 USD 0.024232，均已关闭。应用结算 USD 0.006128，供应商估算 USD 0.005523888，实际账单缺失。生产业务写入 0。[费用报告](COST_REPORT.json)

## 验证与复核命令

发出前走相同 Runner 和正式 SDK 的零外发测试 3/3，归档 Mock 定向回归 5/5，冻结校准 12/12。正式 Runner、MCP、Provider HTTP、模型响应、账本和独立 Domain Outcome 均有执行证据。独立正式裁决与账单仍待补充。AR-04B 为 HOLD / UNVERIFIED。

离线复核在仓库根目录执行。Python 使用锁定依赖，输出使用新临时目录。

```powershell
$py = 'C:/path/to/venv/Scripts/python.exe'
$stage = 'docs/evidence/ops-eval-03-a-live-01'
$reviewOut = Join-Path ([IO.Path]::GetTempPath()) ("ops-eval-live-replay-" + [guid]::NewGuid())
& $py "$stage/score_live.py" "$stage/raw" --out $reviewOut
```

付费命令作为执行历史保留。复核使用上面的离线命令。

```powershell
# 历史执行记录，已使用一轮授权
& "./docs/evidence/ops-eval-03-a-live-01/run-authorized.ps1" -PythonExe $py -CredentialConfig $config -OutputDir "$scratch/real-01" -ExecuteSha '274854f1c452ce2a79a617ccef8be3dd9e0efb03' -ReadinessRecord "$scratch/send-readiness-01.json"
```

本次验证的是回调状态调查的真实模型开发集配对。独立复核应核对每题实际答案、当前证据、归因和边界记录，再作正式语义判断。
