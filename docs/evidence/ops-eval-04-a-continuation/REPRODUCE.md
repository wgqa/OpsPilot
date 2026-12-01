# 补充实验的离线核验与未来准入

本阶段只有零费用归档和入口准备。候选条款、固定顺序和请求上限见 [Manifest](LIVE_MANIFEST.json)。原实验已终止，其 Git common-dir 中的 Claim 按 [原执行摘要](../ops-eval-04-a-live-01/EXECUTION_CHECK.json)核对，补充实验使用同一 Git 仓库和独立 Claim 名称。

## 定向离线验证

从本仓库的 Python 环境运行。输出目录和网络拒绝日志放到工作树外。

```powershell
$python = 'D:/学习/agent新项目/.venv/Scripts/python.exe'
$env:PYTHONPATH = (Join-Path (Get-Location).Path 'docs/evidence/ops-eval-01-a/runs') + ";" + (Get-Location).Path
$env:OPSPILOT_AUDIT_DENIED_LOG = 'D:/Temp/context-continuation-tests.network-denied.log'
$env:PYTHONDONTWRITEBYTECODE = '1'
$stage = 'docs/evidence/ops-eval-04-a-continuation'
& $python -m pytest -q -p no:cacheprovider --basetemp 'D:/Temp/context-continuation-tests' "$stage/test_continuation.py"
```

在同一 Git 仓库的独立、干净 detached worktree 切到候选报告指定的 Execution SHA。生成准入候选无需凭据，也不会创建 Claim。

```powershell
& "$stage/run-authorized.ps1" -PythonExe $python -OutputDir 'D:/Temp/context-continuation-candidate'
```

## 仅在未来批准后使用

费用授权和主 Agent 审阅须绑定同一新 Campaign、Execution SHA、Manifest 摘要、四组范围及费用上限。审批字段继续使用 [上一阶段准入格式](../ops-eval-04-a-live-prep/REPRODUCE.md)，审阅另绑定新用户授权文件的原始字节摘要。实际授权前重新核对官方路线和价格。凭据及三份本地输入文件放到仓库外。

未来已获双重授权后，先使用本目录启动器的 `PrepareLocal` 检查配置。正式启动需同一资料、带精确 Execution SHA、新外部输出目录及本地核验结果。原 Claim 始终保留，新 Claim 与任何已用记录不得重复激活。停止后保存未运行项并收口 Context 专项。

未来评分可用 `score_continuation.py --campaign <新证据目录> --out <新评分文件>`。包装层只换 Campaign 与冻结槽位，调用 [原 Context 评分器](../ops-eval-04-a-live-prep/score_context.py)。两批结果可按 Q 和策略联合展示，按 Campaign 保留时期、缓存、Token、实际有效策略和状态，保留这轮真实语义的独立审阅流程。