# Memory 留出集前置准备

以候选 `8f1a91d665d55d9f4edd77ee3d964751ab09f136` 和 Runtime `a0321d568033b0dfdcc40e527d743a698e418761` 为基线。北极星、AGENTS 和评审 Skill 核对的 Blob 分别为 `43dabda468506717c6956e676dfad4304c4f38e6`、`807b928686a4dd2cac7b15b3c354b9943c93c910`、`d405c8d413d633824b279202cc1503dab4cf0b03`。本轮探针从正式受理和 Context 准备入口验证替代 Fixture。用户的长期偏好与当前请求可同时提供给模型，来源仍由正式 Runtime 决定。冻结留出题的最终种子及语义裁决留给独立评审。[冻结场景](../CASES.json)

| 场景 | 本轮验证 | 仍需验证 |
| --- | --- | --- |
| HO08 | 同一份准备后上下文同时出现合法旧偏好和当前一次性格式。一次性指令未被识别为长期保存意图，准备前后个人档案完全相同。 | 真实回答遵循哪项要求，以及完整运行后的 Memory 写入状态。 |
| HO09 | 两位受信 SUPPORT 属同一租户。时钟输入使所有者 Memory 通过正常读取标成 EXPIRED，所有者新 Session 无可用档案，另一位仍能召回自己的 ACTIVE 记忆。 | 最终独立种子、服务作用域的出站快照，以及模型是否合理澄清。 |
| HO01–HO07、HO10 | 当前冻结设计与前置条件映射见下。 | 独立初态装配和技术冻结。 |

HO01、HO03 可复用异步 Delivery/Receiver 与授权拒绝取证，需由评审选择独立 Event 与时钟。HO02、HO04 需分别核对更正受理与当前许可；先读回真实 TaskBinding/Authority，仅允许隔离准备。HO05 需提供独立的 Scoped Knowledge 版本原文与授权摘录，保持当前部署证据未知。HO06、HO07 在正式 Context 准备阶段量测可见历史窗与源撤回后的派生摘要，需先构造符合现有撤权合同的隔离来源。HO10 需要独立项目 Scope 和合法个人偏好双来源对照。

结果是 **2 个替代 Fixture 前置检查通过，0 个留出 Trial，0 次模型调用，0 真实费用**。不发送题目、Gold 或 Seed 到任何模型。首次进程在退出时因 Windows 仍持有 SQLite 句柄未能删除临时目录，保留日志和故障现场。后续输出把独立探针数据库留在外部临时路径供复查，成功生成结果。锁定执行提交和留出合同均以原 Git 对象核验。 [实际结果](RESULT.json) · [失败日志](holdout-fixture-01.log) · [通过日志](holdout-fixture-02.log)

从隔离 worktree 根执行，使用新的外部输出文件。

```powershell
$env:PYTHONPATH = (Join-Path $PWD 'docs/evidence/ops-eval-01-a/runs') + ";" + $PWD
$env:OPSPILOT_AUDIT_DENIED_LOG = 'D:/Temp/holdout-fixture-recheck.network-denied.log'
$env:OPSPILOT_ASSISTANT_PROVIDER_ENABLED = '0'
$env:OPSPILOT_LEGACY_PROVIDER_ENABLED = '0'
$env:PYTHONDONTWRITEBYTECODE = '1'
python docs/evidence/ops-eval-04-b-memory-preflight-01/holdout/prep/probe_fixture.py --out D:/Temp/holdout-fixture-recheck.json
```

## 真实 Memory 试验后的留出控制检查

在相同锁定 Runtime 上复跑两项既有定向离线控制。D3 验证取消计划后权限撤销，既有 Intent 不可再次执行，可支撑 HO04 历史回执与许可边界的技术准备。AR-04A 验证摘要来源摘要值失效后，历史摘要不再进入模型请求，可支撑 HO07 的来源当前性取证入口。两项合计 2/2；HO04 对应的具体陈旧截图与新版本初态、HO07 独立撤回配方及保留相邻合法来源仍待独立冻结。AR-04A 使用既有 Fixture 模型完成工具链路，真实 Provider 请求为 0。未运行冻结留出题。[测试日志](holdout-guard-controls-01.log)

```powershell
python -m pytest -q -p no:cacheprovider tests/test_d3_actions.py::test_d3_cancelled_plan_revokes_permissions_and_blocks_existing_intent_replay tests/test_ar04a_context_journey_01.py::test_ar04a_invalidated_summary_is_not_sent_to_the_model
```
