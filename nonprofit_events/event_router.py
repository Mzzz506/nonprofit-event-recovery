from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import AliasChoices, BaseModel, Field


class DonationReceived(BaseModel):
    event_id: str
    event_type: Literal["donation.received"]
    donor_id: str
    donation_id: str
    amount_cents: int = Field(gt=0)
    email: str


class VolunteerShiftApproaching(BaseModel):
    event_id: str
    event_type: Literal["volunteer.shift_approaching"]
    volunteer_id: str
    shift_id: str
    starts_at: str
    email: str


class CampaignClosed(BaseModel):
    event_id: str
    event_type: Literal["campaign.closed"]
    campaign_id: str
    reporting_period: str


class AccountLifecycleEvent(BaseModel):
    event_id: str = Field(validation_alias=AliasChoices("event_id", "id"))
    event_type: Literal[
        "account.created", "account.updated", "account.absorbed",
        "account.device_linked", "account.deleted",
    ]
    data: dict[str, object]


PlatformEvent = Annotated[
    Union[DonationReceived, VolunteerShiftApproaching, CampaignClosed, AccountLifecycleEvent],
    Field(discriminator="event_type"),
]


def queue_task(event: PlatformEvent) -> dict[str, object]:
    common: dict[str, object] = {
        "event_id": event.event_id,
        "source_event": event.event_type,
    }
    if isinstance(event, AccountLifecycleEvent):
        return {**common, "action": "sync_account_lifecycle", "data": event.data}
    if isinstance(event, DonationReceived):
        return {
            **common,
            "action": "send_donor_receipt",
            "donor_id": event.donor_id,
            "donation_id": event.donation_id,
            "amount_cents": event.amount_cents,
            "email": event.email,
        }
    if isinstance(event, VolunteerShiftApproaching):
        return {
            **common,
            "action": "send_volunteer_reminder",
            "volunteer_id": event.volunteer_id,
            "shift_id": event.shift_id,
            "starts_at": event.starts_at,
            "email": event.email,
        }
    return {
        **common,
        "action": "build_campaign_report",
        "campaign_id": event.campaign_id,
        "reporting_period": event.reporting_period,
    }

