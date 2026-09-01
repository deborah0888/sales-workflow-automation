"""
Shared Resend email helpers.

Note on the sandbox recipient constraint: this project sends from Resend's
shared `onboarding@resend.dev` domain (see app/agents/action.py), which
Resend restricts to only deliver to the account's own verified test
address (settings.TEST_RECIPIENT_EMAIL), regardless of the lead's real
email. This mirrors that same constraint so meeting-invite emails behave
consistently with the rest of the app's "controlled" send mode. Once a
verified sending domain is configured, `send_meeting_invite_email` can be
updated to deliver to `lead_email` directly.
"""

from __future__ import annotations

import resend

from app.config import settings

RESEND_FROM_ADDRESS = "Sales Workflow <onboarding@resend.dev>"


def configure_resend() -> None:
    """Configure the Resend SDK using application settings."""
    api_key = settings.RESEND_API_KEY
    if not api_key:
        raise ValueError("RESEND_API_KEY is not configured.")
    resend.api_key = api_key


def send_meeting_invite_email(
    lead_name: str,
    lead_email: str,
    meeting_title: str,
    start_time_display: str,
    ics_file_path: str,
    ics_filename: str,
) -> tuple[bool, str | None, str | None]:
    """
    Email the approved meeting's .ics calendar invite to the lead as an
    attachment.

    Args:
        lead_name: Full name of the lead (used in the email body).
        lead_email: The lead's real email address (recorded for logging;
            see module note above re: sandbox delivery constraint).
        meeting_title: Meeting title, reused as the email subject context.
        start_time_display: Human-readable start time for the email body.
        ics_file_path: Absolute path to the generated .ics file on disk.
        ics_filename: Filename to present the attachment as.

    Returns:
        (success, provider_email_id, error_message)
    """
    try:
        configure_resend()
        recipient = settings.TEST_RECIPIENT_EMAIL
        if not recipient:
            return False, None, "TEST_RECIPIENT_EMAIL is not configured."

        with open(ics_file_path, "rb") as f:
            ics_bytes = f.read()

        body = (
            f"Hi {lead_name},\n\n"
            f"Your meeting \"{meeting_title}\" has been confirmed for {start_time_display}.\n"
            f"The calendar invite is attached (.ics) — add it to your calendar to get a reminder.\n\n"
            f"Looking forward to speaking with you.\n\n"
            f"(Intended recipient: {lead_email}; delivered to the sandbox test "
            f"address per Resend's onboarding domain restrictions.)"
        )

        response = resend.Emails.send({
            "from": RESEND_FROM_ADDRESS,
            "to": [recipient],
            "subject": f"Meeting Confirmed: {meeting_title}",
            "text": body,
            "attachments": [
                {
                    "filename": ics_filename,
                    "content": list(ics_bytes),
                    "content_type": "text/calendar",
                }
            ],
        })

        provider_email_id = response.get("id")
        if not provider_email_id:
            return False, None, "Resend returned no email ID."

        return True, str(provider_email_id), None
    except Exception as error:
        return False, None, str(error)
