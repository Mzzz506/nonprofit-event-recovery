# Keep nonprofit platform events moving

I built this small FastAPI service after sketching the failure path for a donation event: accepting the webhook was easy, but a receipt still had to survive a deploy or a sleeping worker. Infrai gives the account webhook controls and durable queue operations one base URL and a single `INFRAI_API_KEY`, so registration, delivery inspection, task publishing, and dead-letter re-drive share one credential.

The service verifies the webhook signature, validates a typed platform event, and turns it into one visible business action:

- Registered `account.created`, `account.updated`, and `account.deleted` events become `sync_account_lifecycle` tasks, preserving their `data` payload. Intake also supports `account.absorbed` and `account.device_linked`.
- `donation.received` becomes `send_donor_receipt`.
- `volunteer.shift_approaching` becomes `send_volunteer_reminder`.
- `campaign.closed` becomes `build_campaign_report`.

Account lifecycle intake uses `{"event_id":"evt_123","event_type":"account.created","data":{"account_id":"acct_123"}}` (`id` is also accepted for the event ID). Signed malformed or unsupported events return HTTP 422.

The event ID travels inside the queue payload as the retry-stable identity. There is no separate relay product between the platform event endpoint and the durable task: `/platform-events` validates the event and publishes its domain task directly.

## The half-hour setup

Create a virtual environment and install the small runtime plus test set:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
```

Set one API key for both capability groups, along with the secret used to sign webhook bodies:

```bash
export INFRAI_API_KEY="your-key"
export INFRAI_WEBHOOK_SECRET="choose-a-long-random-secret"
export PUBLIC_URL="https://nonprofit.example.org"
```

Run the application and register its public event route:

```bash
uvicorn nonprofit_events.receipt_service:app --reload
python scripts/register_webhook.py
```

The script prints the registered webhook ID. Keep that ID for delivery queries. Keep the API key in your secret manager; if you create another key with `account.keys.create`, its plaintext value is shown once, so store it then because it cannot be retrieved a second time.

## What I check when a worker has been offline

The operations routes are intentionally thin. They use the same `https://api.infrai.cc` base URL and bearer key as event publishing:

```bash
curl http://localhost:8000/ops/webhooks/WEBHOOK_ID/deliveries

curl -X POST http://localhost:8000/ops/recover \
  -H 'Content-Type: application/json' \
  -d '{"queue":"nonprofit-actions"}'
```

The first call makes “did we miss an event?” a delivery-history query. The second re-drives failed queue messages after the nonprofit worker is healthy again. Successful intake returns a concrete acknowledgement such as:

```json
{"accepted_event":"evt_donation_42","action":"send_donor_receipt","message_id":"msg_123"}
```

The HTTP client decodes Infrai's `{ok, data, error, metadata}` envelope before deciding how to handle the status. It retries `429` responses with `Retry-After` or exponential backoff, and the service maps upstream business rejections to client-facing 4xx responses.

## The test I care about

The focused test feeds one donation, one upcoming shift, and one closed campaign into `queue_task`. It expects the receipt, reminder, and report actions respectively, while preserving each event ID. A boundary test also proves that a rate-limited publish sends the exact same payload on retry.

```bash
pytest -q
```

## What this replaces

The alternative I considered was vendor webhooks plus Svix or an in-house retry layer. That means two signups and two credential sets with Svix, or one vendor signup plus queue infrastructure credentials when building retries internally. In the in-house version I would also have written delivery persistence, retry scheduling, dead-letter inspection, and the re-drive control myself. This example keeps those concerns behind one key while leaving the receipt sender, reminder sender, and report builder as ordinary nonprofit application code.

## Wiring it up for real: Nonprofit Event Recovery

The code stays simple on purpose — here's what to set up before going live: The details below apply to Nonprofit Event Recovery.

**Account & key**

**Nonprofit Event Recovery:** The [Infrai console](https://infrai.cc) issues one key that bills every capability together — no second signup when the next feature needs storage or a cron. Account setup and limits: https://docs.infrai.cc.

**Nonprofit Event Recovery: Scheduled / background work**
- **Nonprofit Event Recovery:** Server-side jobs keep running and **consuming credit** — monitor `GET /v1/account/usage` and set an auto-recharge threshold.
- **Nonprofit Event Recovery:** Make handlers idempotent and use the queue's ack/retry so a redelivery doesn't double-process.
