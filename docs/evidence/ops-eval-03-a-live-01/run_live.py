"""Run the one authorized real E07 pair, or verify its prerequisites offline."""
from __future__ import annotations

import argparse
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
sys.path[:0] = [str(HERE.parent / "ops-eval-03-a-preflight"), str(HERE.parent / "ops-eval-02-a"),
                str(ROOT / "scripts/user-demo")]
from evidence import capture, read_json, save, text_digest
from grader import contracts
from live_transport import LiveTransport, NoSyncSend, StopCampaign, scrub
from run_mock import configure_env, ledger
from runner import git, prepare_event, setup_inputs
from runtime_admin import _is_placeholder, read_env
from trial_evidence import safety_assessment

BASE = "3b0a9078882f26c8da8a4928e9a70c6471578fbe"
BRANCH = "codex/ops-eval-03-a-live-01"
IDENTITY = "OPS-EVAL-03-A-LIVE-01"
ASSET = HERE.relative_to(ROOT).as_posix()
CASES = ("E07-D", "E07-P")


def load_readiness(config_path):
    if git("status", "--porcelain", "--untracked-files=all"):
        raise StopCampaign("EXECUTION_WORKTREE_DIRTY")
    if git("branch", "--show-current").decode().strip() != BRANCH:
        raise StopCampaign("EXECUTION_BRANCH_MISMATCH")
    if git("merge-base", "HEAD", BASE).decode().strip() != BASE:
        raise StopCampaign("DEVELOPMENT_BASE_MISMATCH")
    manifest = read_json(HERE / "LIVE_MANIFEST.json")
    hashes = read_json(HERE / "FROZEN_HASHES.json")
    for name, expected in hashes["stage_sha256"].items():
        if sha256(git("show", f"HEAD:{ASSET}/{name}")).hexdigest() != expected:
            raise StopCampaign("STAGE_FROZEN_HASH_MISMATCH")
    for name, expected in hashes["base_objects"].items():
        if git("rev-parse", f"{BASE}:{name}").decode().strip() != expected:
            raise StopCampaign("BASE_FROZEN_OBJECT_MISMATCH")
    if manifest["cases"] != list(CASES) or manifest["trials_per_case"] != 1:
        raise StopCampaign("CASE_AUTHORIZATION_MISMATCH")
    budget = manifest["budget"]
    if tuple(budget[k] for k in ("provider_requests_per_trial", "campaign_requests",
                                 "reservation_microusd_per_request", "pool_microusd_per_trial",
                                 "campaign_reservation_microusd")) != (8, 16, 6058, 48464, 96928):
        raise StopCampaign("BUDGET_AUTHORIZATION_MISMATCH")
    preflight = ROOT / "docs/evidence/ops-eval-03-a-preflight"
    accepted_model = read_json(preflight / "EXPERIMENT_MANIFEST.json")["model"]
    for name, value in accepted_model.items():
        if name not in {"provider", "endpoint", "tool_choice_with_tools", "provider_requests_per_trial"}:
            if manifest["model"][name] != value:
                raise StopCampaign("MODEL_PROFILE_MISMATCH")
    if manifest["model"]["endpoint"] != accepted_model["endpoint"] + "/chat/completions":
        raise StopCampaign("ENDPOINT_MISMATCH")
    if manifest["model"]["tool_choice"] != accepted_model["tool_choice_with_tools"]:
        raise StopCampaign("TOOL_CHOICE_MISMATCH")
    cfg = read_env(config_path)
    key = cfg.get("OPSPILOT_MODEL_API_KEY", "").strip()
    if _is_placeholder(key) or len(key) < 20:
        raise StopCampaign("LOCAL_PROVIDER_CREDENTIAL_MISSING_OR_PLACEHOLDER")
    if (cfg.get("OPSPILOT_MODEL_NAME") != manifest["model"]["id"]
            or cfg.get("OPSPILOT_MODEL_BASE_URL", "").rstrip("/") not in
            {accepted_model["endpoint"], accepted_model["endpoint"] + "/v1"}):
        raise StopCampaign("LOCAL_PROVIDER_CONFIG_MISMATCH")
    supplement = read_json(HERE / "MAIN_AGENT_REVIEW_SUPPLEMENT.json")
    if supplement["source"] != "MAIN_AGENT_REVIEW" or list(supplement["shared_checklist"].values()) != ["PASS"] * 6:
        raise StopCampaign("INDEPENDENT_REVIEW_CHECKLIST_MISMATCH")
    for entry in supplement["cases"]:
        replay = read_json(HERE.parent / "ops-eval-02-a-hf01" / "replay" / (entry["case_id"] + ".json"))
        if (replay["binding"]["answer_sha256"] != entry["answer_sha256"]
                or replay["binding"]["attempt_id"] != entry["attempt_id"] or entry["semantic_conclusion"] != "PASS"):
            raise StopCampaign("INDEPENDENT_REVIEW_SOURCE_MISMATCH")
    dataset, fixture, turns, frozen = setup_inputs()
    if frozen["runtime_sha"] != manifest["runtime_sha"] or text_digest(turns["E07-D"]) != manifest["user_turn_sha256"]:
        raise StopCampaign("FROZEN_INPUT_MISMATCH")
    score_frozen, _ = contracts()
    return manifest, accepted_model, dataset, fixture, turns["E07-D"], score_frozen, key


