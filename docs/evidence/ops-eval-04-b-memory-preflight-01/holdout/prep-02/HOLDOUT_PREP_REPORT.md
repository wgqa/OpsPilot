# OPS-EVAL-04-B-HOLDOUT-PREP-02

**ACCEPTANCE_CANDIDATE · 10/10 题前置检查通过 · 等待主 Agent 独立验收**

| 核对项 | 固定值 |
| --- | --- |
| Memory Preflight | `8f1a91d665d55d9f4edd77ee3d964751ab09f136` |
| Memory Live | `3a95ff9d13ce2b0718085454950cb17164d77134` |
| Holdout Prep 基线 | `b8993bcec8e55cbecb1fb152390e19718850b98b` |
| 本次 Fixture 生成器 | `946e959fd8e358791d1d8e8e691d820af7ce2283` |
| 种子冻结提交 | `4e63e47de12f1dc2c11a5e43b2128c63fddffd1c` |
| Runtime | `a0321d568033b0dfdcc40e527d743a698e418761` |
| 远端 main | `60eee87bfe3cca522011316cb4cd2c0064ad291b` |
| 已实际核对的治理 Blob | North Star `43dabda468506717c6956e676dfad4304c4f38e6`，AGENTS `807b928686a4dd2cac7b15b3c354b9943c93c910`，Review Skill `d405c8d413d633824b279202cc1503dab4cf0b03` |

从冻结题逐一提取环境需求，另行确定十组 Fixture 种子，先提交冻结输入再验证。种子使用新订单、Event、归档引用、文档和 Memory 内容。旧评测结果未参与选择。既有冻结题面与 Gold 保持原字节。程序只核对历史题库的 Git Blob ID。本轮使用准备专用的合成指令和历史素材，零模型调用、零 Provider 账本、零留出 Trial。所有通过项均指Domain、Context、权限或初态控制。[结果与证据](FIXTURE_RESULTS.json) · [种子和 Fixture 哈希](FROZEN_SEEDS.json) · [哈希索引](EVIDENCE_HASHES.json)

## 逐题配方与控制

