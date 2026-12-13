from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Any, Callable

import httpx


BASE_URL = "https://api.infrai.cc"


@dataclass
class InfraiError(Exception):
    code: str
    detail: dict[str, Any]
    status_code: int

    def __str__(self) -> str:
        return f"{self.code}: {self.detail.get('message', 'Infrai request rejected')}"


class InfraiClient:
    def __init__(
        self,
        api_key: str,
        *,
        base_url: str = BASE_URL,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._sleep = sleep
        self._http = httpx.Client(
            base_url=base_url,
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=10.0,
            transport=transport,
        )

    def close(self) -> None:
        self._http.close()

    def _request(
        self,
        method: str,
        path: str,
        *,
        json: dict[str, Any] | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        for attempt in range(4):
            response = self._http.request(method=method, url=path, json=json, params=params)
            try:
                envelope = response.json()
            except ValueError:
                response.raise_for_status()
                raise RuntimeError("Infrai returned a non-JSON response")

            if response.status_code == 429 and attempt < 3:
                retry_after = response.headers.get("Retry-After")
                delay = float(retry_after) if retry_after else 0.5 * (2**attempt)
                self._sleep(delay)
                continue

            if not envelope.get("ok"):
                error = envelope.get("error") or {}
                raise InfraiError(
                    code=str(error.get("code", "request_rejected")),
                    detail=error,
                    status_code=response.status_code,
                )
            if response.status_code >= 500:
                response.raise_for_status()
            return dict(envelope.get("data") or {})
        raise RuntimeError("Retry loop exhausted")

    # These methods keep the public call sites close to the capability names.
    def register_webhook(self, body: dict[str, Any]) -> dict[str, Any]:
        return self._request("POST", "/v1/account/webhooks/register", json=body)

    def webhook_deliveries(self, webhook_id: str) -> dict[str, Any]:
        return self._request("GET", f"/v1/account/webhooks/deliveries/{webhook_id}")

    def publish(self, payload: dict[str, Any], *, queue: str = "nonprofit-actions") -> dict[str, Any]:
        return self._request("POST", "/v1/queue/publish", json={"queue": queue, "payload": payload})

    def redrive(self, queue: str) -> dict[str, Any]:
        return self._request("POST", f"/v1/queue/dlq/redrive/{queue}", json={"queue": queue})