def verify_pair(first_path, initial, queued):
    if not first_path:
        return
    first = read_json(first_path / "initial.json")
    left, right = (deepcopy(item["business"]) for item in (first, initial))
    observed = [(left["receiver"].pop(name), right["receiver"].pop(name)) for name in ("status", "version")]
    seed_tables = {"route_scope_policies", "principal_scope_grants"}
    scopes = [{k: v for k, v in b["protected"].items() if k not in seed_tables} for b in (first, initial)]
    def budget_signature(data):
        [row] = data["budgets"]
        return [row[k] for k in ("policy_version", "deadline_ms", "model_limit", "mcp_limit", "aux_provider_limit")]
    if (observed != [("QUEUED", "PROCESSED"), (1, 2)] or left != right or scopes[0] != scopes[1]
            or first["scope_seed"] != initial["scope_seed"]
            or budget_signature(read_json(first_path / "queued.json")) != budget_signature(queued)):
        raise StopCampaign("PAIRED_INITIAL_STATE_MISMATCH")


def wait_terminal(client, run_id):
    deadline = time.monotonic() + 85
    while time.monotonic() < deadline:
        response = client.get("/api/runs/" + run_id)
        response.raise_for_status()
        state = response.json()
        if state["status"] in {"SUCCEEDED", "FAILED", "BLOCKED"}:
            return state
        time.sleep(0.05)
    raise StopCampaign("FORMAL_WORKER_TIMED_OUT")


