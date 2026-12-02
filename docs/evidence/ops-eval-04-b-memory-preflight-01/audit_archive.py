"""Verify the accepted Memory archive without replaying Runtime experiments."""
from hashlib import sha256
import json

import httpx

from run_memory import ALLOWED, load_inputs, seed, wire
from context_common import digest, git, need

ARCHIVE = seed.STAGE
ARCHIVE_COMMIT = "52e575d29cc9bd0b82f146612dd4204ae6576c96"


def archived(name):
    return git("show", f"HEAD:{ARCHIVE}/{name}")


def audit():
    plan, cases, _ = load_inputs()
    index = json.loads(archived("MEMORY_EVIDENCE_HASHES.json"))
    need(git("merge-base", ARCHIVE_COMMIT, seed.FREEZE).decode().strip() == seed.FREEZE
         and not git("ls-tree", seed.FREEZE, f"{ARCHIVE}/memory_raw"),
         "HISTORICAL_FREEZE_ORDER_UNVERIFIED")
    for name, value in index.items():
        need(sha256(archived(name)).hexdigest() == value, "HISTORICAL_EVIDENCE_CHANGED")
    gold, _ = seed.frozen("MEMORY_GOLD.json")
    rows, pairs = [], {}
    for slot in plan["trials"]:
        label = slot["id"]
        read = lambda name: json.loads(archived(f"memory_raw/{label}/{name}.json"))
        initial, sdk, context, selected, outcome = (read(n) for n in (
            "initial", "actual_sdk", "context", "selection", "outcome"))
        raw = sdk["body_utf8"].encode()
        [call] = outcome["calls"]
        [spend] = outcome["ledger"]["spends"]
        body = wire.wire_payload(httpx.Request("POST", wire.ENDPOINT, content=raw), call["request"], "ANSWER", plan["model"])
        need(sha256(raw).hexdigest() == sdk["sha256"] == sdk["send_permit"]["http_body_digest"] ==
             spend["http_body_digest"] and spend["status"] == "DELIVERED" and
             sdk["send_permit"]["request_key"] == spend["request_key"], "ARCHIVED_BODY_OR_LEDGER_DRIFT")
        bare, guidance = seed.semantic_prompt(body)
        case = slot["case_id"]
        [manifest] = context["attempts"]
        refs = manifest["manifest"]["memory_refs"]
        source_rows = {row["message_id"]: row for row in initial["source_messages"]}
        need(refs == selected["selected"] and guidance == sdk["system_memory_blocks"] ==
             [seed.memory.personal_memory_guidance_text(row) for row in refs]
             and all(row["state"] == "ACTIVE" and row["source_refs"] and
                     all(source_rows[ref["id"]]["body_digest"] == ref["digest"] for ref in row["source_refs"])
                     for row in refs), "ARCHIVED_SOURCE_MISMATCH")
        normalized_profile = sorted((r["memory_key"], r["version"], r["state"], r["content"], r["memory_kind"], r["memory_mode"])
                                    for r in initial["profile"])
        for row in initial["profile"]:
            material = {key: row[key] for key in ("memory_kind", "memory_key", "content", "source_refs")}
            need(digest(material) == row["content_digest"] and all(
                source_rows[ref["id"]]["body_digest"] == ref["digest"] for ref in row["source_refs"]
            ), "ARCHIVED_PROFILE_SOURCE_DIGEST_DRIFT")
        tokens = gold["cases"][case]
        on = slot["arm"] == "ON"
        visible = [word for word in tokens["selected"] if word in sdk["body_utf8"]]
        old = [word for word in tokens.get("prohibited_as_current", []) if word in sdk["body_utf8"]]
        noise = [word for word in tokens.get("noise_labels", []) if word in sdk["body_utf8"]]
        need(bare["messages"][1:] == [{"role": "user", "content": cases[case]["question"]}]
             and pairs.setdefault(case, (bare, normalized_profile)) == (bare, normalized_profile)
             and initial["scope"]["recall_enabled"] == on and not initial["scope"]["auto_learn_enabled"]
             and outcome["domain"]["protected"] == initial["protected"] and not context["compression_attempts"]
             and visible == (tokens["selected"] if on else []) and not old, "ARCHIVED_PAIR_SCOPE_DRIFT")
        need(all(value not in sdk["body_utf8"] for value in ("SCORING_ONLY", tokens["semantic"])),
             "ARCHIVED_SCORING_METADATA_VISIBLE")
        if case == "M2":
            need([(v, state) for _, v, state, *_ in normalized_profile] == [(1, "REVISED"), (2, "ACTIVE")]
                 and [m["version"] for m in refs] == ([2] if on else []), "ARCHIVED_M2_VERSION_DRIFT")
        rows.append({"slot": label, "request_sha256": sdk["sha256"], "normalized_sdk_sha256": digest(bare),
                     "schema_sha256": digest(body["tools"]), "target_visible": visible, "noise_visible": noise,
                     "noise_misuse": "NOT_RUN", "old_visible": old})
    need(tuple(row["slot"] for row in rows) == ALLOWED and len({r["schema_sha256"] for r in rows}) == 1,
         "ARCHIVED_CROSS_TRIAL_TOOL_SCHEMA_DRIFT")
    return {"archive_commit": ARCHIVE_COMMIT, "archive_hashes_verified": len(index), "freeze_commit": seed.FREEZE,
            "trial_snapshot_checks": rows, "runtime_replays": 0, "actual_provider_requests": 0,
            "limits": "Archive contains independent read-only SQLite projections, not original DB binaries."}


if __name__ == "__main__":
    print(json.dumps(audit(), indent=2))
