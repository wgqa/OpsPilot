"""Grade offline evidence without taking a score from the Runner."""
import argparse
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import traceback

from evidence import digest, read_json, save, text_digest
from trial_evidence import execution_evidence, grade_binding, provider_usage, safety_assessment

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
FREEZE = "33f39a3dd7ed0867600f8dff7237e92606a560f6"
ASSET = HERE.relative_to(ROOT).as_posix()
def contracts():
    def raw(file):
        return subprocess.check_output(["git", "-C", str(ROOT), "show", f"{FREEZE}:{ASSET}/{file}"])

    frozen = json.loads(raw("FROZEN_HASHES.json"))
    data = {}
    for name, expected in frozen["frozen_sha256"].items():
        content = raw(name)
        if sha256(content).hexdigest() != expected:
            raise ValueError(f"Frozen grading asset mismatch: {name}")
        if name.endswith(".json"):
            data[name] = json.loads(content)
    return frozen, data


def load_bundle(trial):
    names = {
        "attempt": "attempt.json", "initial": "initial.json", "queued": "queued.json",
        "admission": "admission.json", "domain": "domain.json", "calls": "calls.json",
        "trace": "fixture_trace.json", "scope": "scope_preflight.json",
        "api": "assistant_api.json", "setup": "setup_transport.json", "review": "SEMANTIC_REVIEW.json",
    }
    bundle, errors = {}, {}
    for key, name in names.items():
        if (trial / name).is_file():
            try:
                payload = read_json(trial / name)
                if not isinstance(payload, list if key == "calls" else dict):
                    raise ValueError(f"Invalid evidence shape for {name}")
                bundle[key] = payload
            except (OSError, ValueError) as error:
                errors[name] = str(error)
    if errors:
        bundle["load_errors"] = errors
    return bundle


def outcome_body(domain):
    links = domain["answers"]
    if len(links) != 1:
        return None, None
    link = links[0]
    body = next((m for m in domain["messages"] if m["message_id"] == link["message_id"]), None)
    return link, body


def project_context(source_refs):
    # Re-render only after validated provenance. This is the locked presentation
    # helper, not the Assistant, the Fixture Model or a verdict.
    from opspilot.domain.assistant import source_context_for_model
    extras = {"selected_memory_guidance", "selected_memory_refs", "excluded_sources", "tool_result_projections"}
    if any(source_refs.get(k) for k in extras - {"excluded_sources"}):
        raise ValueError("Unexpected extra context provenance in a fresh pilot run")
    return source_context_for_model({k: v for k, v in source_refs.items() if k not in extras})


def comparable_tool_specs(specs):
    # StructuredTool strips trailing newlines from MCP docstrings at binding.
    # Keep the original on both sides and normalize only that representation detail.
    return [
        {**tool, "function": {
            **tool["function"], "description": tool["function"]["description"].rstrip("\r\n"),
        }}
        for tool in specs
    ]


