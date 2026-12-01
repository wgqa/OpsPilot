# DeepSeek 官方价格核验

2026-12-01（北京时间）读取官方价目。OpenAI Chat Completions 端点为 `https://api.deepseek.com/chat/completions`，模型 ID 为 `deepseek-flash`，公示路由版本为 `DeepSeek-V4.1-Flash-1017`。供应商别名、路由及峰值费率与任务卡一致。[DeepSeek Models & Pricing](https://api-docs.deepseek.com/quick_start/pricing/)

| 每百万 Token 的 USD 价格 | 缓存命中输入 | 缓存未命中输入 | 输出 |
| --- | ---: | ---: | ---: |
| 峰值 | 0.006 | 0.30 | 1.20 |
| 非峰值 | 0.003 | 0.15 | 0.60 |

峰值为工作日 01:00–04:00 与 06:00–10:00 UTC，中国法定节假日除外。应用以峰值未命中输入及峰值输出费率预留。每次向上取整为 6,058 micro-USD，两题的应用预留上限合计 96,928 micro-USD。实际扣费须另有供应商账单证据。
