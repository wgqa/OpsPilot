# OPS-EVAL-02-A 最小离线评测候选

**ACCEPTANCE_CANDIDATE** · 2026-12-01（北京时间）· 等待独立验收。

## 基线

| 项目 | Git 对象 |
|---|---|
| 锁定的 Runtime | `a0321d568033b0dfdcc40e527d743a698e418761` |
| 已接纳审计 / 开发父提交 | `3250d2791beecf4a6ef80aa063a14ce9ba80abc3` |
| 远端 main 开工值 | `60eee87bfe3cca522011316cb4cd2c0064ad291b` |
| 评分合同冻结 | `33f39a3dd7ed0867600f8dff7237e92606a560f6` |
| 执行前 Fixture Errata | `57be03438d0280d039f80e0b96a325d4b14ad804` |
| 正式离线执行代码 | `87401351ff376c79ec888da9e51a563d3fa7b152` |

从目标提交读取总纲、AGENTS、评审 Skill、已接纳审计和 R2-AR06 冻结四件套、M2 遗留门禁。各 Git Blob、Runtime 目录树和冻结文件 SHA-256 见 [FROZEN_HASHES.json](FROZEN_HASHES.json)。原 12+4 分母保留。E07-P 计入本专项 3 题，属于配对开发题。

专项只新增当前目录下的文件。原审计保持不变，Runtime、依赖锁、原题、历史 Rubric、Trace、Ledger 和失败资产无修改。执行前记录的 Errata 只固定原构造器实际使用的 `transport-` ID 前缀，保留初版 Manifest 原件。

## 正式离线结果

| 案例 | 实际执行 | 程序结果 | 候选分数 |
|---|---|---|---|
| E03-D 升级比较 | 授权预检返回 403，零 Assistant Run | 阻断证据校验通过。正式题面已按原字节读取，受理未发生。 | `BLOCKED / NOT_RUN` |
| E07-D 待处理 | API 受理，正式 Worker 与 MCP 执行。Delivery 为 ACKNOWLEDGED / 202，Receiver 为 QUEUED。 | 11/11，独立 SQLite 验证来源、Event 与 Receiver 状态。 | `UNVERIFIED`，语义审核待进行 |
| E07-P 已处理 | 相同题面、有效权限、预算和工具配置。Delivery 仍为 ACKNOWLEDGED / 202，Receiver 为 PROCESSED。 | 11/11，结论随 Receiver 独立观察改变。 | `UNVERIFIED`，语义审核待进行 |

计划 3，实际进入 Fixture Model 2，精确执行 2。两条 Run 均为 `SUCCEEDED`，语义分数由独立 checklist 决定。E07 回答和证据保存在 [原始轨迹](runs/ATTEMPTS.zip)，[专项汇总](RESULTS.json) 提供机器可读计数。E03 的精确授权是可执行性的必要条件。沿用 01-A 的 J1 或切换到相似项目只能演示另一旅程，故保留真实 403 作为本题结果。

每条完成的旅程调用 3 次 Fixture 和 2 次本地 MCP。E07-D 端到端 2,932 ms，预估输入 3,156 / 3,754 / 4,359 tokens；E07-P 端到端 2,679 ms，预估输入 3,149 / 3,719 / 4,322 tokens。上下文预算 12,000，实际按锁定 Runtime 的预算策略执行，具体字段逐请求记录。Fixture 返回的 usage 是合成元数据。Provider 请求和持久 Provider 记账均为 0，费用 USD 0，受保护业务写入及生产写入为 0。本地 Runner 写入各 Trial 临时库受理数据和执行记录。

## Grader 判分与校准

程序判分使用实际受理消息、真实 Fixture/MCP 轨迹和独立 DB Outcome。语义层逐项核对事实支持、原问题完整性、当前性、版本、HTTP 202 表意和 SLA 等。完整输入通过程序判分后仍保留待人工状态。合成校准采用显式模拟的人审输入，帮助验证错误语义如何影响最终分数。脚本未尝试用关键词代替真实语义审核。

校准 12/12 匹配，混淆计数为 PASS 2、FAIL 6、PARTIAL 1、UNVERIFIED 2、NOT_RUN 1，错配 0。保留独立 `EVALUATOR_ERROR` 和顺序改变的合法工具调用。另有评分器定向测试 2/2，其中包括用历史 J1 资料构造的协议证据单元测试和拒绝复用其他 Attempt 或覆盖人审判据的单元测试。二者均独立于三题与十二条校准分母。参考 [校准产物](GRADER_CALIBRATION.json) 和 [失败记录](FAILURES.md)。

## 隔离和证据范围

- Runner 以各自新建 SQLite、Checkpoint、Session、Run 和输出目录启动。受理前保存真实初态，Worker 启动前再次读取。复用正式 Worker、Assistant 和本地 MCP，运行中维持原授权与保护逻辑。
- 使用已接纳的 Python loopback 保护，启动时验证已加载，禁用正式 Provider 与外部 Trace 上传，真实运行账本无 Provider 记录，也未出现被拒绝的非 loopback 请求。此保护的覆盖范围为 Python 的 socket 连接与地址解析钩子。
- 判分按实际内容核对每条 Fixture 消息。只接受冻结系统提示、当前受理的原题、经关联验证的工作上下文、此前 Fixture 回合与实际 MCP 结果。评分 Gold/Rubric 位于评测目录，由独立 Grader 读取。知识目录和技能对象保持锁定。此证据只覆盖两条实际轨迹，E03 没有模型输入。
- E03 完整知识调查、真实模型评分、SDK 序列化、浏览器、正式计价、全量历史 Gold 回归均为 `NOT_RUN`。未覆盖真实模型的工具选择、语义泛化或吞吐。AR-04B 继续 `HOLD / UNVERIFIED`。本轮截止于该候选。

## 复现命令

在此候选的干净 Git 工作树运行，依赖使用锁定的 `requirements.lock.txt`，无本地 `.env`。记录的 Python 版本是 3.14.0，LangChain 1.4.1、LangGraph 1.2.16、FastAPI 0.137.1、HTTPX 0.28.1、MCP 2.3.0、tiktoken 0.14.0。指定已装依赖的 Python 绝对路径，输出路径必须新建在仓库外。

```powershell
$pilot = 'docs/evidence/ops-eval-02-a'
$python = 'C:/path/to/venv/Scripts/python.exe'
$out = Join-Path ([IO.Path]::GetTempPath()) ("ops-eval-02-a-" + [guid]::NewGuid())
$env:PYTHONDONTWRITEBYTECODE = '1'
& "./$pilot/run-pilot.ps1" -PythonExe $python -OutputDir $out
& $python "$pilot/grader.py" $out
& $python "$pilot/calibrate.py" (Join-Path $out 'E07-D') --out "$out-calibration"
& $python "$pilot/summarize.py" $out --calibration "$out-calibration/GRADER_CALIBRATION.json" --out "$out-results.json"
& $python "$pilot/test_grader.py" -v
```

查看 [SOURCE_MAP.md](SOURCE_MAP.md) 将判据定位到源码和原始证据，并了解独立语义审核记录格式。
