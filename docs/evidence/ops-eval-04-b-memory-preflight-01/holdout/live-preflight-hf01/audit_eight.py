"""Reconcile all eight SDK requests groups and check physical trial chronology."""
import argparse
from contextlib import closing, redirect_stdout
from datetime import datetime
import io
import json
from pathlib import Path
import sqlite3
import sys
from unittest.mock import patch

from run_eight import CAMPAIGN, ORDER, load, prior
import audit_mock as audit


def grant_provision(path):
    db = path / "domain.sqlite3"
    with closing(sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)) as connection:
        connection.row_factory = sqlite3.Row
        [row] = list(connection.execute(
            "SELECT grant_id, operator_id, evidence_ref, evidence_digest, created_at "
            "FROM assistant_runtime_audit WHERE action='PROVISION'"))
    return dict(row)


def reconcile(root):
    evidence = io.StringIO()
    with patch.multiple(audit, load=load, SLOTS=ORDER), patch.object(sys, "argv", [__file__, str(root)]), redirect_stdout(evidence):
        audit.main()
    report = json.loads(evidence.getvalue())
    plan, _, seeds, digest = load()
    campaign = audit.read(root / "campaign.json")
    need = prior.need
    need(campaign["campaign_id"] == CAMPAIGN and campaign["cases"] == list(ORDER) and
         campaign["manifest_sha256"] == digest and campaign["execution_sha"] ==
         prior.git("rev-parse", "HEAD").decode().strip(), "EXACT_CAMPAIGN_IDENTITY_MISMATCH")
    need({p.name for p in root.iterdir() if p.is_dir()} == set(ORDER), "OUT_OF_SCOPE_TRIAL_DIRECTORY")
    identities = {name: set() for name in ("database_file_identity", "run_id", "session_id", "grant_id")}
    request_keys = set()
    previous_finish = None
    windows, provisions = {}, {}
    for case in ORDER:
        path = root / case
        book = audit.read(path / "ledger.json")
        [binding] = book["bindings"]
        [grant] = book["grants"]
        for key, unique in identities.items():
            need(binding[key] not in unique, "SHARED_TRIAL_IDENTITY")
            unique.add(binding[key])
        provision = grant_provision(path)
        need(grant["service_identity"] == provision["operator_id"] == CAMPAIGN and
             provision["grant_id"] == binding["grant_id"] and
             provision["evidence_ref"] == CAMPAIGN + "/" + case and provision["evidence_digest"] == digest,
             "TRIAL_GRANT_NOT_BOUND_TO_NEW_CAMPAIGN")
        provisions[case] = provision
        requests = [audit.read(raw) for raw in sorted((path / "wire").glob("*.json"))]
        need(len(book["spends"]) == len(requests), "TRIAL_REQUEST_NOT_ACCOUNTED_FOR")
        for observed, settled in zip(requests, book["spends"], strict=True):
            [permit] = observed["send_grant"]
            need(permit["request_key"] == settled["request_key"] and
                 settled["request_key"] not in request_keys and settled["status"] == "DELIVERED" and
                 all(settled[k] == binding[k] for k in ("run_id", "session_id", "grant_id")),
                 "DUPLICATE_OR_MISATTRIBUTED_REQUEST")
            request_keys.add(settled["request_key"])
        start = datetime.fromisoformat(requests[0]["attempted_at_utc"])
        finish = datetime.fromisoformat(audit.read(path / "domain.json")["captured_at"])
        need(start < finish and (previous_finish is None or previous_finish < start), "TRIAL_CHRONOLOGY_DRIFT")
        if case == "HO01":
            seed = audit.read(path / "clock-seed-00.json")
            done = audit.read(path / "clock-finish-00.json")
            retry = datetime.fromisoformat(seed["retry_at"])
            observed = datetime.fromisoformat(seed["scheduled_observed_at"])
            rebuilt = datetime.fromisoformat(seed["now"])
            need(previous_finish < observed <= rebuilt < start < retry and
                 0 < (retry - observed).total_seconds() <= seeds["HO01"]["delay_seconds"] == 60
                 and done["remaining_seconds"] > 0, "HO01_NOT_REBUILT_LAST_OR_OUTSIDE_FROZEN_WINDOW")
        windows[case] = {"first_send": start.isoformat(), "final_domain_capture": finish.isoformat()}
        previous_finish = finish
    need(len(request_keys) == report["sdk_payloads_audited"], "CAMPAIGN_SEND_COUNT_DRIFT")
    return {**report, "original_denominator": len(plan["original_campaign"]["planned_cases"]),
            "executed_order": list(ORDER), "excluded_cases": plan["excluded_cases"],
            "independent_ledgers": len(identities["database_file_identity"]), "sent_and_settled": len(request_keys),
            "trial_windows": windows, "grant_provisions": provisions, "ho01_sibling_observed_at": observed.isoformat(),
            "ho01_rebuilt_at": rebuilt.isoformat(), "ho01_retry_at": retry.isoformat(),
            "ho01_min_send_remaining_seconds": min(
                audit.read(root / "HO01" / f"clock-dispatch-{index:02}.json")["remaining_seconds"]
                for index in range(1, report["case_results"]["HO01"]["sdk"] + 1)),
            "ho01_finish_remaining_seconds": done["remaining_seconds"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw", type=Path)
    args = parser.parse_args()
    print(json.dumps(reconcile(args.raw.resolve()), indent=2))


if __name__ == "__main__":
    main()