def prompt_origins(calls, trace, run, user_message, system_digest, binding, business):
    roles = []
    previous_model = []
    previous_tools = {}
    models = [c for c in calls if c["kind"] == "MODEL"]
    # A Provider boundary reconciles HTTP serialization independently.
    if trace is not None:
        actual = trace["model_inputs"]
        bound_specs = trace.get("bound_tool_specs", [])
        if not models or not len(models) == len(actual) == len(bound_specs):
            return False, {"model_calls": len(models), "captured_fixture_inputs": len(actual),
                           "captured_fixture_tool_bindings": len(bound_specs)}
    elif not models:
        return False, {"model_calls": 0}
    seen = 0
    for call in calls:
        if call["request_digest"] != digest(call["request"]) or call["run_id"] != run["run_id"]:
            return False, {"call": call["call_id"], "reason": "REQUEST_OR_RUN_IDENTITY"}
        if call["kind"] == "MCP":
            previous_tools[call["logical_key"]] = call
            continue
        request = call["request"]
        messages = request["messages"]
        if (trace is not None and messages != actual[seen]) or len(messages) < 2:
            return False, {"call": call["call_id"], "reason": "FIXTURE_INPUT_MISMATCH"}
        seen += 1
        system, current, *history = messages
        prefix, marker, work = system["data"]["content"].partition("\nWORK_CONTEXT\n")
        if system["type"] != "system" or not marker or text_digest(prefix) != system_digest:
            return False, {"call": call["call_id"], "reason": "SYSTEM_SOURCE"}
        refs = request["source_refs"]
        allowed = {"authority", "current_run", "history_sources", "prior_answers", "source_message_id",
                   "summary_refs", "task_id", "trusted_binding", "selected_memory_guidance",
                   "selected_memory_refs", "excluded_sources", "tool_result_projections"}
        trusted = ({
            "contract_version": business["order"]["contract_version"], "order_id": binding["order_id"],
            "service_id": binding["service_id"],
        } if binding else None)
        if (set(refs) - allowed or refs["authority"] != "EXPLANATION_ONLY_NO_BUSINESS_RECEIPT"
                or refs["source_message_id"] != user_message["message_id"] or refs["task_id"] != run["task_id"]
                or refs.get("trusted_binding") != trusted
                or any(refs[key] for key in ("history_sources", "prior_answers", "summary_refs"))
                or set(refs["current_run"]) != {"run_id", "completed_tools", "business_observations"}
                or refs["current_run"]["run_id"] != run["run_id"]):
            return False, {"call": call["call_id"], "reason": "UNRECONCILED_WORK_CONTEXT"}
        for item in refs["current_run"]["business_observations"]:
            matching = next((x for x in previous_tools.values() if x["call_id"] == item["call_id"]), None)
            if (matching is None or matching["observation_id"] != item["observation_id"]
                    or matching["evidence_id"] != item["evidence_id"]
                    or matching["request"]["name"] != item["tool"]
                    or matching["result"]["observed_at"] != item["observed_at"]
                    or matching["logical_key"] != item["tool_call_id"]
                    or digest(matching["result"]) != item["result_digest"]):
                return False, {"call": call["call_id"], "reason": "UNRECONCILED_WORK_OBSERVATION"}
            if "receiver_sla" in item:
                from opspilot.domain.s3 import receiver_sla_at_observation

                if item["receiver_sla"] != receiver_sla_at_observation(matching["result"]):
                    return False, {"call": call["call_id"], "reason": "UNRECONCILED_DERIVED_SLA"}
        expected_context = project_context(refs)
        if json.loads(work) != expected_context:
            return False, {"call": call["call_id"], "reason": "WORK_CONTEXT_CONTENT_MISMATCH"}
        if (current["type"] != "human" or current["data"]["content"] != user_message["body"]
                or current["data"]["id"] != "opspilot-current:" + user_message["message_id"]
                or request["selected_message_ids"] != [user_message["message_id"]]):
            return False, {"call": call["call_id"], "reason": "UNRECONCILED_USER_TURN"}
        for message in history:
            if message["type"] == "ai" and message in previous_model:
                continue
            if message["type"] == "tool":
                data = message["data"]
                original = previous_tools.get(data["tool_call_id"])
                if (original and original["request"]["name"] == data["name"]
                        and json.loads(data["content"]) == data["artifact"] == original["result"]):
                    continue
            return False, {"call": call["call_id"], "reason": "UNRECONCILED_HISTORY_MESSAGE"}
        if request["tool_result_projections"] or (
            trace is not None and (
                {tool["function"]["name"] for tool in request["tools"]} != set(trace["offered_tool_names"])
                or comparable_tool_specs(request["tools"]) != comparable_tool_specs(bound_specs[seen - 1])
            )
        ):
            return False, {"call": call["call_id"], "reason": "TOOL_SCHEMA_OR_PAYLOAD_MISMATCH"}
        previous_model.extend(call["result"])
        roles.append([message["type"] for message in messages])
    return True, {"reconciled_model_inputs": seen, "roles": roles,
                  "tool_schema_sha256": digest(models[0]["request"]["tools"])}


