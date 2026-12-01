# DeepSeek 证据关联兼容 v1

规则版本为 ops-eval-02-b/deepseek-wire-link/v1。单独输出兼容性判定。历史 Provider 边界 UNVERIFIED、标准 Request ID null、机器分数、真实 Trace 和自然人人审状态保留。

1. 从真实 Pilot 归档中复用四条请求。用 Development Base 固定 Git 对象及原 RAW_SHA256.json 核对实际输入字节。
2. 对每题重放既有 Wire Grader，必须核对请求正文及摘要、Call 与 Run、发送许可与 Ledger、真实响应字节、Completion ID、Usage 与结算、模型输入来源及持久答案。仅允许最后的缺标准 Request ID 判据进入兼容路径。其他错配继续拒绝。
3. 对配置和 Trial 身份检查。所有请求中的 Call ID、Request Key、追踪 ID 与 Completion ID 分别全局唯一，Run、Session、Task、Grant 绑定必须一致。x-ds-trace-id 从已经归档的 SDK 元数据取得。未来若同时出现在传输响应元数据，两个来源必须一致。
4. 兼容结论采用四条记录联合通过的 PASS_COMPATIBLE。输出中标准 Request ID 仍为 null。一个 Completion ID、一个追踪字段或一个散列都不足以单独接受。

回放是锁定已存证据的静态一致性检查。此前 x-ds-trace-id 只有 SDK 元数据这一采集面，原始归档 SHA 绑定这个来源。未来评测传输记录额外保存这个非敏感响应头，便于两面核验。用合成修改验证重复 ID、跨 Trial 串用、响应正文与 Usage 错配、缺追踪 ID。真实请求次数为 0。
