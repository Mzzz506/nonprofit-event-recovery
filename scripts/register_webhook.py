import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from nonprofit_events.infrai_client import InfraiClient


def main() -> None:
    api_key = os.environ.get("INFRAI_API_KEY")
    secret = os.environ.get("INFRAI_WEBHOOK_SECRET")
    public_url = os.environ.get("PUBLIC_URL")
    if not api_key or not secret or not public_url:
        raise SystemExit("Set INFRAI_API_KEY, INFRAI_WEBHOOK_SECRET, and PUBLIC_URL")

    infrai = InfraiClient(api_key)
    try:
        result = infrai.register_webhook(
            {
                "url": public_url.rstrip("/") + "/platform-events",
                "events": [
                    "account.created",
                    "account.updated",
                    "account.deleted",
                ],
                "description": "account lifecycle notifications",
                "secret": secret,
            }
        )
    finally:
        infrai.close()
    print(f"registered webhook {result['id']}")


if __name__ == "__main__":
    main()
