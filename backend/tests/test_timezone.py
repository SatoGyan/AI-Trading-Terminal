from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


def test_iana_india_timezone_is_available():
    india = ZoneInfo("Asia/Kolkata")
    local_time = datetime(2026, 12, 31, 12, 0, tzinfo=india)
    assert local_time.utcoffset() == timedelta(hours=5, minutes=30)
