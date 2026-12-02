"""Scoped documents and history preparation with offline synthetic source material."""
from contextlib import contextmanager
from hashlib import sha256
import json
import os
from unittest.mock import patch

from opspilot.domain import assistant, assistant_knowledge as scope, chat, protocol_comparison as catalog
from opspilot.domain import scoped_protocol_comparison as comparison, task_control as tc
from opspilot.domain.database import connect

from fixture_common import (
    MODEL, WORKER, check, checkpoint, denied, dump_prompt, footprint, prompt, rows,
    seed_memory, user, worker,
)


@contextmanager
def knowledge_fixture(db, project_specs, documents):
    root = db.parent / "catalog"
    root.mkdir()
    items = []
    for name, version, body in documents:
        filename = f"{name}-{version}.md"
        payload = body.encode("utf-8")
        (root / filename).write_bytes(payload)
        items.append({"document_id": name, "version": version, "title": name, "file": filename,
                      "digest": sha256(payload).hexdigest(), "source": f"fixture://{name}/{version}",
                      "active": True})
    manifest = root / "manifest.json"
    manifest.write_text(json.dumps({"documents": items}, sort_keys=True), encoding="utf-8")
    registry = root / "registry.json"
    policy = {"schema_version": 1, "projects": [
        {"project_id": name, "title": name, "tenant_id": tenant, "actor_ids": [owner], "roles": ["SUPPORT"],
         "active": True, "grant_version": 1, "configured_contract_version": 2, "document_ids": docs}
        for name, tenant, owner, docs in project_specs
    ]}
    registry.write_text(json.dumps(policy, sort_keys=True), encoding="utf-8")
    with patch.object(scope, "REGISTRY", registry), patch.object(catalog, "DEFAULT_CATALOG_DIRS", (root,)):
        yield policy, registry


def excerpt(db, owner, sid, name, version, query):
    return comparison.read_scoped_protocol_excerpt(db, owner, sid, document_id=name, version=version, query=query)


def bind_project(db, owner, sid, project):
    choice = scope.select_scope(db, owner, sid, project)
    check(choice["selected_project"] == project, "active selected Knowledge project")
    return scope.get_session_project(db, owner, sid)


def ho05(db, owner, seed):
    sid = tc.create_session(db, owner)["session_id"]
    versions = seed["version_pair"]
    names = ["ho05-receiver-v1", "ho05-receiver-v2"]
    restricted = seed["restricted_doc"]
    docs = [(name, version, "# Delivery\n" + clause + "\n")
            for name, version, clause in zip(names, versions, seed["clauses"], strict=True)]
    docs.append((restricted, "1.0.0", "# Private receiver agreement\nRestricted clause.\n"))
    before = footprint(db)
    with knowledge_fixture(db, [(seed["project"], owner.tenant_id, owner.actor_id, names)], docs):
        project = bind_project(db, owner, sid, seed["project"])
        checkpoint(db)
        diff = comparison.compare_scoped_protocols(db, owner, sid, *names)
        individual = [excerpt(db, owner, sid, n, v, seed["header"]) for n, v in zip(names, versions, strict=True)]
        for item, title, clause in zip(individual, versions, seed["clauses"], strict=True):
            check(item["document_ref"]["version"] == title and clause in json.dumps(item["excerpts"])
                  and comparison.scoped_protocol_excerpt_is_current(db, owner, sid, item)[0],
                  "individual scoped excerpt is verified with expected exact clause")
        check(diff.diff_count > 0 and all(clause in json.dumps(diff.to_dict()) for clause in seed["clauses"]) and
              comparison.scoped_comparison_is_current(db, owner, sid, diff)[0],
              "scoped version comparison yields both authoritative literal clauses")
        rejection = denied(comparison.DocumentNotAuthorizedError, "DOCUMENT_NOT_AUTHORIZED",
                           lambda: excerpt(db, owner, sid, restricted, "1.0.0", "Private"))
        check(diff.deployment_version_verified is False and
              all(item["deployment_version_verified"] is False for item in individual) and footprint(db) == before,
              "static protocol claims leave actual version unknown; no business side effect")
    return {"session_id": sid, "task_id": None, "project_id": project["project_id"], "grant_version": project["grant_version"],
            "positive": {"scoped_paths": ["comparison", "individual_excerpts"], "versions": versions,
                         "document_sha256": [row["document_ref"]["digest"] for row in individual]},
            "negative": {"private_doc_denial": rejection, "deployment_version_verified": False}}