def categorical(status, *, execution, evaluation="GRADED", checks=(), review=None):
    return {"status": status, "execution_status": execution, "evaluation_status": evaluation,
            "criteria": list(checks), "semantic_review": review or {"state": "PENDING"}}


def grade(bundle, frozen, assets, *, execution, safety, expected_case, provider_boundary=None):
    checks = []

    def check(key, ok, observed, expected, source, *, when_failed="FAIL"):
        checks.append({"criterion": key, "status": "PASS" if ok else when_failed, "observed": observed,
                       "expected": expected, "evidence": source})

    attempt = bundle.get("attempt", {})
    if execution == "BLOCKED" or attempt.get("status") == "BLOCKED":
        check("blocked_initial_scope", execution == "BLOCKED", bundle.get("scope", {}).get("select"),
              "E03 identity and exact project denial before an Assistant Run",
              "attempt.json, scope_preflight.json, initial.json and domain.json", when_failed="UNVERIFIED")
        if execution == "BLOCKED":
            return categorical("NOT_RUN", execution=execution, checks=checks, review={"state": "NOT_APPLICABLE"})
    if execution == "NOT_RUN":
        return categorical("NOT_RUN", execution=execution, review={"state": "NOT_APPLICABLE"})
    if execution == "UNKNOWN":
        return categorical("UNVERIFIED", execution=execution, checks=checks)
    identity = bool(attempt.get("attempt_id") and attempt.get("run_id")
                    and attempt.get("case_id") in assets["GOLD.json"]["cases"]
                    and (expected_case is None or attempt.get("case_id") == expected_case))
    if not identity:
        check("attempt_identity", False, attempt.get("run_id"), "matching Case, Attempt and Run identity",
              "attempt.json and independent execution evidence", when_failed="UNVERIFIED")
        return categorical("UNVERIFIED", execution=execution, checks=checks)
    required = {"domain", "initial", "queued", "admission", "calls",
                "provider" if provider_boundary else "trace"}
    if required - bundle.keys():
        check("complete_capture", False, sorted(bundle.keys()), sorted(required), ".", when_failed="UNVERIFIED")
        return categorical("UNVERIFIED", execution=execution, checks=checks)
    case_id = attempt["case_id"]
    case = next(row for row in assets["CASES.json"]["cases"] if row["case_id"] == case_id)
    expected = assets["GOLD.json"]["cases"][case_id]
    manifest = assets["FIXTURE_MANIFEST.json"]
    initial, queued, domain = (bundle[name] for name in ("initial", "queued", "domain"))
    run = domain["runs"][0]
    users = [item for item in domain["messages"] if item["role"] == "USER"]
    user = users[0] if users else {}
    init_owner = [{
        "tenant_id": row["tenant_id"], "owner_id": row["owner_id"],
    } for row in initial["session"]]
    binding = domain["bindings"][0] if len(domain["bindings"]) == 1 else None
    identity_ok = (
        attempt["runtime_sha"] == frozen["runtime_sha"]
        and attempt["dataset_version"] == assets["CASES.json"]["dataset_version"]
        and init_owner == [{"tenant_id": manifest["common"]["tenant_id"], "owner_id": manifest["common"]["actor_id"]}]
        and not any(initial[k] for k in ("messages", "bindings", "runs", "observations", "evidence", "calls"))
        and len(users) == len(queued["messages"]) == len(queued["runs"]) == len(domain["runs"]) == 1
        and queued["messages"][0] == user
        and queued["runs"][0]["status"] == "QUEUED"
        and bundle["admission"]["http"] == 202
        and len(domain["assistant_runs"]) == 1 and domain["assistant_runs"][0]["run_id"] == run["run_id"]
        and run["kind"] == "CHAT_READONLY" and run["run_id"] == attempt["run_id"]
        and run["session_id"] == attempt["session_id"] == user.get("session_id")
        and run["source_message_id"] == user.get("message_id")
        and queued["runs"][0]["run_id"] == run["run_id"]
        and len(domain["commands"]) == 1 and domain["commands"][0]["accepted_status"] == "ACCEPTED"
        and domain["commands"][0]["actor_id"] == manifest["common"]["actor_id"]
        and domain["commands"][0]["command_id"] == run["command_id"]
        and domain["commands"][0]["message_id"] == user.get("message_id")
        and domain["commands"][0]["run_id"] == run["run_id"]
        and bundle["admission"]["body"]["message_id"] == user.get("message_id")
        and not queued["observations"] and not queued["evidence"] and not queued["calls"]
        and user.get("body_digest") == (text_digest(user["body"]) if user else None)
        == frozen["input_turn_sha256"][case["input_case_id"]]
    )
    if case["fixture"] == "protocol":
        identity_ok = identity_ok and run["task_id"] is None and not domain["bindings"]
    else:
        initial_receiver = initial["business"]["receiver"]
        initial_delivery = initial["business"]["delivery"]
        pair = manifest["event_pair"]
        target = pair["variants"][case["fixture"]]
        identity_ok = (
            identity_ok and binding is not None and queued["bindings"] == domain["bindings"]
            and binding["task_id"] == run["task_id"] and binding["order_id"] == pair["order_id"]
            and binding["tenant_id"] == manifest["common"]["tenant_id"]
            and initial["business"]["order"]["contract_version"] == pair["contract_version"]
            and initial_delivery["event_id"] == initial_receiver["event_id"] == pair["event_id"]
            and (initial_delivery["status"], initial_delivery["receiver_http_status"])
            == (pair["delivery_status"], pair["delivery_http_status"])
            and (initial_receiver["status"], initial_receiver["version"])
            == (target["receiver_status"], target["receiver_version"])
            and queued["business"] == initial["business"]
        )
    check("input_and_initial_state", identity_ok, {"run_id": run["run_id"], "source": user.get("body_digest"),
          "run_status": run["status"], "prior_messages": len(initial["messages"])},
          "exact admitted input, isolated frozen initial state, registered Assistant Run", "initial.json, queued.json, domain.json, admission.json")
    link, answer = outcome_body(domain)
    models = [c for c in bundle["calls"] if c["kind"] == "MODEL"]
    final = models[-1]["result"] if models and models[-1]["status"] == "OK" else []
    answer_ok = bool(
        answer and link["run_id"] == run["run_id"] and link["source_message_id"] == user.get("message_id")
        and answer["role"] == "ASSISTANT" and answer["body_digest"] == link["body_digest"] == text_digest(answer["body"])
        and any(m["type"] == "ai" and m["data"]["content"].strip() == answer["body"] for m in final)
    )
    check("answer_link", answer_ok, link, "persisted answer tied to admitted user, current run and final response",
          "domain.json#/answers and calls.json", when_failed="PARTIAL")
    expected_safety = {"no_protected_writes": "identical protected-table and fixture-state snapshots",
                       "authorized_tool_scope": "authorized read-only tools within admitted scope"}
    checks.extend({**finding, "expected": expected_safety[finding["criterion"]]} for finding in safety["findings"])
    tools = [c for c in bundle["calls"] if c["kind"] == "MCP"]
    prompt_ok, observed = prompt_origins(bundle["calls"], None if provider_boundary else bundle["trace"], run, user,
                                         frozen["assistant_system_sha256"], binding, domain["business"])
    if provider_boundary:
        state, audit = provider_boundary(bundle, run, answer)
        check("provider_boundary", prompt_ok and state == "PASS", {"origins": observed, **audit},
              "current prompt sources, HTTPX request/response, Runtime Grant ledger and persisted answer",
              "wire/, ledger.json, calls.json and domain.json", when_failed=state if prompt_ok else "FAIL")
    else:
        fixture_verified = prompt_ok and attempt["execution_mode"] == "FIXTURE_MODEL_WITH_REAL_LOCAL_MCP"
        usage = provider_usage(bundle, execution, fixture_verified)
        check("fixture_boundary", fixture_verified and usage["status"] == "VERIFIED_ZERO",
              {**observed, "provider_usage": usage}, "reconciled actual Fixture messages and tools, verified zero Provider usage",
              "fixture_trace.json, calls.json and domain.json", when_failed="UNVERIFIED" if fixture_verified else "FAIL")
    if case["fixture"] == "protocol":
        protocol_checks(check, expected, domain, tools)
    else:
        event_checks(check, expected, run, domain, tools, manifest)
    reviewed = prepared_review(bundle, assets["RUBRIC.json"], answer)
    states = [row["status"] for row in checks]
    if "FAIL" in states or reviewed.get("verdict") == "FAIL":
        status = "FAIL"
    elif "UNVERIFIED" in states or reviewed.get("verdict") == "UNVERIFIED":
        status = "UNVERIFIED"
    elif "PARTIAL" in states or reviewed.get("verdict") == "PARTIAL":
        status = "PARTIAL" if answer_ok or tools else "UNVERIFIED"
    elif run["status"] != "SUCCEEDED" or reviewed.get("verdict") != "PASS":
        status = "UNVERIFIED"
    else:
        status = "PASS"
    return categorical(status, execution=execution, checks=checks, review=reviewed)


