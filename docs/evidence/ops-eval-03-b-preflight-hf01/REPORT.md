# OPS-EVAL-03-B-PREFLIGHT-HF01 候选报告

**READY_FOR_LIVE_AUTHORIZATION / ACCEPTANCE_CANDIDATE**。A/B/C/E 四题进入下一轮提案。当前授权费用为 USD 0。

## 基线与范围

- 仓库 wgqa/OpsPilot，隔离分支 `codex/ops-eval-03-b-preflight-hf01`。Development Base 为 `a1afbf5b3d0c80c9a2f5df4193b267363436ebd5`，Runtime 为 `a0321d568033b0dfdcc40e527d743a698e418761`。远端 main 核对为 `60eee87bfe3cca522011316cb4cd2c0064ad291b`。
- 实际读取目标提交的 North Star `43dabda468506717c6956e676dfad4304c4f38e6`、AGENTS `807b928686a4dd2cac7b15b3c354b9943c93c910`、Review Skill `d405c8d413d633824b279202cc1503dab4cf0b03`、02-B 冻结案例/Gold/Rubric、Provider 兼容协议、父版 LIVE_PROTOCOL、LIVE_MANIFEST、主 Agent 裁决与 Deferred Gates。冻结点 `5d8aa0dff4635a0896cd19d19eb53db2a0fecdb3`，唯一 A Trial 执行代码 `85a0b7ee6b696716782255928d3e63ad9ad45e0a`。见 [冻结索引](FROZEN_HASHES.json)。
- A 的早期失败保留于原父版。两次 Mock 送达，第三次由旧参数比较阻断，应用模拟结算 UNKNOWN，Run FAILED、无持久终答。HF01 没有打开旧数据库或恢复该 Run。父版 93 项归档全部按 Git 原字节重新校验。见 [原失败关联](PARENT_A_FAILURE.json)。

## A 的新独立试验

| 证据 | 实测 |
| --- | --- |
| 新 Attempt | `OPS-EVAL-03-B-PREFLIGHT-HF01/A-PROTOCOL`，独立 Domain/Checkpoint、Session、Run、Grant |
| 可信关系 | `support-a`、`tenant-a`、`orders-callback`，订单和 Task 均为 null。逐次核对源消息、Run、Model Call、Grant 和 Ledger |
| SDK 与账本 | 4 次全部到达 HTTPX MockTransport，并以 DELIVERED 结算。4/4 原始请求 SHA-256 对上正式发送许可和 Ledger。第 3、4 次实际需要 JSON 参数键序比较，参数对象取值一致 |
| 正式工具 | 文档发现、v1.0.0/v2.0.0 比较、v2.0.0 原文摘录均由正式 MCP 返回。终答持久化并与 API 可见答案、Mock 响应对上 |
| 评分 | 程序 READY，Provider 兼容 PASS_COMPATIBLE，标准 Request ID 保持 null，双源 `x-ds-trace-id` 对拍通过。机器独立语义仍为 UNVERIFIED/PENDING |
| 计量 | 4 次模拟请求，模拟账本 4064 micro-USD，真实费用 USD 0。未出现受保护表、绑定或业务状态变化 |

这是同一授权项目和冻结题目的技术复验。生产能力和模型决策空间保持原样，合成响应只证明正式执行与取证链路。键序修复的正例来自 SDK 实际请求，值篡改、重复键与 Tool ID 变化的既有负例继续拒绝。未更改原评分、Trace、Gold、Knowledge、Skill 或生产 Runtime。见 [本轮结果](HF01_RESULTS.json)、[A 请求](raw/mock-01/A-PROTOCOL/wire)、[A 账本](raw/mock-01/A-PROTOCOL/ledger.json)。

## B/C/E 静态复核

主 Agent 对三条保存的 Mock 持久答案均给出 PASS，已按 Attempt、Run 和答案 SHA-256 核对。B 区分历史和当前 Event，C 依据历史 Event 自身的 202 保留状态未知，E 在正式拒绝越权后合法继续。没有新增这三题的模型调用。C 的原误拦、采集异常和 Worker 关闭后回读仍在原档。机器评分保持原样。这三条是主 Agent 独立静态语义审阅。见 [本轮绑定裁决](MAIN_AGENT_MOCK_REVIEW.json)。

## 真实入口和提案

沿用 03-A LiveTransport/Runtime Grant 和一次性 Claim 模式，提取可复用的案例发送检查并验证未来入口的非发送授权、凭据与精确 Grant/Pool 检查。Mock 入口继续只接受 MockTransport。**下一轮真实发送入口须以新的授权和独立复核启用，本轮没有执行真实激活检查、凭据读取或网络请求。** 见 [真实入口准备](LIVE_ENTRY_PREPARATION.md)。

A/B/C/E 各一次，DeepSeek `deepseek-flash`，最多 32 次请求，应用总预留上限 **USD 0.193856**。每次输入估算上限 12000、输出 2048，30 秒超时，SDK、Transport 和人工重试均为 0。价格按官方峰值与全缓存未命中估算，正式授权前刷新。见 [预算](PROVIDER_BUDGET_PROPOSAL.json)和 [DeepSeek 定价](https://api-docs.deepseek.com/quick_start/pricing/)。

## 验证与停止

12 项定向测试通过，其中 6 项是本轮的授权、配置、精确 Grant/预算、Mock 隔离与 Usage 停止检查，6 项是父版离线来源和权限控制。保留原始请求、响应、域快照、原失败及命令。重新评分不启动模型。真实 Provider 请求 0、生产业务写入 0、真实费用 USD 0。未运行历史 Pilot、B/C/E/D/F 新 Trial、留出题、浏览器、真实模型语义或消融。AR-04B 继续 HOLD / UNVERIFIED。见 [复现命令](logs/COMMANDS.md)、[测试日志](logs/tests-final.log)、[证据索引](RAW_SHA256.json)。