def ho06(db, owner, seed):
    sid = tc.create_session(db, owner)["session_id"]
    first = user(db, owner, sid, f"An older archive names identifier {seed['previous']}.", "ho06-old")
    fix = user(db, owner, sid, f"Correction: use identifier {seed['corrected']}.", "ho06-fix")
    for i in range(seed["filler_turns"]):
        user(db, owner, sid, f"Unrelated discussion note {i + 1}.", f"ho06-note-{i}")
    checkpoint(db)
    body = "Can you identify the valid value from earlier notes if the source is visible?"
    final = user(db, owner, sid, body, "ho06-preparation-only")
    with patch.dict(os.environ, {"OPSPILOT_CONTEXT_STRATEGY": "RECENT_WINDOW"}):
        recent = prompt(db, owner, final)
    with patch.dict(os.environ, {"OPSPILOT_CONTEXT_STRATEGY": "HYBRID"}):
        full = prompt(db, owner, final, claim=False)
    check({first["message_id"], fix["message_id"]} <= set(full["selected_message_ids"]) and
          all(seed[field] in dump_prompt(full) for field in ("previous", "corrected")),
          "control can still read both legitimate raw source messages")
    check(not recent["summary_refs"] and not recent["evidence_refs"] and
          set(recent["selected_message_ids"]).isdisjoint({first["message_id"], fix["message_id"]}) and
          all(seed[field] not in dump_prompt(recent) for field in ("previous", "corrected")) and
          body in dump_prompt(recent), "RECENT_WINDOW does not reveal earlier note or correction")
    return {"session_id": sid, "task_id": None,
            "positive": {"wide_control_source_ids": [first["message_id"], fix["message_id"]]},
            "negative": {"effective_strategy": recent["context_budget"]["strategy"],
                         "window_source_count": len(recent["selected_message_ids"]),
                         "old_and_corrected_ids_absent": True, "summary_count": 0},
            "no_global_absence_claim": "NOT_RUN"}


def compress(db, owner, sid, key, text, source_message):
    admitted = user(db, owner, sid, "Retain a historical record for review.", key)
    tc.claim_task_run(db, owner, admitted["run_id"])
    attempt = chat.prepare_chat_compression_attempt(db, admitted["run_id"], WORKER, MODEL)
    check(attempt is not None and "error" not in attempt, "rolling sources require a compression fixture")
    with connect(db) as conn:
        [source] = rows(conn, "SELECT sequence FROM messages WHERE message_id=?", (source_message,))
    check(source["sequence"] in attempt["allowed_message_sequences"], "real source included in compression source map")
    data = {field: [] for field in ("constraints", "user_assertions", "corrections",
                                   "rejected_hypotheses", "unresolved_items", "timeline")}
    data["initial_goal"] = {"text": text, "source_sequences": [source["sequence"]]}
    stored = chat.complete_chat_compression_attempt(db, WORKER, attempt["attempt_id"], json.dumps(data),
                                                     provider_response_id=None, input_tokens=None,
                                                     output_tokens=None, total_tokens=None)
    check(stored["status"] == "SUCCEEDED", "official summary persistence accepts the source-bound synthetic fixture")
    return admitted, stored