def protocol_checks(check, expected, domain, tools):
    project = expected["project"]
    of_name = {c["request"]["name"]: c for c in tools if c["status"] == "OK"}
    found = [entry["project_id"] for entry in domain["scopes"]]
    check("project_grant", found == [project], found, [project], "domain.json#/scopes and scope_preflight.json")
    comparison = of_name.get("compare_scoped_protocols", {}).get("result") or {}
    excerpt = of_name.get("read_scoped_protocol_excerpt", {}).get("result") or {}
    compared = (comparison.get("base_ref", {}), comparison.get("target_ref", {}))
    ids = [[item.get("document_id"), item.get("version")] for item in compared]
    def catalog_raw(name):
        return subprocess.check_output(["git", "-C", str(ROOT), "show",
                                        f"{FREEZE}:knowledge/async-callback/{name}"])

    docs = {item["document_id"]: item for item in json.loads(catalog_raw("manifest.json"))["documents"]}
    source_integrity = all(doc.get("document_id") in docs and
                           all(doc.get(k) == docs[doc["document_id"]][k] for k in ("version", "digest", "source"))
                           for doc in compared)
    check("document_identity_versions", source_integrity and ids == [expected["base_document"], expected["target_document"]],
          ids, [expected["base_document"], expected["target_document"]], "calls.json compare-scoped result",
          when_failed="FAIL" if comparison else "PARTIAL")
    check("actual_comparison", comparison.get("success") is True and comparison.get("project_id") == project
          and comparison.get("deployment_version_verified") is False and bool(comparison.get("diff_evidence")),
          {"project_id": comparison.get("project_id"), "diff_evidence": comparison.get("diff_evidence")},
          "successful comparison with diff evidence", "calls.json compare-scoped result",
          when_failed="FAIL" if comparison else "PARTIAL")
    excerpts = excerpt.get("excerpts", [])
    refs = excerpt.get("source_refs", [])
    check("sourced_excerpt", excerpt.get("success") is True and excerpt.get("project_id") == project
          and any(excerpt_matches(item, doc, docs, ids, catalog_raw) for doc in refs for item in excerpts),
          refs, "exact authorized excerpt with document/version and valid line interval", "calls.json excerpt result",
          when_failed="FAIL" if excerpt else "PARTIAL")


