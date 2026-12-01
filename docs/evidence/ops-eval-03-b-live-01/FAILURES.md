# 发送前状态与已知限制

- 缺少对最终执行 SHA 的独立主 Agent 准入文件。实测指定该 SHA 激活，入口给出 `MISSING_EXACT_SHA_INDEPENDENT_READINESS_OR_LOCAL_CHECK`，在读取凭据、建立输出目录、Claim、Grant 或 HTTP 调用之前退出。见 [拒绝日志](logs/refused.log)。
- 真实四题、实际 SDK 出站、Provider 计费、真实模型语义均为 NOT_RUN/UNVERIFIED。合成预演仅引用父版，当前未运行任何完整试验。真实模型可作不同的合法工具决策。超出既有来源核对覆盖范围的响应或上下文会安全停止。本轮没有实际出现这种情况。
- 模型路由或公开费率若与冻结合同漂移，执行保持停止。实际 Usage 可能超出输入估算，按用户授权保留超额账单风险。执行前会再次核对真实路由与报价并绑定确切 SHA。
- A 旧 Mock FAILED/UNKNOWN 及 C 原错误与无新增调用的回读保持原样。AR-04B 为 HOLD / UNVERIFIED。无浏览器、D/F、留出或消融。
