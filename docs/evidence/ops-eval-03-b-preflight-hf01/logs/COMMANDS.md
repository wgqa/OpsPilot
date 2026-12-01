# 执行和离线复查

在独立工作树仓库根目录执行，Python 为已装锁定依赖的虚拟环境。唯一获授权的新 Trial 已执行。共享 Git 目录的排他文件记录这次授权消耗。

```powershell
$py = 'D:/学习/agent新项目/.venv/Scripts/python.exe'
$out = 'D:/Temp/ops-eval-03-b-hf01-20261201'
$stage = 'docs/evidence/ops-eval-03-b-preflight-hf01'
# 唯一 A 执行，85a0b7ee6b696716782255928d3e63ad9ad45e0a
pwsh -NoProfile -File "$stage/run-offline.ps1" -PythonExe $py -OutputDir "$out/mock-01"

# 只读评分，不创建 Runtime
$env:PYTHONPATH = (Get-Location).Path
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
& $py "$stage/score_hf01.py" "$stage/raw/mock-01/A-PROTOCOL" --out "$out/score-replay.json"

# 纯离线定向回归，仍加载 Python 本地回环网络隔离
$repo = (Get-Location).Path
$fence = Join-Path $repo 'docs/evidence/ops-eval-01-a/runs'
$env:PYTHONPATH = "$fence;$repo"
$env:OPSPILOT_ASSISTANT_PROVIDER_ENABLED = '0'
$env:OPSPILOT_ASSISTANT_RUNTIME_ENABLED = '0'
$env:OPSPILOT_LEGACY_PROVIDER_ENABLED = '0'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
$env:OPSPILOT_AUDIT_DENIED_LOG = "$out/tests-final.network-denied.log"
& $py -m pytest -q -p no:cacheprovider --basetemp "$out/pytest-final" "$stage/test_hf01_offline.py" docs/evidence/ops-eval-03-b-preflight/test_preflight.py
```

第一次正式执行和第二次评分在此阶段使用同一份请求、响应、数据库快照和 Python 文本日志。单独保存父版失败和 HF01 新结果。