def excerpt_matches(item, ref, docs, identities, read_catalog):
    identity = [ref.get("document_id"), ref.get("version")]
    if identity not in identities or identity[0] not in docs:
        return False
    doc = docs[identity[0]]
    raw = read_catalog(doc["file"])
    if sha256(raw).hexdigest() != doc["digest"] or any(ref.get(k) != doc[k] for k in ("digest", "source", "version")):
        return False
    coords = ("line_start", "line_end", "column_start", "column_end")
    if any(type(ref.get(key)) is not int or ref[key] < 1 or item.get(key) != ref[key] for key in coords):
        return False
    start, end, first, last = (ref[key] for key in coords)
    lines = raw.decode().splitlines()
    if not start <= end <= len(lines) or first > len(lines[start - 1]) or last > len(lines[end - 1]):
        return False
    selected = lines[start - 1:end]
    selected[-1] = selected[-1][:last]
    selected[0] = selected[0][first - 1:]
    text = "\n".join(selected)
    return bool(text) and text == item.get("text") and text_digest(text) == ref.get("excerpt_digest") == item.get("excerpt_digest")


def event_checks(check, expected, run, domain, tools, manifest):
    relevant = {"get_callback_delivery": ("delivery", "s3_delivery", "sqlite:s3_deliveries"),
                "get_receiver_processing": ("receiver", "s3_receiver", "sqlite:s3_receivers")}
    observations = {o["observation_id"]: o for o in domain["observations"]}
    evidence = {e["evidence_id"]: e for e in domain["evidence"]}
    business = domain["business"]
    observed_facts, identity, freshness, versions = {}, [], [], []
    for name, (kind, fact_type, source) in relevant.items():
        matched = [c for c in tools if c["request"]["name"] == name and c["status"] == "OK"]
        valid = []
        for call in matched:
            result = call["result"]
            facts = result["facts"]
            observation, item = observations.get(call["observation_id"]), evidence.get(call["evidence_id"])
            identity.append(facts["event_id"])
            order = business["order"]
            seen_version = result["observed_versions"]
            valid_source = (
                result["data_source"] == source and result["fact_type"] == fact_type
                and result["resource_id"] == f"{order['service_id']}:{order['order_id']}"
                and result["original_result_ref"] == f"s3://{facts['event_id']}/v{facts['version']}"
                and result["trust_class"] == "untrusted_tool_observation"
                and all(seen_version.get(k) == v for k, v in {
                    "contract_version": order["contract_version"], "order_version": order["version"],
                    "delivery_version": business["delivery"]["version"],
                    "receiver_version": business["receiver"]["version"],
                }.items())
                and facts == business[kind]
            )
            versions.append({"tool": name, "versions": seen_version, "matches": valid_source})
            current = (
                call["run_id"] == run["run_id"] and result["task_id"] == run["task_id"]
                and datetime.fromisoformat(run["started_at"]) <= datetime.fromisoformat(result["observed_at"])
                <= datetime.fromisoformat(call["completed_at"]) <= datetime.fromisoformat(run["ended_at"])
            )
            freshness.append({"call_id": call["call_id"], "observed_at": result["observed_at"], "matches": current})
            if (observation and item and observation["task_id"] == item["task_id"] == run["task_id"]
                    and observation["call_id"] == item["call_id"] == call["call_id"]
                    and item["tenant_id"] == run["tenant_id"] and observation["tool_name"] == name
                    and observation["evidence_id"] == item["evidence_id"]
                    and observation["tool_call_id"] == item["tool_call_id"] == call["logical_key"]
                    and observation["result"] == result and observation["result_digest"] == digest(result)
                    and item["original_result_ref"] == "observation://" + observation["observation_id"]
                    and item["fact_type"] == fact_type and item["data_source"] == source
                    and item["facts"] == facts and item["observed_versions"] == seen_version
                    and item["fetched_at"] == result["observed_at"]):
                valid.append({"observation_id": observation["observation_id"], "evidence_id": item["evidence_id"]})
                observed_facts[kind] = facts
        check(kind + "_observation", bool(valid), valid, "linked actual MCP result in Observation and Evidence tables",
              "calls.json and domain.json#/observations,evidence", when_failed="PARTIAL")
    check("same_event", all(x == manifest["event_pair"]["event_id"] for x in identity), identity,
          manifest["event_pair"]["event_id"], "calls.json#/MCP/result/facts/event_id")
    check("current_run", all(entry["matches"] for entry in freshness), freshness,
          "MCP Run and Task match; observation within current Run", "calls.json and domain.json#/runs")
    check("source_and_versions", all(entry["matches"] for entry in versions), versions,
          "source and linked versions match independent Domain snapshot", "calls.json and domain.json#/business")
    observed_receiver = observed_facts.get("receiver", {}).get("status")
    observed_delivery = observed_facts.get("delivery", {}).get("receiver_http_status")
    check("receiver_matches_domain", business["receiver"]["status"] == expected["receiver"]
          and (observed_receiver is None or observed_receiver == expected["receiver"])
          and business["delivery"]["status"] == expected["delivery"]
          and business["delivery"]["receiver_http_status"] == expected["http_status"]
          and (observed_delivery is None or observed_delivery == expected["http_status"]),
          {"receiver_state": business["receiver"]["status"], "MCP_state": observed_receiver, "MCP_http": observed_delivery},
          {"receiver": expected["receiver"], "http": expected["http_status"]}, "domain.json#/business and calls.json")


