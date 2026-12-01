# 离线复现与证据定位

从候选分支的干净隔离工作树、已按仓库 `requirements.lock.txt` 配置的 Python 环境启动。以下 PowerShell 命令的输出全部位于仓库外。每次使用新的输出目录，避免覆盖既有日志。Snapshot 测试读当前锁定 Runtime，不使用用户现有 Demo 或工作区 `.env`。

```powershell
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONPATH = (Join-Path (Get-Location).Path 'docs/evidence/ops-eval-01-a/runs') + [IO.Path]::PathSeparator + (Get-Location).Path
$experiment = Join-Path ([IO.Path]::GetTempPath()) ("ops-context-" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $experiment | Out-Null
$env:OPSPILOT_NETWORK_DENIED_LOG = Join-Path $experiment 'network-denied.log'
$slice = 'docs/evidence/ops-eval-04-a'
python "$slice/replay_history.py" --out "$experiment/replay"
python "$slice/validate_context.py" --out "$experiment/mock"
python "$slice/verify_context_capture.py" --capture "$experiment/mock" --out "$experiment/mock/CAPTURE_VERIFICATION.json"
python -m pytest -q -p no:cacheprovider --basetemp "$experiment/pytest" `
  'tests/test_ar04a_context_journey_01.py::test_ar04a_task_scope_does_not_reuse_chat_summary' `
  'tests/test_ar04a_context_journey_01.py::test_ar04a_invalidated_summary_is_not_sent_to_the_model'
```

- 历史提取是 Git 与 gzip 离线重放。矩阵中各 Dispatch 的 JSONL 行号指解压后的源归档；单案副本仍保留上述对应的原始行。Ledger SHA 和源文件 Blob 可在 [冻结摘要](FROZEN_HASHES.json) 和 [证据字节哈希](EVIDENCE_HASHES.json) 复核。
- Q1 使用原有 `sitecustomize` Python 网络保护、隔离 SQLite、临时 Checkpoint、合成 SDK 凭据与 HTTPX MockTransport。Python 网络保护并非 OS 级沙箱。历史重放不创建任何发送许可。Q1 使用正式预算许可，但传输层只接受合成 HTTP。两个现有定向测试使用各自离线 Fixture。测试输出见 [日志](logs/)。
- Mock 单案 JSON 包含 HTTPX 捕获并解析的实际 SDK `messages`、`tools` 和 `tool_choice`、实测正文哈希、合成响应、Grant/Ledger 和 Domain Manifest。保存的是已解析字段与佐证的字节摘要，未保存请求头及原始 JSON 字节串。Q1 独立读回证据包含实际持久摘要、代际、游标与每项合法来源。换 DB 重跑的随机 ID、时长和哈希可不同，相同策略的源内容及选择范围可复查。
- 需正式执行新对照时，应在独立授权后把新 Manifest 绑定到正式发送的精确执行版本和合适的压缩发送检查。现有离线脚本只有 Mock 路径且不读取 Gold；运行时输入仅来自冻结题面、历史原文、正式 Runtime 控制制品和当次持久摘要。
