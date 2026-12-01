"""Pure preparation probe at the formal Assistant reserve boundary."""
import argparse
import asyncio
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from context_common import MOCK_KEY, check_fence, digest, history_for, load_inputs, need, save, seed, settings
from opspilot import assistant
from opspilot.domain import chat
from opspilot.domain.database import connect

STOP = "WATERLINE_PREPARATION_ONLY"


class PreparationModel:
    model_name = _llm_type = "deepseek-flash"


async def probe(path, plan, cases, case, strategy):
    path.mkdir()
    history = history_for(cases, case)
    db = path / "domain.sqlite3"
    owner = strategy.lower()
    with settings(plan, strategy, MOCK_KEY):
        session, run, epoch, _, initial = seed(db, owner, history, case["question"], strategy)
        observed = {}

        async def inspect(_path, run_id, _owner, model_id, _model, *, reserved_tokens, **_kwargs):
            need(run_id == run and reserved_tokens > 0, "FORMAL_PREPARATION_RESERVE_REQUIRED")
            with connect(db) as connection:
                row = connection.execute("SELECT * FROM task_runs WHERE run_id=?", (run_id,)).fetchone()
                prepared = chat._prepare_context(connection, row, model_id, db, reserved_tokens=reserved_tokens)
                need(connection.execute("SELECT COUNT(*) FROM assistant_runtime_spends").fetchone()[0] == 0,
                     "PROBE_MUST_NOT_CREATE_SPENDS")
            ids = {x["message_id"]: x["sequence"] for x in initial["messages"]}
            work = prepared.get("compression_work")
            budget = prepared["context_budget"]
            configured = budget.get("configured_input_budget_tokens", 12000)
            observed.update(strategy=strategy, session=session, run=run, recipe_sha256=digest(history),
                needs_compression=prepared["needs_compression"], reserved_tokens=reserved_tokens,
                configured_input_budget=configured, effective_input_budget=configured-reserved_tokens,
                full_context_estimate=prepared.get("full_context_estimate"),
                allocated_estimate=budget.get("estimated_input_tokens"),
                selected_answer_sequences=[ids[mid] for mid in prepared["selected_message_ids"]],
                compression_source_sequences=[item["sequence"] for item in work["source_material"]["new_messages"]] if work else [],
                parent_summary_id=work["parent_summary_id"] if work else None,
                context_blocks=prepared["context_blocks"])
            return {"error": STOP}

        with patch.object(assistant, "_prepare_assistant_context", new=inspect):
            outcome = await assistant.run_assistant(db, path / "unused-checkpoint.sqlite3", owner, run,
                                                     model=PreparationModel(), worker_epoch=epoch,
                                                     tool_choice_override="none")
        need(outcome.get("error") == STOP and bool(observed), "DID_NOT_REACH_FORMAL_PREPARATION")
        return observed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    opt = parser.parse_args()
    check_fence()
    opt.out.mkdir(parents=True)
    plan, cases, _ = load_inputs()
    medium = deepcopy(cases)
    medium["history_recipe"]["filler_cells"] = 16
    case = {"question": "这段内部合成日志最初记录的标识是什么？",
            "turn_overrides": {"3": "编号 WATERLINE-53 来自早期登记。"}}
    records = [asyncio.run(probe(opt.out / s, plan, medium, case, s)) for s in ("ROLLING_SUMMARY", "HYBRID")]
    rolling, hybrid = records
    # In the shared initial history, the full estimate is the same before the strategy choice.
    # HYBRID returns it as its allocated estimate when all source messages were retained.
    complete = hybrid["selected_answer_sequences"] == list(range(1, 31))
    waterline = (rolling["needs_compression"] and bool(rolling["compression_source_sequences"]) and
                 not hybrid["needs_compression"] and complete and
                 rolling["full_context_estimate"] <= hybrid["effective_input_budget"] and
                 rolling["recipe_sha256"] == hybrid["recipe_sha256"])
    save(opt.out / "WATERLINE_PROBE.json", {"status": "OBSERVED" if waterline else "UNVERIFIED",
        "scope": "synthetic history, formal Assistant MCP list/schema/control reserve, no model invocation",
        "filler_cells": 16, "provider_requests": 0, "mock_responses": 0, "trials": records})
    print("OBSERVED" if waterline else "UNVERIFIED", "ROLLING/HYBRID preparation at the formal reserve boundary")
    return int(not waterline)


if __name__ == "__main__":
    raise SystemExit(main())