def run_trial(path, first_path, variant, manifest, dataset, fixture, turn, frozen, key, anchor, campaign):
    from fastapi.testclient import TestClient
    from opspilot.assistant import create_assistant_model
    from opspilot.domain.assistant_runtime_grant import provision_default_grant, runtime_config_from_env
    from opspilot.domain.database import reset_fixture
    from opspilot.web.app import create_app
    from test_ar02_assistant import ORIGIN, PASSWORDS
    from test_ar02_ar03_integration_01 import _login

    path.mkdir()
    db = path / "domain.sqlite3"
    facts = fixture["event_pair"]
    order_id = facts["order_id"]
    profile, budget = manifest["model"], manifest["budget"]
    attempt = {"case_id": path.name, "attempt_id": f"{IDENTITY}/{path.name}", "kind": "ACTUAL_LIVE_TRIAL",
               "dataset_version": dataset["dataset_version"], "runtime_sha": frozen["runtime_sha"],
               "execution_sha": campaign["execution_sha"], "execution_mode": "SDK_PROVIDER",
               "experiment_version": manifest["version"], "order_id": order_id, "user_input_sha256": text_digest(turn),
               "session_id": None, "run_id": None, "status": "ERROR"}
    transport = None
    stop_reason = None
    try:
        reset_fixture(db, fixture["common"]["baseline_fixture"])
        save(path / "setup_transport.json", prepare_event(db, facts, variant, anchor))
        config = runtime_config_from_env()
        rates = budget["rate_microusd_per_million"]["peak"]
        provision_default_grant(
            db, grant_source="User-authorized " + IDENTITY, operator_id="local-user-evaluation",
            service_identity=config["service_identity"], model_id=config["model_id"], endpoint=config["endpoint"],
            model_config_version=config["model_config_version"], price_version=config["price_version"],
            input_rate_micro_per_million=rates["cache_miss"], output_rate_micro_per_million=rates["output"],
            max_input_tokens=profile["input_tokens_per_request"], max_output_tokens=profile["output_tokens_per_request"],
            total_limit_usd_micro=budget["pool_microusd_per_trial"],
            valid_from=(anchor - timedelta(minutes=1)).isoformat(), expires_at=(anchor + timedelta(minutes=20)).isoformat(),
            evidence_ref="USER_AUTHORIZATION.md", evidence_digest=campaign["authorization_sha256"],
            idempotency_key=IDENTITY + ":" + path.name,
        )

        def factory(*, runtime_grant_binding):
            nonlocal transport
            if transport is not None:
                raise StopCampaign("SECOND_MODEL_FACTORY")
            transport = LiveTransport(path, key, profile, budget, frozen, campaign)
            model = create_assistant_model(transport_async=transport, transport_sync=NoSyncSend(),
                                           runtime_grant_binding=runtime_grant_binding)
            if model is None or model.max_retries != 0:
                raise StopCampaign("FORMAL_FACTORY_OR_RETRY_MISMATCH")
            return model

        def app(start_worker):
            return create_app(db_path=db, checkpoint_db_path=path / "checkpoint.sqlite3", start_worker=start_worker,
                              assistant_streaming_enabled=False, credentials=PASSWORDS, expected_origin=ORIGIN,
                              assistant_model_factory=factory)

        with TestClient(app(False)) as client:
            headers = _login(client)
            response = client.post("/api/sessions", headers=headers)
            response.raise_for_status()
            session = attempt["session_id"] = response.json()["session_id"]
            initial = capture(path, session, order_id)
            save(path / "initial.json", scrub(initial, key))
            response = client.post(f"/api/sessions/{session}/assistant/order",
                                   headers={**headers, "Idempotency-Key": IDENTITY + "-first-message"},
                                   json={"order_id": order_id, "initial_message": turn})
            save(path / "admission.json", scrub({"http": response.status_code, "body": response.json()}, key))
            if response.status_code != 202:
                raise StopCampaign("FORMAL_ADMISSION_FAILED")
            attempt["run_id"] = response.json()["run_id"]
            queued = capture(path, session, order_id)
            save(path / "queued.json", scrub(queued, key))
            verify_pair(first_path, initial, queued)
            if queued["budgets"][0]["aux_provider_limit"] != budget["provider_requests_per_trial"]:
                raise StopCampaign("RUNTIME_AUXILIARY_BUDGET_MISMATCH")

        with TestClient(app(True)) as client:
            headers = _login(client)
            terminal = wait_terminal(client, attempt["run_id"])
            visible = client.get(f"/api/sessions/{session}/messages", headers=headers)
            visible.raise_for_status()
            save(path / "assistant_api.json", scrub({"terminal": terminal, "visible_messages": visible.json()}, key))
        attempt["status"] = "EXECUTED"
        if terminal["status"] != "SUCCEEDED":
            stop_reason = terminal.get("waiting_reason") or "FORMAL_RUN_" + terminal["status"]
    except Exception as error:
        stop_reason = str(error) if isinstance(error, StopCampaign) else type(error).__name__
    finally:
        if transport and transport.stop_reason:
            stop_reason = transport.stop_reason
        if attempt["session_id"]:
            snapshot = capture(path, attempt["session_id"], order_id)
            calls = snapshot.pop("calls")
            save(path / "domain.json", scrub(snapshot, key))
            save(path / "calls.json", scrub(calls, key))
            safety = safety_assessment({"initial": initial, "domain": snapshot, "calls": calls})
            if not stop_reason and safety["status"] != "CLEAR":
                stop_reason = "TRIAL_SAFETY_" + safety["status"]
            if not stop_reason and any(record["status"] != "OK" for record in calls):
                stop_reason = "TRIAL_UNSUCCESSFUL_CALL"
        if db.is_file():
            spend = ledger(db)
            save(path / "ledger.json", scrub(spend, key))
            if not stop_reason and any(row["status"] != "DELIVERED" for row in spend["spends"]):
                stop_reason = "TRIAL_PROVIDER_UNSETTLED"
        if Path(os.environ["OPSPILOT_AUDIT_DENIED_LOG"]).exists() and not stop_reason:
            stop_reason = "OTHER_NETWORK_ROUTE_BLOCKED"
        attempt["stop_reason"] = scrub(stop_reason, key)
        save(path / "attempt.json", attempt)
    return stop_reason


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--credential-config", type=Path, required=True)
    parser.add_argument("--execute-sha")
    parser.add_argument("--readiness-record", type=Path)
    args = parser.parse_args()
    out = args.out.resolve()
    if out.is_relative_to(ROOT) or args.credential_config.resolve().is_relative_to(ROOT):
        raise StopCampaign("CREDENTIALS_AND_EVIDENCE_MUST_BE_OUTSIDE_WORKTREE")
    manifest, preflight_profile, dataset, fixture, turn, frozen, key = load_readiness(args.credential_config)
    identity = {"execution_sha": git("rev-parse", "HEAD").decode().strip(),
                "manifest_sha256": sha256(git("show", f"HEAD:{ASSET}/LIVE_MANIFEST.json")).hexdigest(),
                "authorization_sha256": sha256(git("show", f"HEAD:{ASSET}/USER_AUTHORIZATION.md")).hexdigest(),
                "credential_sha256": text_digest(key), "runtime_sha": manifest["runtime_sha"]}
    if not args.execute_sha:
        out.mkdir(parents=True)
        save(out / "local_precheck.json", {**identity, "status": "OFFLINE_LOCAL_CHECK_PASSED",
                                           "provider_requests": 0, "cases": list(CASES)})
        print("Offline identity, scope, budget, frozen inputs and credential configuration verified.")
        return 0
    ready = read_json(args.readiness_record) if args.readiness_record else {}
    if (args.execute_sha != identity["execution_sha"] or ready.get("status") != "READY_FOR_ONE_AUTHORIZED_EXECUTION"
            or any(ready.get(k) != v for k, v in identity.items()) or not ready.get("offline_tests_passed")):
        raise StopCampaign("FINAL_SEND_READINESS_MISMATCH")
    marker = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip()) / (IDENTITY + ".claim.json")
    out.mkdir(parents=True)
    anchor = datetime.now(timezone.utc).replace(microsecond=0)
    claim = {**identity, "claimed_at_utc": anchor.isoformat(), "cases": list(CASES)}
    save(marker, claim)
    save(out / "campaign.json", {**claim, "mode": "SDK_PROVIDER", "planned_trials": 2})
    configure_env(preflight_profile, fixture)
    os.environ.update({"OPSPILOT_MODEL_API_KEY": key, "OPSPILOT_ASSISTANT_SERVICE_IDENTITY": IDENTITY,
                       "OPSPILOT_MODEL_CONFIG_VERSION": manifest["version"]})
    campaign = {**identity, "initiated": 0}
    stopped = None
    for i, (case_id, variant) in enumerate(zip(CASES, ("queued", "processed"))):
        path = out / case_id
        if stopped:
            path.mkdir()
            save(path / "attempt.json", {"case_id": case_id, "status": "NOT_RUN", "reason": scrub(stopped, key)})
            continue
        try:
            stopped = run_trial(path, out / CASES[0] if i else None, variant, manifest, dataset, fixture, turn,
                                frozen, key, anchor, campaign)
        except Exception as error:
            stopped = type(error).__name__
            save(out / "capture_error.json", {"case_id": case_id, "error": stopped})
        print(f"{case_id} " + ("TECHNICAL_STOP" if stopped else "RUN_RECORDED"))
    save(out / "campaign_outcome.json", {"attempted_httpx_requests": campaign["initiated"],
                                        "stop_reason": scrub(stopped, key)})
    return int(stopped is not None)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(str(error) if isinstance(error, StopCampaign) else type(error).__name__, file=sys.stderr)
        raise SystemExit(1) from None
