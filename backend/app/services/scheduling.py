import datetime
from zoneinfo import ZoneInfo

from app.config import settings


def compute_next_meeting_slot(
    now: datetime.datetime | None = None,
    days_out: int = 2,
    hour: int = 10,
    tz_name: str | None = None,
) -> datetime.datetime:
    """
    Compute the next sensible business-hours meeting slot instead of a
    fixed offset that can land at any hour (including nights) and on
    weekends.

    1. Adds `days_out` calendar days to `now` as a floor.
    2. Snaps the time to a fixed local `hour` in `tz_name`.
    3. Rolls Saturday/Sunday forward to the next Monday at the same hour.

    Returns a timezone-aware UTC datetime.
    """
    if now is None:
        now = datetime.datetime.now(datetime.timezone.utc)
    elif now.tzinfo is None:
        now = now.replace(tzinfo=datetime.timezone.utc)
    else:
        now = now.astimezone(datetime.timezone.utc)

    tz_name = tz_name or getattr(settings, "DEFAULT_MEETING_TIMEZONE", "UTC")
    tz = ZoneInfo(tz_name)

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

    if candidate.weekday() == 5:  # Saturday
        candidate += datetime.timedelta(days=2)
    elif candidate.weekday() == 6:  # Sunday
        candidate += datetime.timedelta(days=1)

    return candidate.astimezone(datetime.timezone.utc)