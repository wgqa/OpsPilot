# Memory 真实运行准入草案

预演使用精确 Execution SHA `2875189cc11511798cfde4116484f98839fee0cb`。正式运行的 worktree 必须 detached 至该 SHA；新增证据和评分候选 HEAD 用于评审。新 Campaign `OPS-EVAL-04-B-MEMORY-LIVE-01`。冻结 Manifest Git Blob 字节 SHA-256 `0d1a63870941664027b3b7690f6af678339b036634b7c88c3cd8d2d27c553fe2`。目前真实费用授权 USD 0，独立发送准入待签。独立的执行绑定字段见 [候选记录](SEND_READINESS_CANDIDATE.json)。

[DeepSeek 官方定价](https://api-docs.deepseek.com/quick_start/pricing/) 2026-12-02（北京时间）显示 `deepseek-flash` 路由 DeepSeek-V4.1-Flash-1017。每百万 Token 命中输入、未命中输入、输出，高峰 USD 0.006、0.30、1.20，低谷 USD 0.003、0.15、0.60。每次最多 12,000 输入和 1,024 输出，向上取整预留 4,829 μUSD，六次上限 28,974 μUSD，30 秒、零重试。最新官方路由和定价由独立评审在正式批准当天再次核实。预留按高峰全未命中计算，Usage 超界、网络异常、工具回复或账本未决会阻断后续组。

## 外部文件字段

| 文件 | 评审方或用户待填写 |
| --- | --- |
| 用户授权 | 候选记录中的全部 identity 字段，`source=USER_EXPLICIT_NEW_AUTHORIZATION`、`status=APPROVED`、`mode=SDK_PROVIDER`，带时区的 `issued_at` 和 `expires_at`，附用户授权原文。 |
| 主 Agent Readiness | 相同 identity、授权文件原始字节 `authorization_sha256`、`source=MAIN_AGENT_REVIEW`、`status=READY_FOR_ONE_AUTHORIZED_EXECUTION`、`mode=SDK_PROVIDER`、`independent_main_agent_review=true`、带时区的 `reviewed_at` 和 `expires_at`，以及报价和路由的 `official_price_check`。 |
| 本地 PrepareLocal | 正式启动器输出，绑定凭据摘要与上述身份。三份文件及凭据留在 worktree 外。 |

实施方只提交草案。原准入正反用例使用临时合成记录只验证字段、身份、SHA、证件字节关联和到期，没有创建真实 Claim。实际精确 worktree 缺授权运行出口拒绝在凭据读取和发送之前。[拒绝日志](logs/exact-blocked-01.log)

## 复现

从独立的评测 worktree 根运行。把示例输出改为新的外部目录。

```powershell
$stage = 'docs/evidence/ops-eval-04-b-memory-preflight-01'
$python = 'D:/学习/agent新项目/.venv/Scripts/python.exe'
& "$stage/run-authorized.ps1" -PythonExe $python -Mock -OutputDir 'D:/Temp/memory-sdk-mock-new'
$env:PYTHONPATH = (Join-Path $PWD 'docs/evidence/ops-eval-01-a/runs') + ";" + $PWD
$env:OPSPILOT_AUDIT_DENIED_LOG = 'D:/Temp/memory-offline-check.network-denied.log'
$env:PYTHONDONTWRITEBYTECODE = '1'
& $python "$stage/audit_archive.py"
& $python "$stage/grade_memory.py" --campaign 'D:/Temp/memory-sdk-mock-new' --out 'D:/Temp/memory-sdk-mock-grade-new.json'
& $python -m pytest -q -p no:cacheprovider "$stage/test_memory_preflight.py"
```

真实运行获新授权后才可使用同一启动器的 `-PrepareLocal`。同时提供 `-AuthorizationRecord`、`-ReadinessRecord`、`-CredentialConfig`、`-PythonExe` 及新 `-OutputDir`。随后用同一外部原件、新输出目录、`-LocalPrecheck` 与精确 `-ExecuteSha`。共享 Git 目录创建独占 Claim，停止或完成后保留。供应商事实与费用须从 Transport + Ledger 核对，独立主 Agent 审阅另提供 `grade_memory.py --review`。无审阅的语义维持 PENDING。
