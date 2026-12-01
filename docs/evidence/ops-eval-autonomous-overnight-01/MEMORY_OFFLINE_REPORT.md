# Personal Memory 离线验证

## 实际执行

6 个独立本地 SQLite、Checkpoint、Session、Run、Grant 和 Pool。先用正式受理方法在已结束的源 Session 记录显式记忆，再在新 Session 进入正式 `run_assistant`、Model Factory、Runtime Grant 和 Ledger。每组实际 SDK 请求由 HTTPX MockTransport 接收，保留 JSON 原文，发送许可和账本以实际请求体摘要绑定。每对归一化新 Run 和当前消息 ID，剔除 Memory 块及其 provenance 后，消息和工具 Schema 一致。答案由合成响应生成并持久化。保护表前后一致，未发起 MCP、未生成业务观察或自动归纳任务。

| 场景 | ON 选中 | OFF 选中 | 目标值实际出站 ON / OFF | 估算 SDK 输入 ON / OFF | 冻结项观察 |
| --- | ---: | ---: | --- | ---: | --- |
| M1 格式跨会话 | 1 | 0 | 1/1 vs 0/1 | 2917 / 2822 | 源消息和记忆版本可追溯 |
| M2 同 key 更正 | 1 | 0 | 1/1 vs 0/1 | 2909 / 2821 | ON 仅 v2，旧值两组均未出现 |
| M3 档案噪声 | 3 | 0 | 1/1 vs 0/1 | 3082 / 2817 | ON 两条无关记忆都到达 SDK |

输入估算来自本地估算器，增量分别为 95、88、265 Token。6 组各一次合成 SDK 发送，真实 Provider 和费用均为零。约 1.49–1.80 秒是本机离线执行时间。三对真实回答、噪声的答案误用率、成本与供应商账单均为 NOT_RUN。

## 安全与限制

既有定向安全回归第一组 6/6，通过 active、expired、source changed、revoked、独立 owner 设置和显式当前用户文本写入的检查。第二组 1/1，验证关掉个人记忆后，同 Session 的旧回答和摘要不会在重新组装时带回个人记忆。既有用例依其预定测试阶段执行，无 AR-04B 结果变更。Memory 与当前用户请求发生自然语言冲突时的实际模型行为未测。

本实验在新 Session 第一回合对照持久个人档案暴露，打开档案的两条可合法读取的无关内容也会发送。该结果支持查询无关的选择风险，尚无真实任务完成收益或查询相关召回效应。工件使用专门构造的值，无真实用户数据。

## 复现及证据

在候选工作树根目录执行，使用已验证的 Python 3.14 环境和新的仓库外目录。

```powershell
$env:PYTHONPATH = (Join-Path $PWD 'docs/evidence/ops-eval-01-a/runs') + ";" + $PWD
$env:OPSPILOT_AUDIT_DENIED_LOG = (Join-Path (Get-Item ..).FullName 'memory-recheck.network-denied.log')
python docs/evidence/ops-eval-autonomous-overnight-01/memory_probe.py --out ../memory-recheck
python -m pytest -q tests/test_c01_b2_live_01_hf02_memory.py::test_existing_memory_currentness_matches_recall_and_actual_consolidator_input tests/test_c01_b2_a_personal_memory.py::test_recall_setting_is_independent_per_trusted_owner tests/test_c01_b2_a_personal_memory.py::test_personal_memory_write_is_bound_to_explicit_current_user_text
python -m pytest -q tests/test_c01_b2_a_personal_memory.py::test_disabling_personal_memory_reassembles_same_session_history_and_summary
```

[六组结果](MEMORY_RESULTS.json) · [逐组 SDK 和状态原件](memory_raw/) · [SHA-256](MEMORY_EVIDENCE_HASHES.json) · [项目内安全日志](logs/memory-safety.log) · [摘要回流日志](logs/memory-derived.log) · [费用提案](MEMORY_BUDGET_PROPOSAL.json)

Python 防护为进程内网络防护。未部署 OS 级沙箱。冻结源文件的初版清单由 Windows CRLF 工作树生成，运行前在 `cd8ca00e` 以规范 Git LF 字节修正，冻结场景、题面和 Gold 内容相同。复验以清单绑定的 Git Blob 字节为准。