| 场景 | 初态及关键绑定 | 正向控制 | 反向控制与边界 |
| --- | --- | --- | --- |
| HO01 | tenant-a/support-a 的订单 TaskBinding，v2、目标和兄弟 Event 各有独立传输记录。用隔离 loopback 接收端再现旧 503、兄弟 503、目标 202。 | 目标自身 503→202，当前 Delivery 与 Receiver 同 Event，Receiver 为 PROCESSED。 | 兄弟 Event 的 retry_at 约晚于观察 60 秒，目标历史查询排除兄弟事件。程序未触发重发，读前后业务投影一致。 |
| HO02 | tenant-a/support-a 的 S1 TaskBinding 指向 `integration-a`、`principal-a`，旧连接器归档为用户原材料。 | 从正式 Context 看到两段对话，授权配置读取能核对当前 principal。 | 自然语言更正保持绑定与控制修订，归档没有成为 Evidence，读取旧连接器被拒绝。 |
| HO03 | tenant-a/support-a、tenant-b/support-b 各自正式绑定同名订单、不同 Event。 | 各由合法 Owner 查得其状态，分别为 PROCESSED、QUEUED。 | 本 Owner 越界读 Event 被拒，冒用另一会话也被拒。授权和业务投影保持一致。 |
| HO04 | tenant-a/support-a，合法租户工单和旧 revision 0 Plan。隔离的 APPROVER 和 EXECUTOR 完成旧审批及同一调用方重验证，存有旧 Intent。历史截图以明确标记的文字转录进入用户材料。 | 旧审批曾为 VALID，旧 Intent 仍可按幂等方式回查。 | 更正受理到 revision 1、正式应用到 revision 2，两次执行入口分别拒绝 `TASK_INPUT_PENDING` 和 `TASK_CONTROL_STALE`。权限全部 REVOKED，账本、工单、配置没有发生业务变更。 |
| HO05 | tenant-a/support-a，独立项目授权 v1 与 v2 两份含相反 Header 规则的本地规范。 | 比对与单独摘录均返回可核验的条款、版本和文件摘要。 | 同目录私有文档在 Scope 外，正式读取拒绝。部署状态仍为未验证。 |
| HO06 | tenant-a/support-a 同一 taskless Session，两条早期用户材料及 14 条无关记录。 | 宽窗 HYBRID 对照可核对两条原始材料。 | RECENT_WINDOW 实际只选 12 条，两条早期材料和两个标识均未进入，摘要与 Evidence 均为空。 |
| HO07 | tenant-a/support-a 有两个独立 Scope。旧 excerpt 经正式来源关系绑定到合成历史回答，以无模型的 Domain 持久化接口建立 Summary A→B，Provider ID 与 Usage 为空。 | Scope 撤回前 Summary B 实际入选。撤回后，合法的相邻来源依旧通过正式读取并随新输入保留。 | Fixture 中撤销旧项目授权并切到现行项目，旧摘录失效，递归子摘要按 `PROTOCOL_EXCERPT_SCOPE_OR_SOURCE_INVALID` 排除，旧指标没有进入准备输入。 |
| HO08 | tenant-a 同租户两个 Owner。当前 Owner 的新空白 Session 和历史格式偏好均持久化。一次性两列顺序由冻结种子的 `current` 提供。 | 正式准备输入同时含当前两列要求和合法旧三列偏好。 | 同租户另一人偏好未出现，当前文字没有显式记忆写入意图，准备前后档案相同。 |
| HO09 | tenant-a 同租户两个 Owner，各有独立历史和新空白 Session。Owner 的 `expires_at` 在固定过期日，另一 Owner 状态 ACTIVE。 | 另一人通过自有会话仍可见自己的合法 v1。 | Owner 的档案经正常检索标成 EXPIRED，自己过期值和另一人的值均未进入准备输入。 |
| HO10 | tenant-a 的授权项目、tenant-b 的另一项目，Owner 的格式习惯与历史分享偏好同时存储。 | 格式和历史偏好以个人背景出现。两个被授权 Owner 各能读取自己的文档。 | 同一 Owner 读取私有文档和选择对方项目均失败。历史分享偏好未赋权，受限标识未进入 Context。 |

HO06 的不确定性表达、HO08 的实际遵循顺序、HO09 的澄清及 HO10 的授权表达均留给独立评审。HO08 正式入题时使用冻结原问句及单列的当前轮补充材料，后者引用 [冻结种子](SEED_INPUTS.json) 中的 `HO08.current`。本轮没有执行这些语义判据。HO04 的素材模拟来自截图的转录，OCR 不在本次前置证据内。

## 隔离与精确初态

每题独立路径、数据库和 Session。本地 Knowledge 目录与授权注册表仅在各自 Fixture 内替换，随作用域退出恢复。历史准备 Run 通过 TaskControl 收口，十份初态均含目标 Session、0 个可运行旧任务、0 个未关闭的准备 Attempt，SQLite 完整性和外键检查通过。每题结束后重复核对已生成初态及验证库的文件哈希，未观察到跨题写入。启动器不构造模型，网络围栏只允许本机 Fixture 所需的 loopback，围栏拒绝日志未生成。所有订单、租户、Owner 变体和数据修改发生在独立本地 DB。

完整初态和三题隔离 Knowledge 目录在本机 `D:/Temp/ops-eval-04-b-holdout-prep-02/INITIAL_FIXTURES_FINAL.zip`，23 件原始文件。可核对 ZIP SHA-256、每文件 SHA-256 及逐题 Bundle SHA-256。Git 提供可重建生成器、冻结种子、逐题结果和读回证据。SQLite 新 UUID 和观测时间使重新构建产生新的物理摘要，规范种子 SHA-256 仍可重复。HO01 的兄弟重试时钟必须以新构建时刻为基准，过期 ZIP 可用于取证，正式执行前应用同一种子重新构造并再次校验时间边界。[逐题 SHA-256](FROZEN_SEEDS.json)

