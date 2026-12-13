import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from nonprofit_events.receipt_service import app, get_infrai


@pytest.mark.parametrize('event_type', [
    'account.created', 'account.updated', 'account.deleted',
    'account.absorbed', 'account.device_linked',
])
def test_registered_lifecycle_events_reach_queue(monkeypatch, event_type):
    monkeypatch.setenv('INFRAI_WEBHOOK_SECRET', 'test-secret')
    tasks = []

    class Publisher:
        def publish(self, task):
            tasks.append(task)
            return {'message_id': 'msg_test'}

    app.dependency_overrides[get_infrai] = Publisher
    try:
        body = json.dumps({'event_id': 'evt_test', 'event_type': event_type,
                           'data': {'account_id': 'acct_test'}}).encode()
        signature = hmac.new(b'test-secret', body, hashlib.sha256).hexdigest()
        with TestClient(app) as client:
            response = client.post('/platform-events', content=body,
                                   headers={'x-infrai-signature': signature})
        assert response.status_code == 202
        assert tasks == [{'event_id': 'evt_test', 'source_event': event_type,
                          'action': 'sync_account_lifecycle',
                          'data': {'account_id': 'acct_test'}}]
    finally:
        app.dependency_overrides.clear()


@pytest.mark.parametrize('body', [b'{', b'{"event_type":"unknown"}',
                                    b'{"event_type":"account.created"}'])
def test_invalid_signed_events_return_422_without_publishing(monkeypatch, body):
    monkeypatch.setenv('INFRAI_WEBHOOK_SECRET', 'test-secret')

    class Publisher:
        def publish(self, task):
            pytest.fail('invalid event was published')

    app.dependency_overrides[get_infrai] = Publisher
    try:
        signature = hmac.new(b'test-secret', body, hashlib.sha256).hexdigest()
        with TestClient(app) as client:
            response = client.post('/platform-events', content=body,
                                   headers={'x-infrai-signature': signature})
        assert response.status_code == 422
    finally:
        app.dependency_overrides.clear()
