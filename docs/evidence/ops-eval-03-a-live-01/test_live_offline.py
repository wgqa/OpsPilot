"""Focused zero-egress tests for the live-campaign guards and evidence."""
from datetime import datetime, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import unittest
from unittest.mock import patch

import httpx

from run_live import CASES, HERE, load_readiness, read_json, run_trial
from live_transport import ENDPOINT, LiveTransport, StopCampaign, response_fault
from run_mock import configure_env, synthetic_choice
from score_live import cost_rows
from wire_grader import check_boundary, trial_bundle
from grader import outcome_body


class LiveOffline(unittest.TestCase):
    def setUp(self):
        manifest = read_json(HERE / "LIVE_MANIFEST.json")
        self.profile = manifest["model"]
        self.budget = manifest["budget"]

    def test_budget_and_missing_usage_are_stops(self):
        self.assertEqual("PROVIDER_USAGE_UNKNOWN", response_fault(200, {}, self.profile, set()))
        payload = {"usage": {"prompt_tokens": 12001, "completion_tokens": 0, "total_tokens": 12001}}
        self.assertEqual("PROVIDER_USAGE_EXCEEDED_BOUND", response_fault(200, payload, self.profile, set()))
        self.assertEqual("PROVIDER_HTTP_429", response_fault(429, {}, self.profile, set()))

    def test_inner_transport_refuses_ungranted_or_excess_wire(self):
        with TemporaryDirectory() as temp:
            path = Path(temp)
            body = httpx.Request("POST", ENDPOINT, content=b"{}")
            state = {"initiated": 0}
            transport = LiveTransport(path, "synthetic-test-key-only", self.profile, self.budget, {}, state)
            with patch("live_transport.ledger", return_value={"spends": []}):
                with self.assertRaisesRegex(StopCampaign, "FORMAL_PROVIDER_SEND_GRANT_REQUIRED"):
                    transport.before_send(body)
            state["initiated"] = 16
            with self.assertRaisesRegex(StopCampaign, "CAMPAIGN_REQUEST_BOUND"):
                transport.before_send(body)

    def test_one_real_adapter_pair_inside_formal_sdk_with_stub_only_at_network_edge(self):
        manifest, accepted_profile, dataset, fixture, turn, frozen, _ = load_readiness(
            Path(os.environ["OPS_EVAL_OFFLINE_CREDENTIAL_FIXTURE"]),
        )
        received = []

        async def synthetic_network(_transport, request):
            item = json.loads(request.content)
            received.append(item)
            message, reason = synthetic_choice(item["messages"])
            number = len(received)
            return httpx.Response(200, headers={"x-ds-request-id": f"stub-req-{number}"}, json={
                "id": f"stub-completion-{number}", "object": "chat.completion", "created": 1, "model": "deepseek-flash",
                "choices": [{"index": 0, "message": message, "finish_reason": reason}],
                "usage": {"prompt_tokens": 3000, "completion_tokens": 96, "total_tokens": 3096,
                          "prompt_cache_hit_tokens": 2000, "prompt_cache_miss_tokens": 1000},
            })

        anchor = datetime.now(timezone.utc).replace(microsecond=0)
        campaign = {"initiated": 0, "execution_sha": "OFFLINE_TEST", "authorization_sha256": "1" * 64}
        with TemporaryDirectory() as temp, patch.dict(os.environ), patch.object(
            httpx.AsyncHTTPTransport, "handle_async_request", new=synthetic_network,
        ):
            root = Path(temp)
            configure_env(accepted_profile, fixture)
            for case, variant in zip(CASES, ("queued", "processed")):
                path = root / case
                stop = run_trial(path, root / CASES[0] if case == CASES[1] else None, variant, manifest, dataset,
                                 fixture, turn, frozen, "offline-preflight-placeholder", anchor, campaign)
                self.assertIsNone(stop, (case, stop, read_json(path / "attempt.json")))
                bundle = trial_bundle(path)
                _, answer = outcome_body(bundle["domain"])
                status, result = check_boundary(bundle, bundle["domain"]["runs"][0], answer)
                self.assertEqual("PASS", status, result)
                self.assertIn(variant.upper(), answer["body"])
                costs, unmatched = cost_rows(path, self.budget)
                self.assertEqual(3, len(costs))
                self.assertEqual([], unmatched)
                self.assertTrue(all(row["cache_hit_tokens"] == 2000 and row["app_settled_microusd"] == 1016 for row in costs))
        self.assertEqual(6, campaign["initiated"])
        self.assertEqual(6, len(received))


if __name__ == "__main__":
    unittest.main(verbosity=2)