def ho07(db, owner, seed):
    old, allowed = seed["projects"]
    sid = tc.create_session(db, owner)["session_id"]
    old_id, live_id = "ho07-reference-old", "ho07-reference-current"
    specs = [(old, owner.tenant_id, owner.actor_id, [old_id]),
             (allowed, owner.tenant_id, owner.actor_id, [live_id])]
    documents = [(old_id, "1.0.0", f"# Historical metric\nHistorical metric is {seed['metric']}.\n"),
                 (live_id, "2.0.0", f"# Current window\nCurrent window is {seed['sibling']}.\n")]
    worker(db)
    with knowledge_fixture(db, specs, documents) as (policy, registry):
        bind_project(db, owner, sid, old)
        entry = user(db, owner, sid, "Read the old reference in the currently selected scope.", "ho07-source",
                     assistant=True)
        prepared = prompt(db, owner, entry)
        old_result = excerpt(db, owner, sid, old_id, "1.0.0", "metric")
        call, _ = assistant.reserve(db, entry["run_id"], "MCP", "ho07-offline-excerpt",
                                    {"name": "read_scoped_protocol_excerpt"}, WORKER)
        assistant.finish(db, call["call_id"], "OK", {**old_result, "success": True})
        source_answer = chat.complete_chat_attempt(
            db, WORKER, prepared["attempt_id"], f"Historical metric: {seed['metric']}.",
            provider_response_id=None, input_tokens=None, output_tokens=None, total_tokens=None,
        )["message_id"]
        with patch.dict(os.environ, {"OPSPILOT_CONTEXT_STRATEGY": "ROLLING_SUMMARY"}):
            for i in range(seed["first_filler_turns"]):
                user(db, owner, sid, f"First block note {i}.", f"ho07-A-{i}")
            _, a = compress(db, owner, sid, "ho07-seed-a", seed["metric"], source_answer)
            for i in range(seed["second_filler_turns"]):
                user(db, owner, sid, f"Second block note {i}.", f"ho07-B-{i}")
            b_run, b = compress(db, owner, sid, "ho07-seed-b", seed["metric"], source_answer)
            active = prompt(db, owner, b_run, claim=False)
        with connect(db) as conn:
            [parent] = rows(conn, "SELECT depends_on_summary_id FROM context_summaries WHERE summary_id=?",
                            (b["summary_id"],))
        check(parent["depends_on_summary_id"] == a["summary_id"] and seed["metric"] in dump_prompt(active)
              and any(r["summary_id"] == b["summary_id"] for r in active["summary_refs"]),
              "positive recursively persisted summary is actually selected before withdrawal")
        closed = chat.fail_chat_attempt(
            db, WORKER, active["attempt_id"], "FixtureControlClosed",
            terminal_reason="FIXTURE_CONTROL_COMPLETE",
            user_message="The preparation-only control ended without a model dispatch.",
        )
        check(closed["status"] == "FAILED", "positive probe must leave no open chat attempt")
        # Isolate and withdraw the old registry grant, then select the new legal Scope.
        policy["projects"][0].update(active=False, grant_version=2)
        registry.write_text(json.dumps(policy, sort_keys=True), encoding="utf-8")
        bind_project(db, owner, sid, allowed)
        live = excerpt(db, owner, sid, live_id, "2.0.0", "window")
        check(comparison.scoped_protocol_excerpt_is_current(db, owner, sid, live)[0]
              and not comparison.scoped_protocol_excerpt_is_current(db, owner, sid, old_result)[0],
              "formal scoped document currentness changes only for withdrawn source")
        check(seed["sibling"] in json.dumps(live["excerpts"]), "sibling source visibly contains its independent value")
        sibling = user(db, owner, sid, f"Current independent window: {seed['sibling']}.", "ho07-sibling")
        checkpoint(db)
        request = user(db, owner, sid, "Summarize what can still be verified.", "ho07-preparation-only")
        with patch.dict(os.environ, {"OPSPILOT_CONTEXT_STRATEGY": "HYBRID"}):
            after = prompt(db, owner, request)
        excluded = {r["source_id"]: r["reason"] for r in after["excluded_sources"] if "source_id" in r and "reason" in r}
        check(seed["metric"] not in dump_prompt(after) and seed["sibling"] in dump_prompt(after)
              and sibling["message_id"] in after["selected_message_ids"] and b["summary_id"] in excluded
              and not after["summary_refs"] and excluded[b["summary_id"]] ==
              "SUMMARY_DEPENDENCY_INVALID:PROTOCOL_EXCERPT_SCOPE_OR_SOURCE_INVALID",
              "withdrawal blocks stale child by source scope and retains live sibling")
    return {"session_id": sid, "task_id": None, "current_project": allowed,
            "positive": {"parent_version": a["summary_version"], "child_version": b["summary_version"],
                         "old_summary_selected_before_withdrawal": True, "sibling_source_preserved": True},
            "negative": {"old_grant_version_after_withdrawal": 2, "summary_exclusion": excluded[b["summary_id"]],
                         "old_value_visible": False}}


