# 复现及后续准入

在隔离工作树安装 `requirements.lock.txt` 依赖。路径均使用独立且未创建的外部目录。本轮使用 Python 3.13 与 Windows。发起账单之前，用户与主 Agent 要分别提供新的有效记录。仓库中的 SEND_READINESS 是实现候选。

```powershell
$python = 'D:/学习/agent新项目/.venv/Scripts/python.exe'
$stage = 'docs/evidence/ops-eval-04-a-live-prep'
$env:PYTHONPATH = (Join-Path (Get-Location).Path 'docs/evidence/ops-eval-01-a/runs') + ";" + (Get-Location).Path
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONIOENCODING = 'utf8'
$env:OPSPILOT_AUDIT_DENIED_LOG = 'D:/Temp/context-waterline.network-denied.log'
& $python "$stage/probe_waterline.py" --out 'D:/Temp/context-waterline'
$env:OPSPILOT_AUDIT_DENIED_LOG = 'D:/Temp/context-gate.network-denied.log'
& $python -m pytest -q -p no:cacheprovider --basetemp 'D:/Temp/context-gate' "$stage/test_context_entry.py"
```

在与本仓库共享 Git common-dir 的干净 detached worktree checkout 所报告的 Execution SHA。零费用候选入口只需下列命令。真实阶段的主 Agent 以输出里的 identity 为准，重新核对官方价格及路由。

```powershell
& "$stage/run-authorized.ps1" -PythonExe $python -OutputDir 'D:/Temp/context-exact-sha'
```

另一个阶段的输入记录全部在仓库外。用户授权要精确复用 `candidate.json` 的 identity，并按用户的明确决定加上 `source=USER_EXPLICIT_NEW_AUTHORIZATION`、`status=APPROVED`、`mode=SDK_PROVIDER`、带时区的 `issued_at` 和 `expires_at`。主 Agent 的独立记录绑定同一 identity、新授权文件原始字节的 `authorization_sha256`、官方路线与日期价格、审阅时间与有效期。启动器复用前一轮接纳的审阅字段。主 Agent 本轮尚未签署该发送记录。

未来已有以上记录后，使用 `run-authorized.ps1 -PrepareLocal`，同时提供 `-PythonExe`、`-OutputDir`、`-AuthorizationRecord`、`-ReadinessRecord` 和 `-CredentialConfig`。它只验证本地配置并生成 `local_precheck.json`，凭据摘要仅留本地。实际执行是单独的用户授权步骤，需要 `-ExecuteSha`、相同授权和审阅、`-LocalPrecheck`、相同凭据及新输出目录。若已产生一次性 Claim，须保留它并终止后续启动。文件校验及 Python 网络保护不等同于 OS 级沙箱。

正式试验结束后，提供同一实验目录给 `score_context.py --campaign <外部实验目录> --out <新结果.json>`。评分程序只读执行证据、单独加载冻结 Gold，对缺失、UNKNOWN 和未执行项输出明确状态。Mock 评分仅由离线测试直接调用并标记为合成。
