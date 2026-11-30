# 分支谱系与实验 Base

远端 HEAD 来源是本轮 `git ls-remote --heads origin`。机器附件记录 11 月 28 日两个 Trial、main、AR-03 和所有 R2-AR04/AR06 前缀分支。计数由 `git merge-base`、`git rev-list --left-right --count`、`git diff --name-only` 与 `git log` 得出。源码差异与历史文件按路径记录，runner 或 launcher 的改动单独判断。见 [谱系原始数据](runs/lineage.json)。

| Ref | HEAD | 对选定候选的关系 | 运行与证据差异 |
|---|---|---|---|
| `main` | `60eee87bfe3cca522011316cb4cd2c0064ad291b` | 祖先，候选独有 141 提交 | 正式主线，可当历史对照。当前条件投影、长期记忆与 R2 调用边界的组合需要候选版。 |
| `codex/opspilot-p0-ar05-trial-20261128` | `5ef2a3c13db22c05d2d56e65cc4ccdd1efe0a6c9` | 第一父，候选独有 114 提交 | P0-01/02 与 AR-05 的隔离、条件与受控交接。第一父还未集成 R2 记忆和最新版 Context。 |
| `codex/r2-ar04-live-retest-version-admission-01` | `b7c444586c0ee782109e3d5931034abb27a3d597` | 第二父，候选独有 12 提交 | 个性化记忆、R2 摘要、Runtime Grant。最终准入是历史执行身份绑定的离线证据。 |
| `codex/opspilot-memory-r2-trial-20261128` | `a0321d568033b0dfdcc40e527d743a698e418761` | 当前推荐 | 两条主能力线汇合，合并适配支持 v19/v24→v25，保持 Task 来源和当前条件校验，现有正式 API 可作隔离评测。 |
| `codex/r2-ar06-eval-01-hf01` | `d8e30bcb82557e370f8fec664803a952b8d06e14` | 祖先，候选独有 51 提交 | Phase A 资产、聚合和 fidelity 修正已在候选中。 |
| `codex/r2-ar06-e04-eval-blinding-hf01` | `fb919ce89c4c73b9eaebc3c0bc95e96eb77cf94b` | 分叉点 `d8e30bc`，候选侧 51，分支侧 17 | 包含未合入的 E03 实验入口 `20fa1f9` 和来源字段提示 `c8f32b1`。E04 blinding 本身使用后冻结隔离 Fixture 与 runner。 |
| `codex/r2-ar06-e11-d-readiness-01` | `e3dd3e6e83359bde364925a087f0d4430f04583a` | 同一分叉点，候选侧 51，分支侧 25 | 同两份运行差异，后续 E08–E11 Fixture、研究脚本和历史结果。E11 的末提交只增加测试/证据与就绪信息。 |
| `antigravity/ar03-protocol-compare` | `9abad4de9903ee26a62930a89f7e0392c6f888b2` | 候选侧 248，分支侧 1 | 唯一分支侧提交改变 `protocol_comparison.py`。候选已经有实际接线的 scoped compare。功能等价或缺口待逐题验证。 |

P0-01、P0-02-A、Bridge 的代码通过第一父进入候选。C01 长期记忆和 profile recall 的 `91f55f6` 通过第二父进入候选。第二父至候选的 12 提交包含 P0 与 AR-05 的新增谱系和 merge 适配。第一父至第二阶段则引入本地记忆生命周期、流式输出、Runtime Grant、长 Session 摘要和版本化实验资产。没有把父版本的验收推广到 merge HEAD。

AR-06 后续分支资产按机器附件分三种核查：候选祖先中的已有内容，分叉后只涉及 Runner/测试/文档的资产，分叉后包含 `opspilot/` 或 `frontend/src/` 的运行差异。尤其 `c8f32b1` 涉及 Assistant 与 S3 MCP 归属提示，`20fa1f9` 涉及 Assistant、MCP、Domain、Web/Worker 等八处运行路径。E07 修正后的证据和 E03 的精确题面 Fixture 均应保留其原 SHA。当前候选上的表现需要复验。

推荐唯一实验 Base 选集成候选 `a0321d568033b0dfdcc40e527d743a698e418761`。它能在一个版本上对照当前有效条件、长会话压缩、记忆及实际调查，不需再合分支。主要缺口是 AR-06 的精确 Fixture 与导出 runner 未随资产进入候选，R2 校验资料的旧 HEAD 限制，以及 Runtime Grant 模式下条件发现仍使用另行授权的 legacy 分类器。资料记录与真实模型可用性都需按该版本单独认定。审计分支的文档提交与实验 Runtime SHA 分开登记。
