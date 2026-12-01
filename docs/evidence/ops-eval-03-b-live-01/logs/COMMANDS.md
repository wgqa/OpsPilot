# 本轮执行记录与离线复查

在 Windows PowerShell 的隔离工作树内，使用仓库锁定依赖。以下命令只执行本地测试和主题任务的准入检查。

```powershell
$python = 'D:/学习/agent新项目/.venv/Scripts/python.exe'
$out = 'D:/Temp/ops-eval-03-b-live-01-20261201'
$stage = 'docs/evidence/ops-eval-03-b-live-01'
$repo = (Get-Location).Path
$fence = Join-Path $repo 'docs/evidence/ops-eval-01-a/runs'
$env:PYTHONPATH = "$fence;$repo"
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONIOENCODING = 'utf-8'
$env:OPSPILOT_AUDIT_DENIED_LOG = "$out/pytest.network-denied.log"
$env:OPSPILOT_ASSISTANT_PROVIDER_ENABLED = '0'
$env:OPSPILOT_ASSISTANT_RUNTIME_ENABLED = '0'
$env:OPSPILOT_LEGACY_PROVIDER_ENABLED = '0'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
& $python -m pytest -q -p no:cacheprovider --basetemp "$out/pytest-final" "$stage/test_live_gate.py" docs/evidence/ops-eval-03-b-preflight-hf01/test_hf01_offline.py docs/evidence/ops-eval-03-b-preflight/test_preflight.py

# 检查这个 SHA 时的实际调用，无真实执行参数
pwsh -NoProfile -File "$stage/run-authorized.ps1" -PythonExe $python -OutputDir "$out/inspect"
# 缺独立审阅和本地核验的反例，定位到预期拒绝；提供的文件名刻意不存在
pwsh -NoProfile -File "$stage/run-authorized.ps1" -PythonExe $python -OutputDir "$out/refused" -ExecuteSha 543d73a9218ef8277a61a37ce5c1145bfae43706 -CredentialConfig "$out/no-key-read.cfg"
```

本轮未执行真实启动命令。只有未来存在真实采集文件时才运行 `score_campaign.py <原始证据目录> --out <新报告目录>`。评分进程没有真实模型调用。
