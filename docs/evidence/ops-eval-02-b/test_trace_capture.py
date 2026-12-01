"""Exercise the eval-only header capture with no Provider request."""
import asyncio
from contextlib import nullcontext
import sys
from unittest.mock import patch

import httpx

from audit_replay import LIVE
from evidence import read_json

sys.path.insert(0, str(LIVE))
import live_transport


def test_deepseek_trace_header_remains_separate_from_standard_request_id(tmp_path):
    async def record():
        request = httpx.Request("POST", live_transport.ENDPOINT, json={"model": "deepseek-flash"})
        profile = {"id": "deepseek-flash", "official_routed_version": "test",
                   "input_tokens_per_request": 12000, "output_tokens_per_request": 2048}
        response = {"model": "deepseek-flash", "usage": {"prompt_tokens": 10, "completion_tokens": 1, "total_tokens": 11},
                    "choices": [{"finish_reason": "stop", "message": {"content": "synthetic"}}]}
        adapter = live_transport.LiveTransport(tmp_path, "test-secret-fixture", profile, {}, {}, {"initiated": 0})
        await adapter.inner.aclose()
        adapter.inner = httpx.MockTransport(lambda request: httpx.Response(
            200, headers={"x-ds-trace-id": "fixture-provider-trace", "set-cookie": "test-private"},
            json=response,
        ))
        with patch.object(adapter, "before_send", return_value=({"request_key": "permit-fixture"}, set())), patch.object(
            live_transport, "provider_network", side_effect=nullcontext,
        ):
            result = await adapter.handle_async_request(request)
        await adapter.aclose()
        assert result.headers["x-ds-trace-id"] == "fixture-provider-trace"
        assert "set-cookie" not in result.headers
        stored = read_json(tmp_path / "wire_responses" / "01.json")
        assert stored["request_id"] is None
        assert stored["headers"]["x-ds-trace-id"] == "fixture-provider-trace"
        assert "set-cookie" not in stored["headers"]

    asyncio.run(record())
