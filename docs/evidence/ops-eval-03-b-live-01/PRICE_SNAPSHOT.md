# DeepSeek 价格快照

2026-12-01（Asia/Shanghai）读取 DeepSeek 官方价目。模型 `deepseek-flash` 对应 `DeepSeek-V4.1-Flash-1017`，OpenAI 兼容接口为 `https://api.deepseek.com/chat/completions`。峰值每百万 Token 输入缓存命中 USD 0.006、未命中 USD 0.30、输出 USD 1.20。非峰值分别为 0.003、0.15、0.60。峰值为工作日 UTC 01:00–04:00 及 06:00–10:00，中国法定节日按非峰值。以峰值和全量未命中做应用保守预留。时段或缓存量无法可靠核验时，估算单列未知；供应商账单未知单列。

最终激活前必须重新比对官方模型路由和三项费率。如有变化，停止发送，重新提交计划。当前仅核对公开文档，未向模型端点请求。 [官方定价](https://api-docs.deepseek.com/quick_start/pricing/)
