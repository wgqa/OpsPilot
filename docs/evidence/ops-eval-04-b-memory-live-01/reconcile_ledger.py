"""Reconcile every attempted Memory slot, including stopped and unsettled slots."""
import argparse
from hashlib import sha256
import json
from pathlib import Path

SLOTS = ("M1-ON", "M1-OFF", "M2-ON", "M2-OFF", "M3-ON", "M3-OFF")


def read(path, default=None):
    return json.loads(path.read_bytes()) if path.is_file() else default


def usage_from_response(wire_response):
    if not wire_response or not wire_response.get("body_utf8") or wire_response.get("redacted"):
        return {}
    raw = wire_response["body_utf8"].encode()
    if sha256(raw).hexdigest() != wire_response["response_sha256"]:
        return {}
    try:
        usage = json.loads(raw).get("usage", {})
    except (AttributeError, ValueError):
        return {}
    if isinstance(usage, dict) and all(type(usage.get(k)) is int and usage[k] >= 0 for k in (
            "prompt_tokens", "completion_tokens", "total_tokens")):
        if usage["prompt_tokens"] + usage["completion_tokens"] == usage["total_tokens"]:
            return usage
    return {}


def report(root):
    identity = read(root / "campaign.json")
    outcome = read(root / "campaign_outcome.json", {})
    assert identity and tuple(identity["cases"]) == SLOTS
    rows = []
    for name in SLOTS:
        trial = root / name
        attempt = read(trial / "attempt.json", {})
        book = read(trial / "ledger.json", {})
        spends = book.get("spends", [])
        wire = read(trial / "wire/01.json", {})
        response = read(trial / "wire_responses/01.json", {})
        observed = usage_from_response(response)
        if wire:
            [grant] = wire["send_grant"]
            digest = sha256(wire["body_utf8"].encode()).hexdigest()
            integrity = (digest == wire["sha256"] == grant["http_body_digest"]
                         and any(row["request_key"] == grant["request_key"] and row["http_body_digest"] == digest
                                 for row in spends))
        else:
            integrity = None
        rows.append({
            "slot": name, "status": attempt.get("status", "UNVERIFIED"),
            "reason": attempt.get("stop_reason") or attempt.get("reason"),
            "wire_recorded": bool(wire), "wire_ledger_integrity": integrity,
            "http_status": response.get("status_code"), "latency_ms": response.get("latency_ms"),
            "usage": observed or None, "ledger_status": [row["status"] for row in spends],
            "reserve_microusd": sum(row["reserved_usd_micro"] for row in spends) if book else None,
            "settled_microusd": sum(row["settled_usd_micro"] or 0 for row in spends) if book else None,
            "unsettled": [row["request_key"] for row in spends
                          if row["status"] in {"UNKNOWN", "SEND_GRANTED", "RESERVED", "RESPONSE_STORED"}],
        })
    return {"mode": identity["mode"], "attempts_reported": outcome.get("attempts"),
            "recorded_wire_requests": sum(row["wire_recorded"] for row in rows),
            "known_reserve_microusd": sum(row["reserve_microusd"] or 0 for row in rows),
            "known_app_settled_microusd": sum(row["settled_microusd"] or 0 for row in rows),
            "missing_response_usage": [row["slot"] for row in rows if row["wire_recorded"] and not row["usage"]],
            "unknown_trial_ledgers": [row["slot"] for row in rows if row["reserve_microusd"] is None
                                      and row["status"] != "NOT_RUN"],
            "supplier_invoice": "NOT_VERIFIED", "rows": rows}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--campaign", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with args.out.open("x", encoding="utf-8", newline="\n") as file:
        json.dump(report(args.campaign), file, indent=2)
        file.write("\n")
