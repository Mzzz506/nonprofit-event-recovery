from nonprofit_events.event_router import (
    CampaignClosed,
    DonationReceived,
    VolunteerShiftApproaching,
    queue_task,
)


def test_each_platform_event_becomes_the_expected_nonprofit_task() -> None:
    cases = [
        (
            DonationReceived(
                event_id="evt_donation_42",
                event_type="donation.received",
                donor_id="donor_7",
                donation_id="gift_42",
                amount_cents=5000,
                email="ana@example.org",
            ),
            "send_donor_receipt",
        ),
        (
            VolunteerShiftApproaching(
                event_id="evt_shift_9",
                event_type="volunteer.shift_approaching",
                volunteer_id="vol_3",
                shift_id="shift_9",
                starts_at="2026-10-02T09:00:00Z",
                email="lee@example.org",
            ),
            "send_volunteer_reminder",
        ),
        (
            CampaignClosed(
                event_id="evt_campaign_8",
                event_type="campaign.closed",
                campaign_id="campaign_8",
                reporting_period="2026-Q3",
            ),
            "build_campaign_report",
        ),
    ]

    for event, expected_action in cases:
        task = queue_task(event)
        assert task["action"] == expected_action
        assert task["event_id"] == event.event_id

