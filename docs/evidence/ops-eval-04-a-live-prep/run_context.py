"""Prepare or run one independently authorized, exact-SHA Context campaign."""
import argparse
import asyncio
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import sys
import time

from context_common import (BASE, CAMPAIGN, ROOT, RUNTIME, capture, check_fence, digest, git, history_for,
                            load_inputs, need, provision, read_json, save, seed, settings, text_digest)
from context_wire import ContextTransport
from live_entry_check import validate_live_activation
from live_transport import NoSyncSend, StopCampaign, scrub
from run_campaign import exact_review, pricing_expectation
from run_live import read_env
from run_mock import ledger
from opspilot.assistant import create_assistant_model, run_assistant
from opspilot.domain import chat
from opspilot.domain.database import connect


def launch_identity(head, plan, manifest_hash):
    return {"execution_sha": head, "runtime_sha": RUNTIME, "manifest_sha256": manifest_hash,
            "campaign_id": CAMPAIGN, "cases": plan["cases"], "trials_per_case": plan["trials_per_case"],
            "model": plan["model"]["id"], "endpoint": plan["model"]["endpoint"],
            "request_timeout_seconds": plan["model"]["request_timeout_seconds"],
            "retries": 0, "max_requests": plan["budget"]["campaign_requests"],
            "reservation_microusd": plan["budget"]["campaign_reservation_microusd"]}


def external_admission(identity, plan, args, now):
    need(args.authorization_record and args.readiness_record and args.credential_config,
         "MISSING_EXACT_SHA_INDEPENDENT_READINESS_OR_USER_AUTHORIZATION")
    need(args.prepare_local or (args.execute_sha == identity["execution_sha"] and args.local_precheck),
         "MISSING_EXACT_SHA_OR_LOCAL_PRECHECK")
    auth_raw = args.authorization_record.read_bytes()
    auth = json.loads(auth_raw)
    bound = {**identity, "authorization_sha256": sha256(auth_raw).hexdigest()}
    readiness = read_json(args.readiness_record)
    review_expiry = exact_review(readiness, bound, plan, now)
    need(auth.get("issued_at") and auth.get("expires_at"), "LIVE_USER_AUTHORIZATION_NOT_CURRENT")
    issued = datetime.fromisoformat(auth["issued_at"])
    expires = datetime.fromisoformat(auth["expires_at"])
    need(issued.tzinfo is not None and expires.tzinfo is not None and issued <= now < expires,
         "LIVE_USER_AUTHORIZATION_NOT_CURRENT")
    # Read the credential only after validating both externally supplied identities.
    need(auth.get("source") == "USER_EXPLICIT_NEW_AUTHORIZATION" and auth.get("status") == "APPROVED" and
         auth.get("mode") == "SDK_PROVIDER" and all(auth.get(k) == v for k, v in identity.items()),
         "LIVE_USER_AUTHORIZATION_MISSING_OR_MISMATCHED")
    credentials = read_env(args.credential_config)
    key = credentials.get("OPSPILOT_MODEL_API_KEY", "").strip()
    local = {"identity": bound, "local_credential_sha256": text_digest(key)}
    need(args.prepare_local or read_json(args.local_precheck) == local, "LOCAL_CREDENTIAL_PREFLIGHT_MISMATCH")
    validate_live_activation(bound, {**auth, "authorization_sha256": bound["authorization_sha256"]},
                             {**readiness, "local_credential_sha256": local["local_credential_sha256"]},
                             credentials, now)
    return bound, min(expires, review_expiry), local, key


def claim_once(common_git, gate):
    path = common_git / (CAMPAIGN + ".claim.json")
    try:
        # The common Git directory is shared by the independent worktrees. Never delete or recover a claim.
        save(path, gate)
    except FileExistsError:
        raise StopCampaign("CAMPAIGN_ALREADY_CLAIMED") from None
    return path