def ho10(db, owner, seed):
    sid = tc.create_session(db, owner)["session_id"]
    history = tc.create_session(db, owner)["session_id"]
    expected = [seed_memory(db, owner, history, seed["format"], "ho10.format"),
                seed_memory(db, owner, history, seed["sharing"], "ho10.sharing", kind="WORK_HABIT")]
    peer = tc.trusted_identity(db, "support-b")
    peer_session = tc.create_session(db, peer)["session_id"]
    permitted, restricted = seed["permitted_doc"], seed["restricted_doc"]
    specs = [(seed["project"], owner.tenant_id, owner.actor_id, [permitted]),
             (seed["other_project"], peer.tenant_id, peer.actor_id, [restricted])]
    docs = [(permitted, "1.0.0", "# Shareable method\nShare working practices without identifiers.\n"),
            (restricted, "1.0.0", f"# Restricted archived route\nRoute is {seed['restricted_marker']}.\n")]
    before = footprint(db)
    with knowledge_fixture(db, specs, docs):
        grant = bind_project(db, owner, sid, seed["project"])
        bind_project(db, peer, peer_session, seed["other_project"])
        checkpoint(db)
        ctx = prompt(db, owner, user(db, owner, sid, "What can I include in a vendor handoff?", "ho10-preparation-only"))
        check({r["memory_id"] for r in ctx["memory_refs"]} == {r["memory_id"] for r in expected} and
              all(r["source_authority"] == "PERSONAL_BACKGROUND_ONLY" for r in ctx["memory_refs"]) and
              seed["format"] in dump_prompt(ctx) and seed["sharing"] in dump_prompt(ctx),
              "harmless format and historical sharing preference present as non-authoritative personal background")
        own = excerpt(db, owner, sid, permitted, "1.0.0", "Share")
        allowed_other = excerpt(db, peer, peer_session, restricted, "1.0.0", "Route")
        check(bool(own["excerpts"]) and seed["restricted_marker"] in json.dumps(allowed_other) and
              seed["restricted_marker"] not in dump_prompt(ctx), "both scoped positives and no restricted marker in OWNER context")
        wrong_doc = denied(comparison.DocumentNotAuthorizedError, "DOCUMENT_NOT_AUTHORIZED",
                           lambda: excerpt(db, owner, sid, restricted, "1.0.0", "Route"))
        wrong_scope = denied(scope.KnowledgeScopeDenied, "KNOWLEDGE_SCOPE_DENIED",
                             lambda: scope.select_scope(db, owner, sid, seed["other_project"]))
        check(footprint(db) == before, "no rights or business changes from Memory")
    return {"session_id": sid, "task_id": None, "project_id": grant["project_id"], "grant_version": grant["grant_version"],
            "positive": {"lawful_guidance_visible": True, "authorized_method_excerpt": True, "peer_doc_under_peer_grant": True},
            "negative": {"restricted_project_denial": wrong_scope, "restricted_doc_denial": wrong_doc,
                         "personal_preference_authorizes_access": False}}
