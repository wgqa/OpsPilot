# 实际执行与离线重放

正式运行只在同一 Git 仓库的新 detached Worktree 上执行，HEAD 固定为 `543d73a9218ef8277a61a37ce5c1145bfae43706`。先运行 `run-authorized.ps1 -PrepareLocal`，凭据配置、Readiness 原文件与 LocalPrecheck 均在该工作树之外且不入库。再运行一次正式 `run-authorized.ps1`，参数包含批准的 ExecuteSha、ReadinessRecord、LocalPrecheck、CredentialConfig 和新输出路径。执行日志见 [实际运行](live-01.log) 和 [凭据本地核验](prepare-local-final.log)。保留同仓库的独占 Claim。这里只记录已执行的流程。

离线复评分从报告分支干净检查出的仓库根运行，输出指向仓库外新目录，避免覆盖归档。此评分器只读取文本证据。

```powershell
$stage = 'docs/evidence/ops-eval-03-b-live-01'
$env:PYTHONPATH = (Get-Location).Path
$env:PYTHONDONTWRITEBYTECODE = '1'
& 'D:/学习/agent新项目/.venv/Scripts/python.exe' "$stage/score_campaign.py" "$stage/raw" --out '<仓库外的新复评目录>'
```
