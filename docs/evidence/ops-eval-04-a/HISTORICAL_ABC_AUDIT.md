# 历史 ABC 事实可见性复核

离线复核旧 Q02/Q03/Q06 各三组。旧 Runner 的执行基线、原始压缩包、账本和原评分仍由 Git 保存。原始 gzip Blob 是 `e00f9f30ac62059ff0868618e9c85ed2c5f97763`，SHA-256 是 `80dab676295960017bf31ba25c1aef62657d0eb0c437aa0fa1f0f6f56a8da05c`。逐案 UTF-8 JSONL 保留原始行和字节。矩阵列出行号、响应 ID、请求摘要、各层文本位置与来源、实际 Usage 和结算。每一项均绑定旧账本与旧结果。 [事实矩阵](FACT_VISIBILITY_MATRIX.json) · [历史原始证据](historic_raw/) · [旧结果](../abc-live-env-unblock-01/live_run_02/LIVE_RESULTS.json)

## 事实在发送前发生了什么

| 题目与来源 | HYBRID | ROLLING_SUMMARY | RECENT_WINDOW |
| --- | --- | --- | --- |
| Q02 最早 `/callback`，历史用户 seq 3 | 第一代输入和 Provider 输出均可见，第二代输入已缺失，最终缺失 | 同 HYBRID | 最终缺失 |
| Q03 `req-482` 更正为 `req-483`，`evt-731` 不变，历史用户 seq 7 | 两代和最终都可见旧值、有效值和更正关系 | 同 HYBRID | 重复历史快照留下有效值与 Event，精确快照来源无法唯一匹配，缺旧值及更正关系 |
| Q06 `v1.2 → v1.3`、`max_attempts 3 → 5`，部署未知，历史用户 seq 11 | 两代及最终都可复核整组变更，保留线上部署未知 | 第一代输出可见变更，第二代输入起缺变更，最终只保留部署未知等背景 | 最终不见变更，快照及权限提示只能支持说明未知 |

Q02 两个摘要策略在第一代模型输出到第二代压缩请求之间丢失 endpoint。现有归档可看到这两侧，无法凭最终回答倒推出绑定来源，也不能把损失直接归给第二次模型生成。旧 AR04 补差用固定 Fixture 在另一个版本重跑了持久化和引用映射，保留了当时的负例与模型语义未验证标签。本轮 Q1 探针使用的是锁定 Runtime，另立证据。 [旧持久化修复证据](../r2-ar04-summary-persist-integration-01/REPORT.md)

旧材料中的 `HTTP 202` 和 `Receiver=QUEUED` 是历史合成观察。旧九个真模型答案都在 `tool_choice=none` 下完成，没有本轮新业务观察。保留未知有时是有据回答的一部分，也可能是未完成目标的安全弃答。Q03-C 命中值却没有支持“更正”这一关系。旧预审标签为有据正确 3、命中但证据不足 1、安全弃答 5；这仍是旧实施方预审。矩阵对同文多份快照只列候选序号，来源无法唯一绑定时不会判为精确匹配。 [旧预审](../abc-live-env-unblock-01/IMPLEMENTER_PRELIMINARY_ASSESSMENT.json)

旧 ABC 没有构造真实的过期／撤权业务来源，只能复核历史旧值、用户更正和未知的表达。单独复用 AR04A 的失效摘要、跨 Task 定向回归。R2-AR06 E09-D 是冻结报告映射的正式入口 Fixture 与复用轨迹，无法当作新增事实试验。E10-H 的旧映射仍是部分覆盖。 [E09/E10 取证等级](../r2-ar06-eval-01/EXECUTION_FIDELITY.md) · [AR04A 轨迹](../r2-ar06-eval-01/runs/AR04A_CONTEXT_TRACE_SUMMARY.json)

## 成本与请求

| 策略 | 摘要／回答请求 | 输入 Token | 输出 Token | 摘要累计 Token | 回答累计 Token | 总 Token | 应用结算 USD |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| HYBRID | 6 / 3 | 35,514 | 2,969 | 24,572 | 13,911 | 38,483 | 0.014220 |
| ROLLING_SUMMARY | 6 / 3 | 35,502 | 3,088 | 24,549 | 14,041 | 38,590 | 0.014360 |
| RECENT_WINDOW | 0 / 3 | 11,547 | 552 | 0 | 12,099 | 12,099 | 0.004128 |
| 合计 | 12 / 9 | 82,563 | 6,609 | 49,121 | 40,051 | 89,172 | 0.032708 |

各 Trial 首次出站至最后结算间隔（账本秒精度），按 HYBRID / ROLLING / RECENT 的顺序，Q02 为 7 / 7 / 2 秒，Q03 为 5 / 5 / 1 秒，Q06 为 6 / 6 / 2 秒。无用户受理至答案持久化的可比时间戳，也没有账单回执。当前复核新增 Provider 请求和费用均为零。 [历史账本](../abc-live-env-unblock-01/live_run_02/COST_LEDGER.json)