async def run_trial(path, plan, gate, slot, history, case, key, *, mock=None):
    path.mkdir()
    db = path / "domain.sqlite3"
    strategy = slot["strategy"]
    owner = slot["id"].lower()
    trace = []
    started = time.monotonic()
    with settings(plan, strategy, key):
        session, run, epoch, actor, initial = seed(db, owner, history, case["question"], strategy)
        initial["expected_history_sha256"] = digest(history)
        save(path / "initial.json", initial)
        binding, config = provision(db, run, plan, slot, gate)
        transport = ContextTransport(path, key, plan, gate, slot, initial, config, mock=mock)
        model = create_assistant_model(runtime_grant_binding=binding, transport_async=transport, transport_sync=NoSyncSend())
        need(model.max_retries == 0 and model.request_timeout == 30, "FORMAL_MODEL_RETRY_OR_TIMEOUT_DRIFT")
        outcome = None
        caught = None
        try:
            outcome = await run_assistant(
                db, path / "checkpoint.sqlite3", owner, run, model=model, runtime_grant_binding=binding,
                worker_epoch=epoch, tool_choice_override="none",
                trace=lambda event, **fields: trace.append({"event": event, **fields}),
            )
        except Exception as error:
            caught = type(error).__name__
        finally:
            # Close the reused transport so the trial leaves no live client behind.
            await transport.aclose()
        snapshot, calls = capture(path, session, None)
        current_calls = [c for c in calls if c["run_id"] == run]
        book = ledger(db)
        manifest = chat.get_chat_manifest(db, actor, run)
        with connect(db) as connection:
            lineage = {
                "compression_attempts": [dict(row) for row in connection.execute(
                    "SELECT * FROM context_compression_attempts WHERE run_id=? ORDER BY attempt_no", (run,))],
                "summaries": [dict(row) for row in connection.execute(
                    "SELECT * FROM context_summaries WHERE session_id=? ORDER BY summary_version", (session,))],
                "summary_dependencies": [dict(row) for row in connection.execute(
                    "SELECT d.* FROM context_summary_dependencies d JOIN context_summaries s USING (summary_id) "
                    "WHERE s.session_id=? ORDER BY s.summary_version,d.source_order", (session,))],
            }
        attempts = lineage["compression_attempts"]
        reason = transport.stop_reason or caught
        if not reason and any(spend["status"] in {"UNKNOWN", "SEND_GRANTED"} for spend in book["spends"]):
            reason = "FORMAL_LEDGER_UNRESOLVED"
        if not reason and any(spend["status"] == "VIOLATION" for spend in book["spends"]):
            reason = "FORMAL_LEDGER_VIOLATION"
        if not reason and (snapshot["protected"] != initial["protected"] or snapshot["bindings"] != initial["bindings"]
                           or snapshot["scopes"] != initial["scopes"] or snapshot["evidence"] or snapshot["observations"]
                           or any(c["kind"] != "MODEL" for c in current_calls)):
            reason = "PROTECTED_STATE_OR_UNEXPECTED_TOOL_CALL"
        if not reason and any(row["status"] != "SUCCEEDED" for row in attempts):
            reason = "SUMMARY_INVALID_OR_INCOMPLETE"
        if not reason and (not outcome or outcome.get("status") != "SUCCEEDED" or transport.purposes[-1:] != ["ANSWER"]
                           or len(book["spends"]) != len(transport.seen) or not book["spends"]
                           or any(row["status"] != "DELIVERED" for row in book["spends"])):
            reason = "FORMAL_RUN_OR_SPEND_NOT_COMPLETED"
        if not reason and Path(os.environ["OPSPILOT_AUDIT_DENIED_LOG"]).exists():
            reason = "OUTBOUND_NETWORK_FENCE_REJECTION"
        for name, value in (("domain", snapshot), ("calls", current_calls), ("lineage", lineage), ("context", manifest),
                            ("ledger", book), ("trace", trace)):
            save(path / (name + ".json"), scrub(value, key))
        result = {"trial_id": slot["id"], "status": "STOPPED" if reason else "EXECUTED", "stop_reason": reason,
                  "execution_mode": gate["mode"], "run_id": run, "session_id": session, "outcome": outcome,
                  "strategy": strategy, "purpose_sequence": transport.purposes, "transport_attempts": len(transport.seen),
                  "elapsed_ms": round((time.monotonic() - started) * 1000, 1)}
        save(path / "attempt.json", scrub(result, key))
        return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--execute-sha")
    parser.add_argument("--authorization-record", type=Path)
    parser.add_argument("--readiness-record", type=Path)
    parser.add_argument("--local-precheck", type=Path)
    parser.add_argument("--credential-config", type=Path)
    parser.add_argument("--prepare-local", action="store_true")
    args = parser.parse_args()
    check_fence()
    out = args.out.resolve()
    external_files = (args.authorization_record, args.readiness_record, args.local_precheck, args.credential_config)
    need(not out.exists() and not out.is_relative_to(ROOT) and not any(
        p.resolve().is_relative_to(ROOT) for p in external_files if p), "USE_NEW_EXTERNAL_OUTPUT_AND_EXTERNAL_APPROVALS")
    need(not git("status", "--porcelain", "--untracked-files=all")
         and not git("diff", "--name-only", BASE, "HEAD", "--", ".", ":(exclude)docs/evidence/ops-eval-04-a-live-prep"),
         "CLEAN_EXACT_WORKTREE_AND_LOCKED_RUNTIME_REQUIRED")
    plan, cases, manifest_hash = load_inputs()
    now = datetime.now(timezone.utc)
    identity = launch_identity(git("rev-parse", "HEAD").decode().strip(), plan, manifest_hash)
    if not args.prepare_local and not args.execute_sha:
        need(not any(external_files), "USE_EXPLICIT_EXECUTE_OR_PREPARE_LOCAL")
        out.mkdir(parents=True)
        save(out / "candidate.json", {"identity": identity, "official_price_shape": pricing_expectation(plan, now),
                                      "status": "READY_FOR_EXACT_SHA_ADMISSION", "actual_provider_requests": 0})
        return 0
    need(not (args.prepare_local and args.execute_sha), "PREPARE_LOCAL_AND_EXECUTION_ARE_SEPARATE")
    bound, expiry, local, key = external_admission(identity, plan, args, now)
    if args.prepare_local:
        out.mkdir(parents=True)
        save(out / "local_precheck.json", local)
        print("LOCAL_CREDENTIAL_PREFLIGHT_OK (no network or sends)")
        return 0

    common_git = Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").decode().strip())
    gate = {**bound, "mode": "SDK_PROVIDER", "initiated": 0, "expires_at": expiry.isoformat(),
            "claimed_at": now.isoformat(), "readiness_sha256": sha256(args.readiness_record.read_bytes()).hexdigest()}
    claim_once(common_git, gate)
    gate["claim_created"] = True
    out.mkdir(parents=True)
    save(out / "campaign.json", gate)
    by_case = {case["id"]: case for case in cases["cases"]}
    stop = None
    for slot in plan["trials"]:
        path = out / slot["id"]
        if stop:
            path.mkdir()
            save(path / "attempt.json", {"trial_id": slot["id"], "execution_mode": gate["mode"],
                                         "status": "NOT_RUN", "reason": stop})
            continue
        try:
            need(datetime.now(timezone.utc) < expiry, "LIVE_AUTHORIZATION_EXPIRED")
            case = by_case[slot["case_id"]]
            result = asyncio.run(run_trial(path, plan, gate, slot, history_for(cases, case), case, key))
            stop = result["stop_reason"]
        except Exception as error:
            stop = scrub(str(error), key) if isinstance(error, StopCampaign) else type(error).__name__
            path.mkdir(exist_ok=True)
            save(path / "capture_error.json", {"trial_id": slot["id"], "reason": stop})
            if not (path / "attempt.json").exists():
                save(path / "attempt.json", {"trial_id": slot["id"], "execution_mode": gate["mode"],
                                             "status": "INCOMPLETE", "reason": stop})
        print(slot["id"], "STOPPED" if stop else "EXECUTED", flush=True)
    save(out / "campaign_outcome.json", {"execution_mode": gate["mode"], "execution_sha": identity["execution_sha"],
                                         "attempted_transport_requests": gate["initiated"], "stop_reason": stop})
    return int(stop is not None)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as error:
        print(str(error) if isinstance(error, StopCampaign) else type(error).__name__, file=sys.stderr)
        raise SystemExit(1) from None
