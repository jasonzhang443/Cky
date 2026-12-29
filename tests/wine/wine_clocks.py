"""The time in other places, with the time zones as Qt finds them on Windows."""
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[2]))
from PySide6.QtCore import QTimeZone  # noqa: E402

from cky.clocks import _MORE, said, zone  # noqa: E402

now = datetime.now()
print("zones", len(QTimeZone.availableTimeZoneIds()), "not known:", [z for z in _MORE if not QTimeZone(z.encode()).isValid() and not zone(_MORE[z].split("|")[0])])
print("no zone:", [p for p in "tokyo,london,new york,sydney,kyiv,lisbon,denver,los angeles,chicago,singapore,hong kong,helsinki,seoul".split(",") if not zone(p)])
for ask in ("what time is it in tokyo", "time in mumbai", "time in buenos aires", "time in saigon", "what time is it in new york", "what's 3 pm london time in sydney", "time difference between paris and la"):
    print(said(ask, now))
