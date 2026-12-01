# Memory 真实实验准入材料草案

**离线技术证据已备齐 · PRE-ADMISSION · 真实 Memory NOT_RUN**

| 需核验的内容 | 当前证据和剩余门槛 |
| --- | --- |
| 被测机制 | Runtime `a0321d568033b0dfdcc40e527d743a698e418761` 个人档案读取。新 Session 首轮、auto-learn OFF、同样 HYBRID 和工具 Schema。M1/M2/M3 各 ON/OFF 一次。 |
| 冻结资产 | [案例](MEMORY_CASES.json) · [Gold](MEMORY_GOLD.json) · [合同](MEMORY_PROTOCOL.md) · [摘要](MEMORY_FROZEN_HASHES.json)。建议先冻结六组发送顺序，明确缓存及时间跨组混杂。若改变评测变量，建立新独立提案。 |
| 本地执行证据 | [六份实际 SDK 请求和独立快照](memory_raw/) · [验收](MEMORY_OFFLINE_REPORT.md)。同样的合法记忆记录、ID 归一化后相同的短期输入。Gold 在发送后由离线评分读取。 |
| SDK 与预算 | 从既有 Context/业务 Runner 复用正式 Model Factory、Grant、一次性 Claim、SDK 最晚校验和 Ledger，保持 ANSWER-only。当前适配器强制 MockTransport，真实发送入口和 Execution SHA 尚不存在。后续只增加必要的真实开关、版本位置和归档适配，提交精确 SHA 供独立审核。 |
| 费用 | [提案](MEMORY_BUDGET_PROPOSAL.json) 6 次，单次预留 4,829 μUSD，总 USD 0.028974，30 秒零重试。现有额度 USD 0。正式授权时重查 DeepSeek 官方路由和费率，证明额度、Usage 和失败停止。 |
| 精确准入 | 新 Campaign 及新一次性 Claim，干净 detached worktree。主 Agent 独立核对输入实际差分、冻结内容和执行审核；用户另外授权。新外部文件绑定各项摘要。准备本地证件的步骤必须零请求，凭据摘要不得发布。 |
| 完成、停止与评分 | UNKNOWN、超时、Usage 缺失或超界、非预期 Tool Call、授权或来源错误一经发现即停止。答案独立审阅 factual support、版本、噪声误用、主动澄清、任一跨 owner 泄露和成本，保留所有结果和 NOT_RUN。 |

本轮结束状态为 **ACCEPTANCE_CANDIDATE**。真实 Memory 入口与费用准入仍待单独处理。本轮唯一真实请求属于刚收口的 Context Campaign。
