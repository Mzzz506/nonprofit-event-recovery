from __future__ import annotations

import hashlib
import hmac
import os
from contextlib import asynccontextmanager
from typing import Annotated, Any, Literal

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import AnyHttpUrl, BaseModel, Field, TypeAdapter, ValidationError

from .event_router import PlatformEvent, queue_task
from .infrai_client import InfraiClient, InfraiError


class WebhookSetup(BaseModel):
    public_url: AnyHttpUrl
    events: list[Literal[
        "account.created", "account.updated", "account.absorbed", "account.device_linked",
        "account.deleted", "topup.succeeded", "topup.failed", "topup.review_started",
        "autorecharge.charged", "autorecharge.failed", "subscription.activated",
        "subscription.renewed", "subscription.cancelled", "kyc.status_changed",
        "tier.upgraded", "tier.downgraded", "wallet.low_balance", "wallet.expiring_soon",
        "wallet.expired", "email.queued", "email.sent", "email.delivered", "email.opened",
        "email.clicked", "email.bounced", "email.complained", "email.deferred",
        "email.cancelled", "email.unsubscribed", "email.auto_suppressed", "sms.queued",
        "sms.sent", "sms.delivered", "sms.failed", "sms.inbound", "image.job.completed",
        "image.job.failed", "video.job.completed", "video.job.failed", "ai.batch.completed",
        "ai.batch.failed", "captcha.verified", "captcha.failed", "realtime.channel.occupied",
        "realtime.channel.vacated", "realtime.member.added", "realtime.member.removed",
        "cron.executed", "cron.failed", "cron.missed", "queue.dlq",
        "observability.alert.fired", "error.captured", "error.rate_anomaly",
        "system.vendor.down", "system.maintenance.scheduled",
    ]] = Field(min_length=1)
    description: str = "nonprofit event intake"


class RecoveryRequest(BaseModel):
    queue: str = Field(min_length=1)


def get_infrai() -> InfraiClient:
    api_key = os.environ.get("INFRAI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=503, detail="INFRAI_API_KEY is required")
    return InfraiClient(api_key)


def verify_signature(body: bytes, signature: str, secret: str) -> bool:
    expected = hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()
    supplied = signature.removeprefix("sha256=")
    return hmac.compare_digest(expected, supplied)


@asynccontextmanager
async def lifespan(_: FastAPI):
    yield


app = FastAPI(title="Nonprofit event intake", lifespan=lifespan)
event_adapter = TypeAdapter(PlatformEvent)


@app.exception_handler(InfraiError)
async def infrai_error_handler(_: Request, exc: InfraiError) -> JSONResponse:
    client_status = exc.status_code if 400 <= exc.status_code < 500 else 502
    return JSONResponse(status_code=client_status, content={"error": exc.code, "detail": exc.detail})


@app.post("/platform-events", status_code=202)
async def receive_event(
    request: Request,
    x_infrai_signature: Annotated[str, Header()],
    infrai: Annotated[InfraiClient, Depends(get_infrai)],
) -> dict[str, Any]:
    body = await request.body()
    secret = os.environ.get("INFRAI_WEBHOOK_SECRET")
    if not secret:
        raise HTTPException(status_code=503, detail="INFRAI_WEBHOOK_SECRET is required")
    if not verify_signature(body, x_infrai_signature, secret):
        raise HTTPException(status_code=401, detail="Invalid webhook signature")

    try:
        event = event_adapter.validate_json(body)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors(include_context=False, include_input=False)) from exc
    task = queue_task(event)
    published = infrai.publish(task)
    return {"accepted_event": event.event_id, "action": task["action"], "message_id": published["message_id"]}


@app.post("/ops/webhooks")
def register_webhook(
    setup: WebhookSetup,
    infrai: Annotated[InfraiClient, Depends(get_infrai)],
) -> dict[str, Any]:
    secret = os.environ.get("INFRAI_WEBHOOK_SECRET")
    if not secret:
        raise HTTPException(status_code=503, detail="INFRAI_WEBHOOK_SECRET is required")
    return infrai.register_webhook(
        {
            "url": str(setup.public_url).rstrip("/") + "/platform-events",
            "events": setup.events,
            "description": setup.description,
            "secret": secret,
        }
    )


@app.get("/ops/webhooks/{webhook_id}/deliveries")
def inspect_deliveries(
    webhook_id: str,
    infrai: Annotated[InfraiClient, Depends(get_infrai)],
) -> dict[str, Any]:
    return infrai.webhook_deliveries(webhook_id)


@app.post("/ops/recover")
def recover_failed_tasks(
    recovery: RecoveryRequest,
    infrai: Annotated[InfraiClient, Depends(get_infrai)],
) -> dict[str, Any]:
    return infrai.redrive(recovery.queue)
