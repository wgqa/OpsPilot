# 个人记忆源码审计（P0-C）

| 机制 | 生产源码入口 | 审计结论 |
| --- | --- | --- |
| 用户显式保存 | [语义域](../../../opspilot/domain/semantic_memory.py#L1147)、[Assistant 工具](../../../opspilot/assistant.py#L2953) | `memory_remember` 必须引用当前 Run 的用户原文、同租户和 owner，内容须来自持久的显式长期偏好文句。显式创建可直接 ACTIVE。草稿另需 `confirm_personal_memory`。引用／一次性／secret-like 文本有拒收规则。 |
| 版本、撤销、失效 | [版本化替换](../../../opspilot/domain/semantic_memory.py#L1210)、[撤销](../../../opspilot/domain/semantic_memory.py#L1300)、[过期与来源](../../../opspilot/domain/semantic_memory.py#L715) | 同一个 owner、kind、key 只有一个 ACTIVE。正式更正保留 supersession；旧项 REVISED。来源必须是同一拥有者同一 Session 的 1–3 条用户消息，引文与当前 digest 相符。过期可惰性变更记录状态和版本，已确认并非永久有效。 |
| PINNED 与 RELEVANT | [实际选择](../../../opspilot/domain/semantic_memory.py#L1460) | 函数明确 `del query`。按用户确认/显式优先、稳定偏好、模式、版本和时间排序。全档案最多 6 项、600 Token，PINNED 最多 3 项、250 Token。RELEVANT 命名不代表关键词或向量检索，不相关记录可能进提示，模型决定是否使用。 |
| 上下文与最晚检查 | [准备](../../../opspilot/domain/chat.py#L1730)、[正式发送及校验](../../../opspilot/assistant.py#L1840)、[写入前重核验](../../../opspilot/domain/chat.py#L3102) | Scope 从可信 Run/Session 获得。记忆以非权威指导块进入预算分配。SDK 发送与答案提交前对选中版本／来源重检，保留 Manifest 和回执。更新记忆的当前轮有独立抑制读取路径。 |
| 自动学习和回写 | [开关](../../../opspilot/domain/semantic_memory.py#L1411)、[Worker 调度](../../../opspilot/web/worker.py#L617) | 默认 recall=true、auto-learn=false。关闭 recall 会强制 auto-learn=false，停用不会积攒待补学旧资料。正常回顾在 Worker 独立合并流程，显式保存工具不需等待后台合并。 |
| 历史派生材料 | [当前摘要验证](../../../opspilot/domain/chat.py#L889)、[记忆依赖追踪](../../../opspilot/domain/chat.py#L1209)、[当前有效检查](../../../opspilot/domain/episodic_memory.py#L1467) | 已撤销／修改／失效的来源会排除已落库历史答复及摘要。个人 recall OFF 还遍历个人记忆依赖并排除派生摘要/历史答复。因此一般多轮场景的 ON/OFF 不是纯读取消融。 |

### 实验控制选择

使用正式 per-owner recall 设置，始终显式固定 auto-learn=false，为评测创建首轮的新 Session，个人记忆来自另一个 Session。两边相同状态、历史配方、固定模型和 HYBRID 配置，不保留任何会被 recall 开关连带隐藏的本 Session 派生历史，无 Task 绑定。只有 Personal Profile 块和与之对应的控制引用可能变化。比较时须从真实 SDK 消息校验这个条件。AR-04C 的 `include_memories` 会广泛改变所有 Memory 类型，不用该旧实验开关。 [正式开关源码](../../../opspilot/assistant.py#L1268)

项目 Semantic Memory 存别名、接口约定和工作约束，项目、授权及来源当前性判断不同；Episodic Memory 从已验证的业务经历收集，经批准后用于未来调查。它们没有在本轮作为个人档案样本。复用 M3/AR04 的来源与撤销方法以及 R2-AR06 E10 的判据，保持历史 E10/AR-04B HOLD / UNVERIFIED。 [Semantic Memory](../../../opspilot/domain/semantic_memory.py#L554) · [Episodic Memory](../../../opspilot/domain/episodic_memory.py#L830) · [AR-04B](../ar-04b/memory-journey-01/REPORT.md) · [M3](../vnext/m3-closeout-01/REPORT.md) · [R2-AR06](../r2-ar06-eval-01/EVAL_REPORT.md)
