import os
import datetime
import uuid
from pathlib import Path


def _escape_rfc5545_text(text: str) -> str:
    """
    Escape special characters in RFC5545 text fields.
    
    Per RFC5545 section 3.3.11, special characters in text must be escaped:
    - Backslash (\) → \\
    - Comma (,) → \,
    - Semicolon (;) → \;
    - Newline → \n
    
    Args:
        text: The text to escape
        
    Returns:
        Escaped text safe for use in ICS files
    """
    if text is None:
        return ""
    
    text = str(text)
    # Order matters: escape backslash first to avoid double-escaping
    text = text.replace("\\", "\\\\")
    text = text.replace(",", "\\,")
    text = text.replace(";", "\\;")
    text = text.replace("\n", "\\n")
    text = text.replace("\r", "\\r")
    
    return text


def create_calendar_invite(
    lead_name: str,
    lead_email: str,
    meeting_title: str,
    meeting_description: str,
    start_datetime: datetime.datetime,
    duration_minutes: int,
    workflow_id: str,
    lead_id: str,
) -> dict:
    """
    Generate a standards-compliant RFC5545 .ics calendar file.
    
    Uses UTC timestamps (DTSTART, DTEND, DTSTAMP) with timezone-aware datetimes
    for compatibility with Google Calendar, Outlook, and Apple Calendar.

    Args:
        lead_name: Full name of the lead
        lead_email: Email address of the lead
        meeting_title: Title of the meeting
        meeting_description: Description/body of the meeting
        start_datetime: Start time (datetime.datetime object, preferably UTC or timezone-aware)
        duration_minutes: Duration in minutes
        workflow_id: Workflow ID for tracking
        lead_id: Lead ID for tracking

    Returns:
        {
            "success": True,
            "ics_file": "...absolute file path...",
            "download_name": "...filename...",
            "start_time": "...",
            "end_time": "..."
        }
        or
        {
            "success": False,
            "error": "..."
        }
    """
    try:
        # Ensure start_datetime is timezone-aware or convert to UTC
        if start_datetime.tzinfo is None:
            # Assume UTC if naive
            start_datetime = start_datetime.replace(tzinfo=datetime.timezone.utc)
        else:
            # Convert to UTC if already timezone-aware
            start_datetime = start_datetime.astimezone(datetime.timezone.utc)

        # Calculate end time in UTC
        end_datetime = start_datetime + datetime.timedelta(minutes=duration_minutes)

        # Create generated_invites directory if it doesn't exist
        base_dir = os.path.dirname(os.path.abspath(__file__))
        invites_dir = os.path.join(base_dir, "..", "..", "generated_invites")
        invites_dir = os.path.abspath(invites_dir)
        Path(invites_dir).mkdir(parents=True, exist_ok=True)

        # Generate filename
        filename = f"meeting_{workflow_id}_{lead_id}.ics"
        file_path = os.path.join(invites_dir, filename)

        # Generate unique UID for the calendar event (RFC5545 requirement)
        # Format: unique_id@domain
        event_uid = f"{uuid.uuid4()}@sales-workflow-automation"

        # Format timestamps in RFC5545 format (UTC)
        # Format: YYYYMMDDTHHMMSSZ (Z indicates UTC)
        dtstamp = datetime.datetime.utcnow().strftime("%Y%m%dT%H%M%SZ")
        dtstart = start_datetime.strftime("%Y%m%dT%H%M%SZ")
        dtend = end_datetime.strftime("%Y%m%dT%H%M%SZ")

        # Escape RFC5545 special characters in text fields
        escaped_summary = _escape_rfc5545_text(meeting_title)
        escaped_description = _escape_rfc5545_text(meeting_description)
        escaped_lead_name = _escape_rfc5545_text(lead_name)

        # Build the ICS content
        ics_content = f"""BEGIN:VCALENDAR
VERSION:2.0
PRODID:-//Sales Workflow Automation//Calendar Invites//EN
CALSCALE:GREGORIAN
METHOD:PUBLISH
BEGIN:VEVENT
UID:{event_uid}
DTSTAMP:{dtstamp}
DTSTART:{dtstart}
DTEND:{dtend}
SUMMARY:{escaped_summary}
DESCRIPTION:{escaped_description}
ORGANIZER:CN=Sales Workflow;mailto:noreply@sales-workflow-automation.local
ATTENDEE;CN={escaped_lead_name};RSVP=TRUE:mailto:{lead_email}
STATUS:CONFIRMED
SEQUENCE:0
END:VEVENT
END:VCALENDAR"""

        # Write the ICS file
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(ics_content)

        return {
            "success": True,
            "ics_file": file_path,
            "download_name": filename,
            "start_time": start_datetime.strftime("%Y-%m-%d %H:%M:%S UTC"),
            "end_time": end_datetime.strftime("%Y-%m-%d %H:%M:%S UTC"),
        }

    except Exception as e:
        return {
            "success": False,
            "error": str(e),
        }
