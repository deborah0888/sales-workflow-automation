import datetime
from zoneinfo import ZoneInfo

from app.config import settings


def compute_next_meeting_slot(
    now: datetime.datetime | None = None,
    days_out: int | None = None,
    hour: int | None = None,
    tz_name: str | None = None,
) -> datetime.datetime:
    """
    Compute the next sensible business-hours meeting slot.

    Replaces arbitrary fixed offsets like `now + timedelta(days=5, hours=3)`,
    which can land at any hour (including nights) and on weekends. Instead:

    1. Start from `now` (UTC, unless provided) and add `days_out` calendar days
       as a floor, so the lead has advance notice.
    2. Snap the time to a fixed local hour (`hour`) in `tz_name`, rather than
       whatever wall-clock time `now` happens to be.
    3. If the resulting day is a Saturday or Sunday, roll forward to the next
       Monday at the same hour.

    Args:
        now: Reference time (defaults to current UTC time). May be naive
             (assumed UTC) or timezone-aware.
        days_out: Minimum number of days from `now` before the slot. Defaults
                  to settings.MEETING_PROPOSAL_DAYS_OUT.
        hour: Local hour (0-23) to propose the meeting at. Defaults to
              settings.MEETING_PROPOSAL_HOUR.
        tz_name: IANA timezone name used to interpret `hour` and to determine
                 weekends. Defaults to settings.DEFAULT_MEETING_TIMEZONE.

    Returns:
        A timezone-aware datetime (UTC) for the proposed meeting start time.
    """
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    else:
        now = now.astimezone(datetime.timezone.utc)

    if days_out is None:
        days_out = settings.MEETING_PROPOSAL_DAYS_OUT
    if hour is None:
        hour = settings.MEETING_PROPOSAL_HOUR
    if tz_name is None:
        tz_name = settings.DEFAULT_MEETING_TIMEZONE

    tz = ZoneInfo(tz_name)

    # Work in local time so weekend/hour snapping matches what the lead sees.
    local_now = now.astimezone(tz)
    candidate_date = (local_now + datetime.timedelta(days=days_out)).date()
    candidate = datetime.datetime(
        candidate_date.year,
        candidate_date.month,
        candidate_date.day,
        hour,
        0,
        0,
        tzinfo=tz,
    )

    # Roll weekends forward to Monday at the same hour.
    # weekday(): Monday=0 ... Sunday=6
    if candidate.weekday() == 5:  # Saturday
        candidate += datetime.timedelta(days=2)
    elif candidate.weekday() == 6:  # Sunday
        candidate += datetime.timedelta(days=1)

    return candidate.astimezone(datetime.timezone.utc)
