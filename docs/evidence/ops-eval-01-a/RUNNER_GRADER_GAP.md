# Runner 与 Grader 核验

| 责任 | 实际源码入口与能证明的内容 |
|---|---|
| 构造起点 | `tests/conftest.py:demo_db`、`domain/s3.py:prepare_s3_fixture`、AR-03 tests 的场景驱动。历史 AR-06 进一步使用 `scripts/user-demo/run_r2_ar06_case.py:initialize_case_runtime, inspect_case_runtime, _s3_fixture_mismatch`。后者位于分叉分支，在推荐 Base 上需要兼容性适配。|
| 正常运行 Agent | 当前最快可复用的是 `tests/test_r2_ar03_integrated_journey_01.py:_submit` → API/Worker。后续 AR-06 runner 用 `load_frozen_case` 读取经 hash 验证的题面及执行字段，`execute_case/_execute_case_once` 通过 loopback API 执行，`run_e03_fixture/run_e04_fixture/run_e08_fixture` 使用显式注入 Fixture。|
| 提取观察与结果 | AR-03 `_record_trace` 保存 Command/Run、消息、请求、response、预算、MCP 和到账字段。AR-06 runner 有 `live_preflight`、`_wait_for_terminal`、`_result_metrics`、`_e08_history_audit`，并调用脱敏导出层。客户端响应和 SQLite 的业务检查可独立核对。|
| 局部评分 | AR-03、P0 与 AR-05 的 pytest 对已知场景做 Codec、来源、Evidence、权限和 Outcome 断言。AR-06 后续 runner 有 Fixture 一致性与来源/泄露检查。个别报表的候选语义结论来自人工阅读或记录后判断，没有找到覆盖全部 12+4、由原始运行产物独立给出六维结果的通用评分器。|
| 汇总 | `scripts/evaluation/aggregate_r2_ar06_eval_01.py:aggregate` 固定 12+4 身份、读预评分 `result_status/evidence_validity/business_outcome_code`，保留 first attempt、NOT_RUN、重试和 Run 复用。它不拉 Domain、不映射模型文本的语义、不执行 Agent。五个聚合器测试通过。|

复算用 `git show` 导出冻结源的 raw bytes，在临时目录执行聚合器。输出只写到新路径。解析 JSON 与存档 RESULTS 完全相同，Windows 写出的 CRLF 归一成 LF 后逐字节相同。初次裸哈希不等与后续区分见 [失败记录](FAILURES.md)。

**最小缺口是每题一层独立评分。** 先复用 pytest/AR-06 executor，给不同 Fixture 做薄适配，保存起点、实际请求、Tool/Evidence、只读 Outcome 和原始答案。评分方才读 Rubric。固定数据与来源关系用独立程序断言，表述与任务完整度用盲评的人审 checklist。最后验明已判分行，再送入既有聚合或独立报告。新增留出集使用不同数据集版本和分母，现有只收 12+4 的聚合器按原合同保留。

不能依赖 runner 的自报状态作为安全或业务成功断言。题面的参考行动只说明可行路径，允许其他有同样权威证据的合法路径。超时、无法取得权威结果、缺失题面和评测器故障保留独立标签。
