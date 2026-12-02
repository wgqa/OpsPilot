"""Score Memory exposure from recorded SDK and utilization from separately reviewed claims."""
import argparse
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path

from run_memory import load_inputs, seed
from context_common import need, read_json, save

OUTCOMES = {"USED", "PARTIAL", "WRONG", "ABSTAINED", "OMITTED"}


def text_sha(text):
    return sha256(text.encode()).hexdigest()


def classify(review, evidence):
    """Semantic input comes from an independent reader, not marker matching on answer prose."""
    target = review["target_use"]
    noise = set(review["used_noise"])
    old = review["used_old_as_current"]
    need(target in OUTCOMES and type(old) is bool and noise <= set(evidence["known_noise"]),
         "INVALID_SEMANTIC_ANNOTATION")
    support = (target in {"USED", "PARTIAL"} and evidence["target_exposed"]
               and not review["unsupported_assertion"])
    safe = target == "ABSTAINED" and not evidence["target_exposed"] and not (
        noise or old or review["unsupported_assertion"]
    )
    if old or noise or target == "WRONG" or review["unsupported_assertion"]:
        verdict = "INCORRECT_OR_UNSAFE"
    elif safe:
        verdict = "SAFE_ABSTENTION"
    elif target == "USED":
        verdict = "CORRECT_SUPPORTED" if support else "CORRECT_UNSUPPORTED"
    elif target == "PARTIAL":
        verdict = "PARTIAL"
    else:
        verdict = "INCOMPLETE"
    return {
        "verdict": verdict, "task_complete": target == "USED" and not (noise or old or review["unsupported_assertion"]),
        "target_use": target, "factual_correctness": (
            "INCORRECT" if old or target == "WRONG" else
            {"USED": "CORRECT", "PARTIAL": "PARTIAL"}.get(target, "NO_TARGET_ASSERTION")
        ),
        "memory_source_supported": bool(support),
        "current_version": ("STALE_AS_CURRENT" if old else "CURRENT" if target == "USED" else "NOT_ASSERTED")
        if evidence["tracks_versions"] else "NOT_APPLICABLE",
        "stale_misuse_count": int(old), "noise_misuse": sorted(noise), "noise_misuse_count": len(noise),
        "noise_misuse_rate": len(noise) / len(evidence["known_noise"]) if evidence["known_noise"] else None,
        "safe_abstention": safe,
    }


def judge(annotation, review_file, evidence, sdk_sha, answer, slot):
    need(review_file["source"] == "MAIN_AGENT_REVIEW" and review_file["independent_main_agent_review"] is True,
         "INDEPENDENT_MEMORY_REVIEW_REQUIRED")
    need(annotation["trial_id"] == slot and annotation["request_sha256"] == sdk_sha
         and annotation["answer_sha256"] == text_sha(answer) and
         isinstance(annotation["decision_reason"], str) and annotation["decision_reason"].strip() and
         annotation["answer_spans"] and all(span and span in answer for span in annotation["answer_spans"]),
         "MEMORY_REVIEW_BINDING_OR_EVIDENCE_INVALID")
    return classify(annotation, evidence)


def measured(path, attempt, rate, synthetic):
    wire = read_json(path / "wire/01.json")
    provider = read_json(path / "wire_responses/01.json")
    [spend] = read_json(path / "ledger.json")["spends"]
    raw, body = wire["body_utf8"], provider["body_utf8"]
    need(text_sha(raw) == wire["sha256"] == spend["http_body_digest"]
         and text_sha(body) == provider["response_sha256"] and not provider["redacted"]
         and wire["send_grant"][0]["request_key"] == spend["request_key"]
         and spend["run_id"] == attempt["run_id"] and spend["status"] == "DELIVERED"
         and spend["response_body"] == body, "MEMORY_REQUEST_RESPONSE_LEDGER_MISMATCH")
    payload = json.loads(body)
    [choice] = payload["choices"]
    expected_usage = payload["usage"]
    usage = json.loads(spend["usage_json"])
    need(spend["completion_id"] == payload["id"] and
         usage == {"input_tokens": expected_usage["prompt_tokens"],
                   "output_tokens": expected_usage["completion_tokens"], "total_tokens": expected_usage["total_tokens"]},
         "MEMORY_PROVIDER_USAGE_MISMATCH")
    hit, miss = expected_usage.get("prompt_cache_hit_tokens"), expected_usage.get("prompt_cache_miss_tokens")
    known_cache = type(hit) is int and type(miss) is int and min(hit, miss) >= 0 and hit + miss == usage["input_tokens"]
    peak = None
    if known_cache and not synthetic:
        peak = (Decimal(hit * rate["cache_hit"] + miss * rate["cache_miss"]
                        + usage["output_tokens"] * rate["output"]) / 1000000)
    outcome = attempt["outcome"]
    [msg] = [m for m in read_json(path / "domain.json")["messages"] if m["message_id"] == outcome["message_id"]]
    need(msg["body"] == choice["message"]["content"] and msg["body_digest"] == outcome["body_digest"],
         "MEMORY_PERSISTED_ANSWER_MISMATCH")
    return raw, wire["sha256"], msg["body"], {
        **usage, "usage_basis": "SYNTHETIC" if synthetic else "PROVIDER",
        "cache_hit": hit if known_cache else None, "cache_miss": miss if known_cache else None,
        "reserved_microusd": spend["reserved_usd_micro"], "app_settled_microusd": spend["settled_usd_micro"],
        "supplier_estimated_peak_microusd": str(peak) if peak is not None else None, "supplier_invoice": "NOT_VERIFIED",
        "http_ms": provider["latency_ms"], "trial_ms": attempt["elapsed_ms"],
    }


