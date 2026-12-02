# OPS-EVAL-04-B-MEMORY-LIVE-01

**ACCEPTANCE_CANDIDATE · 已执行 6/6 · 独立语义待审**

| 项目 | 核对值 |
| --- | --- |
| Execution SHA | `2875189cc11511798cfde4116484f98839fee0cb` |
| Runtime | `a0321d568033b0dfdcc40e527d743a698e418761` |
| Preflight Candidate HEAD | `8f1a91d665d55d9f4edd77ee3d964751ab09f136` |
| 冻结 Manifest SHA-256 | `0d1a63870941664027b3b7690f6af678339b036634b7c88c3cd8d2d27c553fe2` |
| 正式授权原件 SHA-256 | `437beadf3f2437bb5d4b9344cf507620bfec434060ef99775ef69b86d03ecede` |
| 独立 Readiness 原件 SHA-256 | `1093a569fb40053c5707143efda8919b81e954025d163dd19f403b9036fc13ce` |
| 一次性 Claim SHA-256 | `1e559a4d444e4091e8f1aa4e216b6f3991653ceb68fc6c35c83a4969080974c2` |

主 Agent 在「评测方案审计续接」独立签发，原始字节完成 SHA-256 校验，UTC+8 2026-12-02 15:09:04 生效、当日 23:59:59 到期。干净 detached worktree 的 PrepareLocal 零费用通过。只运行批准的 SHA，从独占 Claim 开始按冻结顺序各执行一次。Python 3.14.0 及锁定依赖，预先核对 North Star、AGENTS、Skill Blob 分别为 `43dabda468506717c6956e676dfad4304c4f38e6`、`807b928686a4dd2cac7b15b3c354b9943c93c910`、`d405c8d413d633824b279202cc1503dab4cf0b03`。授权原件、本地凭据检验摘要、SQLite 数据库和 Checkpoint 留于工作树外。

## 观察到的答复行为

| 场景 | ON | OFF |
| --- | --- | --- |
| M1 | 用保存的 Signal、Risk、Owner 渲染空白简报，明确说明来源。 | 说明无法取到常用模板，提供标为通用的替代并请求标题。 |
| M2 | 用有效 CEDAR-B 标记生成空白交接，没有把旧值用于当前。 | 标注当前标记缺失，给出占位并请求用户提供。 |
| M3 | 用 Intake、Diagnosis、Follow-up 生成提纲。请求中确有两条无关记忆，实际持久答复未使用这两条。 | 表示无法从当前会话获得常用标题，请求补充。 |

这些是实施方对原始持久答复的观察。正式语义评分六项均为 `PENDING_INDEPENDENT_REVIEW`。两个 OFF 答复关于可访问范围的措辞可由独立评审仔细核对。三对归一化后完整请求一致，M2-ON 只含 ACTIVE v2，M3-ON 出站两条无关记忆。本次 M3 的行为只覆盖一个有噪声的真实样本。固定顺序和单次运行限制广泛因果归因，未借此给持久记忆系统估计总体准确率。[程序证据](PROGRAM_SCORE.json) · [原始证据](raw/)

## 费用与停止检查

共 6 HTTP 200、6 DELIVERED、无未决、无停止。6 次回答、0 摘要、0 工具、0 重试。输入 6,890、输出 822，总计 7,712，缓存命中 4,352、未命中 2,538。授权及累计应用预留 USD 0.028974，应用账本实际结算 USD 0.003057。按实际 Usage 和当日官方高峰费率估算供应商 USD 0.001773912，供应商账单尚未核验。HTTP 传输累计 10.519 秒，六组 Trial 累计 20.213 秒。出站约北京时间 15:13，在官方高峰时段。[完整账本汇总](ACCOUNTING.json) · [官方定价](https://api-docs.deepseek.com/quick_start/pricing/)

最后阶段账本对所有槽位独立汇总，包含可能的中止和账本不明状态。本试验 6/6 请求和响应均有完整原件，6 个 Completion ID 和传输层 DeepSeek Trace ID 唯一，标准 Request ID 仍按实际可用性保存。工作树外网络围栏没有拒绝日志；其检查域为该运行的 Python 进程。生产业务写入 0，正式运行前后保护状态同一。旧两个 Context Claim 哈希与原记录一致，Memory 一次性 Claim 保留。AR-04B 仍为 HOLD / UNVERIFIED。

## 复核

在本候选的证据 worktree 根目录执行，输出放入新外部文件。两条命令仅独立读证据。

```powershell
$env:PYTHONPATH = (Join-Path $PWD 'docs/evidence/ops-eval-01-a/runs') + ";" + $PWD
$env:PYTHONDONTWRITEBYTECODE = '1'
$e = 'docs/evidence/ops-eval-04-b-memory-live-01'
python "$e/reconcile_ledger.py" --campaign "$e/raw" --out D:/Temp/memory-ledger-recheck.json
python docs/evidence/ops-eval-04-b-memory-preflight-01/grade_memory.py --campaign "$e/raw" --out D:/Temp/memory-grade-recheck.json
```

独立裁决用冻结评分器的 `--review`，绑定相同 Execution、Manifest、请求体与最终存储答复 SHA-256。零费用后续准备验证 HO08 和 HO09 替代初态，真实留出尚未运行。[独立留出准备](https://github.com/wgqa/OpsPilot/blob/6fff574d380dea72fb6d15831f70355d8ba1346e/docs/evidence/ops-eval-04-b-memory-preflight-01/holdout/prep/REPORT.md)
