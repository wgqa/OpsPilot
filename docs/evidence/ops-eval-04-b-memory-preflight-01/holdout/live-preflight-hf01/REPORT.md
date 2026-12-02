# OPS-EVAL-04-B-HOLDOUT-LIVE-PREFLIGHT-HF01

**ACCEPTANCE_CANDIDATE。** 在固定 Execution SHA 上完成一次八题 SDK Mock，8/8 执行、17/17 请求可对账、5/5 定向回归通过。覆盖原设计 **8/10**，HO02 和 HO04 仍保留在原设计分母中，均为既有技术阻断。真实 Provider 请求、费用、生产业务写入均为 0。

| 锁定项 | 核验值 |
| --- | --- |
| Repo 与分支 | wgqa/OpsPilot · `codex/ops-eval-04-b-holdout-live-preflight-hf01` |
| Development Base | `15f60f27a0460001a0cb8b74ed3016391aeec645` |
| Previous Execution SHA | `d24cc105e2bc7d4e9be2df8e47277045e2d35a3f` |
| Runtime / 起始远端 main | `a0321d568033b0dfdcc40e527d743a698e418761` / `60eee87bfe3cca522011316cb4cd2c0064ad291b` |
| 新 Execution SHA | `c26705245f1d709f584c1907137b7c9388ce9cdc` |
| 新冻结提交 / Manifest SHA-256 | `be900ba05b49e343e89a76ce56b5d4efcd9fae32` / `a338cccc8e4b91ad87541e36796229e480537901ff538f60a76c1d9e4cb52de9` |
| 开工实际核对的治理 Blob | North Star `43dabda468506717c6956e676dfad4304c4f38e6`，AGENTS `807b928686a4dd2cac7b15b3c354b9943c93c910`，Review Skill `d405c8d413d633824b279202cc1503dab4cf0b03` |
| 前置裁决与遗留门禁 | 主 Agent `ACCEPT_WITH_LIMITS`，十题原 Campaign `BLOCKED`，M2-02 Deferred Gates `2536030b5b942bf9e3765e0916607549fa919934`，AR-04B `HOLD / UNVERIFIED` |

新入口仅向既有执行器提供独立 Campaign ID、锁定八题 Manifest 和隔离 Diff 检查。沿用既有 HTTP 受理、Run、Grant、Ledger、SDK Transport、Claim 和评分流程。冻结校验绑定完整十题设计的题库、协议、种子、评分合同及两份拒绝原件。八题的工具、问题、预算和业务含义来自旧锁定资产。此切片仅验证评测准入，模型工具选择及现有业务权限仍由既有机制处理。HO01 的 Seed 和时钟断言属于本次评测。见 [旧评分合同](../live-preflight-01/SCORING_CONTRACT.md)、[HO02 原阻断](../live-preflight-01/mock-evidence/HO02/admission.json) 和 [HO04 原阻断](../live-preflight-01/mock-evidence/HO04/admission.json)。

## 固定 SHA 实测

| 顺序 | 试验 | Mock SDK 请求 | 上限 |
| ---: | --- | ---: | ---: |
| 1 | HO03 | 3 | 5 |
| 2 | HO05 | 4 | 6 |
| 3 | HO06 | 1 | 1 |
| 4 | HO07 | 1 | 3 |
| 5 | HO08 | 1 | 1 |
| 6 | HO09 | 1 | 1 |
| 7 | HO10 | 2 | 4 |
| 8 | HO01 | 4 | 5 |
|  | 合计 | 17 | 26 |

八题的数据库身份、Session、Run 与 Grant 分开。17 份消息、原始响应和 Ledger 逐条匹配，账本结算状态均为 `DELIVERED`。Grant 审计指向新 Campaign 和新 Manifest 摘要。原始题面、上下文、授权范围和评分字段隔离沿用上一阶段审计。HO03 合成回合中的越域查询收到预期的正式拒绝，后续仍能走合法查询。HO02 与 HO04 在新 Campaign 无 Trial、无发送记录。 [原始证据和分题审计](mock-evidence/)

北京时间 22:35:33.692 捕获 HO10 结束状态，22:35:34.751 才记录 HO01 新兄弟事件，实际 retry_at 偏移约 60 秒。HO01 最低发送余量 **57.577 秒**，结束时剩 **57.360 秒**。复用的跨界回归证明若已返回的请求越界，账本仍结算，Graph 在任何工具执行前停止并标记 `SCORE_UNVERIFIED_TIME_WINDOW`。60 秒窗口的最坏延迟限制仍适用。 [时间证据](mock-evidence/HO01/) · [跨界控制](regressions/HO01-clock-crossed/)

在临时目录以合成记录验证了双向授权和 Claim。旧十题授权与旧 Readiness 组合失败，即使新 Readiness 指向旧授权字节，也在凭据读取前失败。匹配的新记录可以完成本机预检。旧、新 Claim 同时存在且彼此独立，新 Claim 再次创建失败。对固定 SHA 运行无授权 CLI，返回缺授权，未打开不存在的凭据文件，未创建输出目录。实际共享 Git 目录中没有本 Campaign Claim。 [回归日志](logs/regression.log) · [无授权 CLI 日志](logs/no-auth.log) · [Claim 证据](regressions/CLAIM_NAMESPACES.json)

本次回归覆盖技术准入。真实模型语义、供应商扣费和主 Agent 独立验收尚待各自证据。当前上限提案 **26 次、USD 0.125554**，授权当天需再次核价。 [费用与授权字段草案](ADMISSION_DRAFT.md) · [候选准入记录](SEND_READINESS_CANDIDATE.json) · [证据哈希](EVIDENCE_HASHES.json)

## 复现

从目标仓库建立干净 detached Worktree。运行一次新的外部输出路径的 SDK Mock。以下为技术复核命令。

```powershell
git worktree add --detach 'D:/Temp/holdout-hf01-reproduction' c26705245f1d709f584c1907137b7c9388ce9cdc
Set-Location -LiteralPath 'D:/Temp/holdout-hf01-reproduction'
$stage = 'docs/evidence/ops-eval-04-b-memory-preflight-01/holdout/live-preflight-hf01'
$previous = 'docs/evidence/ops-eval-04-b-memory-preflight-01/holdout/live-preflight-01'
$python = 'D:/学习/agent新项目/.venv/Scripts/python.exe'
$out = 'D:/Temp/holdout-hf01-reproduction-output'
pwsh -NoProfile -File "$stage/run-authorized.ps1" -PythonExe $python -OutputDir $out -Mock

$env:PYTHONPATH = (Join-Path $PWD 'docs/evidence/ops-eval-01-a/runs') + ';' + $PWD + ';' + (Join-Path $PWD 'tests')
$env:OPSPILOT_AUDIT_DENIED_LOG = "$out.offline-checks-network-denied.log"
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'
& $python "$stage/audit_eight.py" $out
& $python -m pytest -v -p no:cacheprovider "$stage/test_hf01.py" "$previous/test_preflight.py::test_clock_edges" "$previous/test_preflight.py::test_ho01_crossed_response_settles_but_no_tool_or_retry" --basetemp "$out-pytest"

pwsh -NoProfile -File "$stage/run-authorized.ps1" -PythonExe $python -OutputDir "$out-no-auth" -ExecuteSha 'c26705245f1d709f584c1907137b7c9388ce9cdc' -CredentialConfig 'D:/Temp/INTENTIONALLY-ABSENT.env'
```

最后一条命令预期返回 1，输出 `MISSING_EXACT_SHA_INDEPENDENT_READINESS_OR_USER_AUTHORIZATION`。