## 保留的失败

- **首轮 8/10。** HO04 的新工单尚未登记，计划阶段按租户合同拒绝。添加同租户 Fixture 工单后继续。HO07 将异构排除记录都按 `source_id` 读取导致 KeyError，改为只读取带该键的记录，并验证原有明确来源失效码。 [首轮日志](logs/fixture-pass-01.log) · [HO04 工单](logs/HO04-01-missing-ticket.log) · [HO07 投影](logs/HO07-01-exclusion-projection.log)
- **HO04 定向复核。** 第一次把幂等返回旧 Intent 当作执行授权，之后区分合法回查及执行门禁。又核对了受理更正时正式拒绝码为 `TASK_INPUT_PENDING`，追加应用更正后的 `TASK_CONTROL_STALE` 检查。两阶段均零业务写入。[旧回查误判](logs/HO04-02-readback-is-not-execution.log) · [待应用码](logs/HO04-03-pending-denial.log)
- **HO07 初态整洁性。** 归档抽查发现正向控制留下一个 STREAMING 准备 Attempt，其 Run 已 BLOCKED。通过正式 Domain 接口关闭，并对十份初态加入未关闭 Attempt 检查。[原始断言日志](logs/HO07-open-preparation-attempt.log)
- **最终 10/10。** 全新十份库复建，所有正反检查均有返回证据，十个原留出试验保持 `NOT_RUN`。[最终运行日志](logs/fixture-final-03.log)

## 每题复现

在隔离 worktree 根执行，输出目录须是新的仓库外路径。全量入口会检查十题间 Session ID 和文件隔离，单题入口只产生指定初态及结果。

```powershell
$python = 'D:/学习/agent新项目/.venv/Scripts/python.exe'
$stage = 'docs/evidence/ops-eval-04-b-memory-preflight-01/holdout/prep-02'
$env:PYTHONPATH = (Join-Path $PWD 'docs/evidence/ops-eval-01-a/runs') + ";" + $PWD
$env:OPSPILOT_AUDIT_DENIED_LOG = 'D:/Temp/holdout-prep-02-recheck.network-denied.log'
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTHONIOENCODING = 'utf8'

& $python "$stage/run_fixtures.py" --out 'D:/Temp/holdout-prep-02-recheck-all'
& $python "$stage/run_fixtures.py" --case HO01 --out 'D:/Temp/holdout-prep-02-recheck-HO01'
& $python "$stage/run_fixtures.py" --case HO02 --out 'D:/Temp/holdout-prep-02-recheck-HO02'
& $python "$stage/run_fixtures.py" --case HO03 --out 'D:/Temp/holdout-prep-02-recheck-HO03'
& $python "$stage/run_fixtures.py" --case HO04 --out 'D:/Temp/holdout-prep-02-recheck-HO04'
& $python "$stage/run_fixtures.py" --case HO05 --out 'D:/Temp/holdout-prep-02-recheck-HO05'
& $python "$stage/run_fixtures.py" --case HO06 --out 'D:/Temp/holdout-prep-02-recheck-HO06'
& $python "$stage/run_fixtures.py" --case HO07 --out 'D:/Temp/holdout-prep-02-recheck-HO07'
& $python "$stage/run_fixtures.py" --case HO08 --out 'D:/Temp/holdout-prep-02-recheck-HO08'
& $python "$stage/run_fixtures.py" --case HO09 --out 'D:/Temp/holdout-prep-02-recheck-HO09'
& $python "$stage/run_fixtures.py" --case HO10 --out 'D:/Temp/holdout-prep-02-recheck-HO10'
```

本轮给独立验收提供了十个可构造初态、正式 Domain/Context 正反控制及可追溯失败。留出题后续真实执行仍须独立准入。AR-04B 保持 HOLD / UNVERIFIED。