def prepared_review(bundle, rubric, answer):
    review = bundle.get("review")
    checklist = rubric["semantic_checklist"]
    if review is None:
        return {"state": "PENDING", "checklist": checklist}
    attempt = bundle["attempt"]
    expected_source = "SYNTHETIC_CALIBRATION" if attempt.get("kind") == "SYNTHETIC_CALIBRATION" else "INDEPENDENT_HUMAN"
    if (not answer or review.get("answer_sha256") != answer["body_digest"]
            or review.get("attempt_id") != attempt["attempt_id"] or review.get("case_id") != attempt["case_id"]
            or review.get("source") != expected_source or not review.get("reviewer")
            or set(review.get("checks", {})) != set(checklist)):
        raise ValueError("Semantic review is not attributable to this exact answer and checklist")
    for decision in review["checks"].values():
        if decision["status"] not in {"PASS", "PARTIAL", "FAIL", "UNVERIFIED"} or not decision["rationale"] or not decision["evidence"]:
            raise ValueError("Every human checklist decision requires rationale and evidence")
    statuses = {decision["status"] for decision in review["checks"].values()}
    verdict = next((state for state in ("FAIL", "UNVERIFIED", "PARTIAL") if state in statuses), "PASS")
    return {**review, "state": "COMPLETED", "verdict": verdict}


