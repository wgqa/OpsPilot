# 本轮实际命令和可重放入口

在 Windows PowerShell 的独立仓库根目录执行。虚拟环境使用锁定依赖。以下三个 Mock 批次对应已经归档的原始过程，第二和第三个恢复入口只适用于本轮保存的特定停止原因。

```powershell
$py = 'D:/学习/agent新项目/.venv/Scripts/python.exe'
$out = 'D:/Temp/ops-eval-03-b-20261201'
$offline = 'docs/evidence/ops-eval-03-b-preflight/run-offline.ps1'
# e6fa68de9efa06113d106d087b7a73ba1e43e97b
pwsh -NoProfile -File $offline -PythonExe $py -OutputDir "$out/campaign-01"
# d712f282b90876197444382b6b6fdb804ecd8361
pwsh -NoProfile -File $offline -PythonExe $py -OutputDir "$out/campaign-02" -RemainingFrom "$out/campaign-01"
# ff27b4b7d8a2e53e52dc4c1ed7cda87332173493
pwsh -NoProfile -File $offline -PythonExe $py -OutputDir "$out/campaign-03" -ResumeC "$out/campaign-02"

$repo = (Get-Location).Path
$fence = Join-Path $repo 'docs/evidence/ops-eval-01-a/runs'
$env:PYTHONPATH = "$fence;$repo;$(Join-Path $repo 'tests')"
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:OPSPILOT_ASSISTANT_PROVIDER_ENABLED = '0'
$env:OPSPILOT_ASSISTANT_RUNTIME_ENABLED = '0'
$env:OPSPILOT_LEGACY_PROVIDER_ENABLED = '0'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
$env:OPSPILOT_AUDIT_DENIED_LOG = "$out/readback.network-denied.log"
& $py docs/evidence/ops-eval-03-b-preflight/read_c_outcome.py "$out/campaign-02/C-HISTORY-EVENT"
$env:OPSPILOT_AUDIT_DENIED_LOG = "$out/tests.network-denied.log"
& $py -m pytest -q -p no:cacheprovider --basetemp "$out/pytest-01" docs/evidence/ops-eval-03-b-preflight/test_preflight.py docs/evidence/ops-eval-02-b/test_trace_capture.py
```

可从 Git 文本证据直接重放同一份评分，无需任何数据库、Worker 或模型。

```powershell
$stage = 'docs/evidence/ops-eval-03-b-preflight'
$env:PYTHONPATH = (Get-Location).Path
& $py "$stage/grade.py" "$stage/raw/campaign-01/A-PROTOCOL" "$stage/raw/campaign-02" --out "$out/grades-replay.json"
& $py docs/evidence/ops-eval-02-b/audit_replay.py --out "$out/legacy-replay.json"
```

旧校准在 Windows 工作树中若经过 CRLF 转换，用 Git Blob 比对原始 SHA-256。本轮重新生成的校准结果与旧 Git 对象一致。
