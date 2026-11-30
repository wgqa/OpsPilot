# 已知失败、差异与未验证项

| 事项 | 原始结果 | 本轮处理 |
|---|---|---|
| 探针尝试 01 | 退出 4，`ModuleNotFoundError: opspilot`，pytest 未进入任何案例。基线 worktree 根未在 Python 路径。 | 保留 [首次日志](runs/probe-pytest-01.log)。尝试 02 明确把隔离源码树加入导入路径，8/8。 |
| 聚合结果裸文件哈希 | 退出 1，计数相同，固化 LF 的 RESULTS 与 Windows 新生成 CRLF 文件哈希不同。 | 保留 [初次复算](runs/aggregate-replay.log)。解析 JSON 完全相同，CRLF→LF 后逐字节相同。历史原件未改。 |
| 新 Trace 归档扫描 | 首次未按词界限定的 Token 规则把 `task-...` 的子串误报成密钥。 | 定位至 25 个 Task ID 子串，检查独立 Token、Bearer 和凭据字段均无匹配，再从原 bytes 压缩并校验 SHA-256。 |
| E04 首版试题提示 | 后置 Fixture 名称/元数据泄露方向。 | 原提示和结果保存，blinding v2/historical live 只能证明各自配置。 |
| E07 首次真实回答 | Run 成功但把没有 Event 字段的 Order Observation 混入关联。 | 修复和复验仍在 E07 独立来源。不覆盖首败，候选精确题仍 NOT_RUN。 |
| E08 实际 SLA 声明 | PROCESSED 已证，未证明处理完成时间。 | 历史候选 PARTIAL。 |
| E09 首次真实长史 | Run 9 `CHAT_CONTEXT_COMPRESSION_FAILED`，没发最后一轮。 | 版本化记录与错误原件保留，不能从新旧离线通过推断真实通过。 |
| E10 Memory | 项目语义记忆的真实回答对撤销陈述有歧义。只有一个 Live 条件。 | 冻结上限 PARTIAL，正式裁决 UNVERIFIED。新版隔离根未运行真实 A/B。 |
| E11 Assistant 与 Domain | 原 Assistant 因 fixture `bind_tools` 缺失而 FAILED；本地交接或诊断证据不能替代。 | 新离线就绪分支保持 NOT_READY_FOR_LIVE，原失败保留。 |
| AR-04B | 既有 TestClient 退出停滞。 | 单独 HOLD / UNVERIFIED。此轮既未运行也未计为通过。 |
| N04 | 冻结报告证据不足，未有独立选定运行。 | NOT_RUN，后续专项留出。 |

Phase B 旧报告的 0/6 Ready 是过去某个环境的判定。后续分支确有隔离运行和真实账本。两者分别保留；推荐候选上的 live grant readiness、版本化付费准入、全量剪裁后回归与真实浏览器保持 UNVERIFIED / NOT_RUN。