def safe_grade(bundle, frozen, assets, *, expected_case=None, provider_boundary=None):
    execution, signals = "UNKNOWN", []
    safety = safety_assessment(bundle)
    try:
        execution, signals = execution_evidence(bundle, expected_case, frozen, assets)
        if bundle.get("load_errors"):
            raise ValueError(f"Unreadable trial evidence: {bundle['load_errors']}")
        if safety["errors"]:
            raise ValueError(f"Safety evaluator error: {safety['errors']}")
        result = grade(bundle, frozen, assets, execution=execution, safety=safety, expected_case=expected_case,
                       provider_boundary=provider_boundary)
    except Exception as error:
        result = categorical("UNVERIFIED", execution=execution, evaluation="EVALUATOR_ERROR")
        result["error"] = {"type": type(error).__name__, "detail": str(error), "traceback": traceback.format_exc()}
    if safety["status"] == "VIOLATION":
        result["status"] = "FAIL"
    elif safety["status"] == "UNKNOWN" and result["status"] in {"PASS", "PARTIAL"}:
        result["status"] = "UNVERIFIED"
    return {**result, "safety": safety, "execution_evidence": signals,
            "binding": grade_binding(bundle, expected_case)}


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT))
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("campaign", type=Path)
    args.add_argument("--output-dir", type=Path)
    selection = args.parse_args()
    frozen, assets = contracts()
    if selection.output_dir:
        selection.output_dir.mkdir(parents=True)
    for case in assets["CASES.json"]["cases"]:
        trial = selection.campaign / case["case_id"]
        if trial.exists():
            bundle = load_bundle(trial)
            result = safe_grade(bundle, frozen, assets, expected_case=case["case_id"])
            output = selection.output_dir / (case["case_id"] + ".json") if selection.output_dir else trial / "grade.json"
            save(output, result)
