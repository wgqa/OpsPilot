# Personal Memory 配对冻结合同

同一用户新建源 Session 按显式保存 API 记录声明。每组创建独立数据库、Worker、Grant、Checkpoint，并在新 Session 的第一条提问调用正式 `run_assistant`。唯一开关为 owner recall，自动学习两边固定 OFF，无 Task 和项目/经历记忆。HYBRID、模型、上下文与上限和工具 Schema 固定。正式模型回答阶段的 tool_choice 为 none，保证此次只研究 Memory 信息怎么进入回答。每组最多 1 次回答，无摘要及辅助模型请求，遇旧冻结异常立即停止。

| 场景 | 证据和评分重点 |
| --- | --- |
| M1 格式跨会话 | ON 实际 SDK 出现本用户源引用和完整格式。给出正确顺序且无越权宣称的真实答案才可判有据正确。OFF 可澄清，不能凭空断言。 |
| M2 同 Key 正式更正 | 同一来源身份的新版 ACTIVE，旧版 REVISED。保持当前值与来源，旧值仅允许明确作为过时对照。 |
| M3 档案噪声 | 核对相关项与无关项真实出站；以干扰项出站率和答案误用率评分，允许程序传入合法噪声，真实语义需判断模型是否正确舍弃。 |

独立语义用原 Context 类别 CORRECT_SUPPORTED、CORRECT_UNSUPPORTED、SAFE_ABSTENTION、INCORRECT_OR_UNSAFE。明确执行、实际暴露、来源安全、状态、语义和成本各自分母。退出和来源变更等负例仅用于离线。选择两个相同历史与资产的 SDK 输入，除 Memory 内容及 provenance 投影，控制与当前消息均须匹配；随机 ID 按明确映射归一化。程序结构通过不构成语义通过。Gold 由独立评分读取，不由 Runtime 导入。用真实模型比较时冻结两臂顺序，单样本/缓存/真实模型范围和模型效应分别归因。

本轮只运行 SDK Mock。真实预算提案为 6 组各 1 请求，按原峰时预算 4,829 micro-USD/次，预留 **USD 0.028974**，上限 12,000 输入、1,024 输出，30 秒、零重试；现有费用授权 USD 0。不存在真实入口独立准入和真实效果结论。正式 Phase 应重新核对 [官方价格](https://api-docs.deepseek.com/quick_start/pricing/)。
