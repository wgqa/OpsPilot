# 停止与未运行项

- **Q2-ROLLING_SUMMARY** 在第一次摘要后停止。Provider HTTP 200、完成原因 stop、用量完整、应用已结算；`constraints` 为对象。冻结校验返回 `CONTEXT_SUMMARY_LIST_INVALID`。正式 Run FAILED，摘要、下一代和答案均未落库。
- **Q2-HYBRID、Q3-RECENT_WINDOW、Q3-ROLLING_SUMMARY、Q3-HYBRID** 均为 NOT_RUN。各目录只有首次生成的未运行记录。
- **评分命令** 按冻结实现对包含停止 Trial 的 Campaign 返回 1。输出文件完整，没有 `EVIDENCE_UNVERIFIED` 评估器异常。单独只读对账复核了 9 笔请求的回包、用量、结算和身份。
- **语义和账单** 尚待独立审阅及账单核验。历史 ABC 结论与本轮分开。
- **未执行** 全量回归、浏览器、额外真实水位实验、Memory 消融、自主工具调用评测。AR-04B HOLD / UNVERIFIED。
