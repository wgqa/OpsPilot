# 实际执行命令

Windows PowerShell，从隔离仓库根目录执行，下列 prefix 对应实际记录。

```powershell
$python = 'D:/学习/agent新项目/.venv/Scripts/python.exe'
$work = 'D:/Temp/ops-eval-02-b-20261201'
& (Get-Process -Id $PID).Path -NoProfile -File docs/evidence/ops-eval-02-b/run-offline.ps1 -PythonExe $python -OutputDir "$work/campaign-01"

$env:PYTHONPATH = (Get-Location).Path
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONIOENCODING = 'utf-8'
& $python docs/evidence/ops-eval-02-b/audit_replay.py --out "$work/replay-02.json"
& $python docs/evidence/ops-eval-02-b/score_fixtures.py "$work/campaign-01" --out "$work/score-02.json"

$repo = (Get-Location).Path
$fence = Join-Path $repo 'docs/evidence/ops-eval-01-a/runs'
$env:PYTHONPATH = "$fence;$repo"
$env:OPSPILOT_ASSISTANT_PROVIDER_ENABLED = '0'
$env:OPSPILOT_ASSISTANT_RUNTIME_ENABLED = '0'
$env:OPSPILOT_LEGACY_PROVIDER_ENABLED = '0'
$env:LANGSMITH_TRACING = 'false'
$env:LANGCHAIN_TRACING_V2 = 'false'
$env:OPSPILOT_AUDIT_DENIED_LOG = "$work/regress-02.network-denied.log"
& $python -m pytest -q -p no:cacheprovider --basetemp "$work/pytest-02" tests/test_r2_ar03_integrated_journey_01.py::test_j1_material_protocol_comparison_and_checklist_without_binding tests/test_ar02_runtime.py::test_mixed_scope_denial_retains_legal_query tests/test_ar02_ar03_integration_01.py::test_product_01_same_session_material_current_check_and_event_correction
& $python -m pytest -q -p no:cacheprovider --basetemp "$work/pytest-trace" docs/evidence/ops-eval-02-b/test_trace_capture.py
```

首次 pytest 未指定 basetemp，默认路径权限异常。首次校准及首次评分的命令相同，输出文件序号为 01。首次执行、取证未重跑。3 个成功的回归在显式的新隔离 basetemp 中重跑，网络防护无拒绝日志。
