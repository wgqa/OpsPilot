# 离线复查

本轮实际执行日志与零费用 PrepareLocal 记录见 [logs](logs/)。唯一一次正式命令从同仓库干净 detached worktree 的批准 Execution SHA 启动，使用原授权、独立审阅及本地外部 CredentialConfig。文件内容及本地凭据摘要保留于仓库外。生产 Runtime 读取实际 Python 3.14.0 和此前已哈希的相同依赖版本，详见 [执行检查](EXECUTION_CHECK.json)。

使用只读原始证据可重复评分与对账。以下命令使用没有既有文件的外部输出路径，进行零额外 Provider 请求。初次输出留在原路径。

```powershell
$python = 'D:/学习/agent新项目/.venv/Scripts/python.exe'
$env:PYTHONPATH = (Join-Path (Get-Location).Path 'docs/evidence/ops-eval-01-a/runs') + ";" + (Get-Location).Path
$env:OPSPILOT_AUDIT_DENIED_LOG = 'D:/Temp/context-live-replay.network-denied.log'
$env:PYTHONDONTWRITEBYTECODE = '1'
$stage = 'docs/evidence/ops-eval-04-a-live-01'
$score = 'D:/Temp/context-live-program-replay.json'
& $python 'docs/evidence/ops-eval-04-a-live-prep/score_context.py' --campaign "$stage/raw" --out $score
& $python "$stage/reconcile.py" --campaign "$stage/raw" --score $score --out 'D:/Temp/context-live-reconciled'
```

正式评分在停止组返回 1 并写出报告，记录这一停止后的正常非零退出。取证保留了原始 UTF-8 byte hash、出站许可、响应、Domain 快照和程序评分。临时 SQLite 与 Checkpoint 保留在本地外部输出。
