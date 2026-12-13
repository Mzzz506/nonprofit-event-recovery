import json

import httpx

from nonprofit_events.infrai_client import InfraiClient


def test_publish_retries_rate_limit_without_changing_payload() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        if len(requests) == 1:
            return httpx.Response(
                429,
                headers={"Retry-After": "0"},
                json={"ok": False, "data": None, "error": {"code": "busy"}, "metadata": {}},
            )
        return httpx.Response(
            200,
            json={"ok": True, "data": {"message_id": "msg_123"}, "error": None, "metadata": {}},
        )

    client = InfraiClient("test-key", transport=httpx.MockTransport(handler), sleep=lambda _: None)
    result = client.publish({"event_id": "evt_1", "action": "send_donor_receipt"})

    assert result == {"message_id": "msg_123"}
    assert len(requests) == 2
    assert requests[0].content == requests[1].content
    assert requests[0].headers["Authorization"] == "Bearer test-key"
    assert json.loads(requests[0].content) == {
        "queue": "nonprofit-actions",
        "payload": {"event_id": "evt_1", "action": "send_donor_receipt"},
    }


def test_queue_requests_include_required_queue() -> None:
    requests: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        return httpx.Response(200, json={"ok": True, "data": {}})

    client = InfraiClient("test-key", transport=httpx.MockTransport(handler))
    try:
        client.publish({"event_id": "evt_2"}, queue="custom-actions")
        client.redrive("custom-actions")
    finally:
        client.close()

    assert json.loads(requests[0].content) == {
        "queue": "custom-actions", "payload": {"event_id": "evt_2"}
    }
    assert requests[1].url.path == "/v1/queue/dlq/redrive/custom-actions"
    assert json.loads(requests[1].content) == {"queue": "custom-actions"}
