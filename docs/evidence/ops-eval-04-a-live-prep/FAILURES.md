# 失败和未执行项

- **水位脚本首跑。** 旧 `capture` 返回一个包含 calls 的字典，适配层误按二元组解包。WATERLINE-01 停在准备，无请求；更正后 WATERLINE-02 观察到所需区间。
- **定向测试首跑。** Windows 在恢复整个进程环境时丢掉值为空的 `GIT_CONFIG_VALUE_0`，导致后续 Git 子进程校验失败。缩小环境覆盖到本专项字段后恢复。保留 GATE-01 日志。
- **评分回放调试。** 复用旧评分器的导入串联了另一个案例的 `assets`；改为只处理 DeepSeek Usage。账本允许列表不保留 `x-ds-trace-id`，先前错误地要求两端头集合完全相等。现在分别核对正式账本的四个允许字段、下层非敏感 Trace 和可见 SDK metadata，正式回答/压缩的差异见源码图。GATE-03 和 SCORE-REPLAY-01 已保留。
- **预期的准入拒绝。** 实际 CLI 绑定精确 SHA 但缺新用户授权和独立审阅，返回 `MISSING_EXACT_SHA_INDEPENDENT_READINESS_OR_USER_AUTHORIZATION`。未创建输出目录或真实 Claim。
- **NOT_RUN。** 九个真实 Trial、当前真实用户本地凭据预检、主 Agent 新 SHA 批准、真实收费语义/端到端延迟、浏览器、全量回归、Memory 消融。本轮 Q1 只走 ROLLING 的正式 SDK 预演，WATERLINE 为单独的准备探针。AR-04B `HOLD / UNVERIFIED`。