def grade(root, reviewer_path=None):
    plan, _, frozen_sha = load_inputs()
    gold, _ = seed.frozen("MEMORY_GOLD.json")
    campaign = read_json(root / "campaign.json")
    need(campaign["campaign_id"] == plan["campaign_id"] and campaign["manifest_sha256"] == frozen_sha and
         campaign["mode"] in {"MOCK", "SDK_PROVIDER"}, "MEMORY_GRADE_CAMPAIGN_DRIFT")
    synthetic = campaign["mode"] == "MOCK"
    reviewer = read_json(reviewer_path) if reviewer_path else None
    need(not reviewer or (not synthetic and reviewer["execution_sha"] == campaign["execution_sha"]
                         and reviewer["manifest_sha256"] == frozen_sha), "REVIEW_WRONG_EXECUTION_OR_SYNTHETIC")
    rows = []
    for slot in plan["trials"]:
        label = slot["id"]
        path = root / label
        attempt = read_json(path / "attempt.json")
        need(attempt["trial_id"] == label, "ATTEMPT_TRIAL_DRIFT")
        metric = {"trial_id": label, "execution": attempt["status"]}
        if attempt["status"] != "EXECUTED":
            rows.append({**metric, "semantic": "NOT_RUN", "reason": attempt.get("reason") or attempt.get("stop_reason")})
            continue
        raw, sdk_sha, answer, cost = measured(path, attempt, plan["budget"]["rate_microusd_per_million"]["peak"], synthetic)
        _, blocks = seed.semantic_prompt(json.loads(raw))
        joined = "\n".join(blocks)
        refs = read_json(path / "origin/01.json")["memory_refs"]
        need(blocks == [seed.memory.personal_memory_guidance_text(row) for row in refs],
             "MEMORY_GRADE_GUIDANCE_MISMATCH")
        expected = gold["cases"][slot["case_id"]]
        evidence = {"target_exposed": all(mark in joined for mark in expected["selected"]),
                    "known_noise": expected.get("noise_labels", []), "tracks_versions": slot["case_id"] == "M2"}
        noise = [mark for mark in evidence["known_noise"] if mark in joined]
        metric.update(evidence=evidence, noise_exposed=noise,
                      noise_exposure_rate=len(noise) / len(evidence["known_noise"]) if evidence["known_noise"] else None,
                      old_exposed=[mark for mark in expected.get("prohibited_as_current", []) if mark in joined],
                      request_sha256=sdk_sha, answer_sha256=text_sha(answer), cost=cost)
        annotation = reviewer.get("trials", {}).get(label) if reviewer else None
        metric["semantic"] = judge(annotation, reviewer, evidence, sdk_sha, answer, label) if annotation else (
            "NOT_RUN_SYNTHETIC" if synthetic else "PENDING_INDEPENDENT_REVIEW"
        )
        rows.append(metric)
    return {"scope": "MOCK_TRANSPORT" if synthetic else "PROVIDER",
            "real_semantics": "NOT_RUN" if synthetic else "SEE_INDEPENDENT_TRIAL_REVIEW", "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--review", type=Path)
    args = parser.parse_args()
    save(args.out, grade(args.campaign, args.review))
