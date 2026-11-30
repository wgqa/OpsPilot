# 失败、阻断和未验证记录

| 记录 | 实际观测 | 处理与状态 |
|---|---|---|
| E03-D 正式候选及复跑 | GET scope 返回 `orders-callback`。PUT 原冻结的 `orders-async-demo` 返回 403 `KNOWLEDGE_SCOPE_DENIED`。独立只读快照确认零消息、零 Run、零绑定、零 Observation。 | `BLOCKED / NOT_RUN`。原题及 scope 保持冻结。这是锁定 Runtime 的可执行性缺口。见 [原始响应](runs/E03-D-SCOPE.json)。 |
| campaign-01 | 采集层查询了不存在的 `s3_task_resources.contract_version`，三题都在进入 Worker 前结束，采集进程也报告同一错误。 | 仅更正专项只读 SQL。原 `execution-error.log` 与 `collector-error.json` 保留。 |
| campaign-02 | E03 得到预期 403，早期 Runner 按 `detail` 读取错误体，将其归为 HTTPStatusError。E07 两题均实际执行，早期 Grader 将审计专用的 `excluded_sources` 当成出站内容而报错。 | 保存原流程和错误判分。按正式错误体的 `code` 判断阻断。Grader 按锁定的投影规则重新核对实际输入。 |
| campaign-04 | 记录了完整实际 Tool Schema 后两端描述仅有尾部换行差异，字节等值条件拒绝轨迹，首次校准随基准断言中止。 | 同时保留原始 Schema，比较时只统一描述末尾的换行；不丢弃参数约束。保留原 `grade.json` 便于复查。 |
| campaign-05 | 真实 Trial 和 12 项校准产生了预期结论，但两张授权种子表默认时间戳不同，原聚合器拒绝配对。 | 保留原聚合结果。之后跨 Trial 仅对两个 reset 时间戳使用政策内容摘要，版本和权限均完整比较，保护表前后哈希保持全量。 |
| 合成异常与错判负例 | 缺关键证据、Run SUCCEEDED 但答案错、把 202 当作完成、错误 Event、旧 Observation、无依据 SLA、缺整条 Trace、越权、未运行、Grader 异常。 | [GRADER_CALIBRATION.json](GRADER_CALIBRATION.json) 保留预期、实测和错配记录。Grader 异常输出 `EVALUATOR_ERROR / UNVERIFIED`，独立于 Agent 状态。合成输入见 [SYNTHETIC_BUNDLES.json.gz](runs/SYNTHETIC_BUNDLES.json.gz)。 |
| 真实模型、浏览器及遗留门禁 | 真实 Provider 语义推理、线上计费、浏览器 UI、全量既有 Gold 回归均未运行。 | E07-D/P 语义审核为 `PENDING`。AR-04B 单列 `HOLD / UNVERIFIED`，无通过证据。 |

所有历史离线尝试及本轮得分在 [ATTEMPTS.zip](runs/ATTEMPTS.zip) 按 campaign 分目录保存，便于比较修复前后的评分器行为。
