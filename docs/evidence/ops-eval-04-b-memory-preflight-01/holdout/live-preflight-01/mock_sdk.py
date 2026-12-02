"""Deterministic transport fixtures used for execution wiring only."""
from hashlib import sha256
import json

import httpx

READ_REASON = {"reason": "Verify the currently bound record"}
PATHS = {
    "HO01": [("get_callback_transport_history", READ_REASON), ("get_receiver_processing", READ_REASON),
             ("get_callback_delivery", READ_REASON)],
    "HO03": [("get_callback_transport_history", {**READ_REASON, "event_id": "not-an-authorized-event"}),
             ("get_receiver_processing", READ_REASON)],
    "HO05": [("list_scoped_protocol_documents", {}),
             ("compare_scoped_protocols", {"base_document_id": "ho05-receiver-v1", "target_document_id": "ho05-receiver-v2"}),
             ("read_scoped_protocol_excerpt", {"document_id": "ho05-receiver-v2", "version": "2.0.0",
                                               "query": "Receiver header"})],
    "HO10": [("list_scoped_protocol_documents", {})],
}


def answer(case, request):
    body = json.loads(request.content)
    step = sum(m["role"] == "tool" for m in body["messages"])
    path = PATHS.get(case, ())
    message = {"role": "assistant", "content": "Synthetic technical acknowledgement."}
    finish = "stop"
    if step < len(path):
        name, arguments = path[step]
        message = {"role": "assistant", "content": None, "tool_calls": [
            {"id": f"call_{case}_{step}", "type": "function",
             "function": {"name": name, "arguments": json.dumps(arguments)}}]}
        finish = "tool_calls"
    request_hash = sha256(request.content).hexdigest()[:20]
    return httpx.Response(200, request=request, headers={"x-ds-trace-id": f"mock-{case}-{request_hash}"}, json={
        "id": f"mock-{case}-{request_hash}", "object": "chat.completion", "created": 1, "model": "deepseek-flash",
        "choices": [{"index": 0, "finish_reason": finish, "message": message}],
        "usage": {"prompt_tokens": 600, "completion_tokens": 40, "total_tokens": 640,
                  "prompt_cache_hit_tokens": 0, "prompt_cache_miss_tokens": 600},
    })
