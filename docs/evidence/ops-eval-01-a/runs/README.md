# Offline probe evidence

- [Probe summary](PROBE_SUMMARY.json) records the three source-mapped probes, actual Fixture model request checks, tool observations, independently read SQLite snapshots and protected state counts.
- [New synthetic Trace](PROBE_TRACE.jsonl.gz) is the untouched capture of the three probes, compressed for delivery. Its uncompressed length and SHA-256 are recorded in the summary. It contains model-bound Fixture data. No external SDK request payload was captured in this trial.
- [Probe attempt 01 log](probe-pytest-01.log), [probe attempt 02 log](probe-pytest-02.log), [packaged script replay](probe-pytest-03.log) and [aggregation log](aggregate-replay.log) retain execution results. Attempt 01 never evaluated a case.
- [Lineage metadata](lineage.json) gives exact audited branch tips and runtime diffs. [Historical result pointers](history-file-index.json) reference immutable blobs across the AR-06 branches. No historical Trace was copied.

## Re-run

From an isolated checkout of the audit candidate, run the script with a path to the locked-dependency Python environment and a new output directory. It compares the actual runtime/tests/scripts to the recommended runtime SHA and captures results only under the supplied destination.

```powershell
& ./docs/evidence/ops-eval-01-a/runs/reproduce-probe.ps1 -PythonExe '<absolute-python>' -OutputDir '<new-disposable-directory>'
```

The command uses existing pytest cases. FastAPI executes through TestClient and the actual Worker, with genuine local stdio MCP. Model selection and responses are scripted fixtures. One protocol journey, one bound same-Event investigation, one tenant denial plus legal continuation and five aggregator tests are selected. Before/after Domain counts come from the disposable SQLite itself. The stdout and raw traces can be reviewed without the original working directory or historical Demo DB.

For the historical aggregation, export `CASES.json`, `runs/RUNS.jsonl` and `RESULTS.json` directly from Git objects into a new temporary directory, then pass the first two to the aggregate CLI with a new output filename.

```powershell
python scripts/evaluation/aggregate_r2_ar06_eval_01.py --cases <exported-CASES.json> --runs <exported-RUNS.jsonl> --output <new-results.json>
```

Compare parsed JSON or normalize CRLF→LF on the derived output for an exact bytes comparison. Keep both raw hashes. This step aggregates existing historical scores.
