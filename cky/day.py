"""The day at a glance: "What's on today?" tells the reminders and the to-do list that Cky keeps. Without Claude."""
import re
from datetime import datetime

from .snippets import _plain

ASK = re.compile(r"what(?:'s| is| do i have)(?: on| planned| up)(?: for)? today|what(?:'s| is) on my plate(?: today)?|what do i (?:have to|need to|still have to) do today"
                 r"|(?:give me |show me |tell me )?(?:an? |my |the )?(?:daily|day's|morning) (?:overview|briefing|summary)|(?:give me |show me )?an? overview of (?:my day|today)"
                 r"|(?:how does|what does) my day look(?: like)?(?: today)?|brief me", re.I)


def told(text: str, timers, lists, now=datetime.now) -> str | None:
    if not ASK.fullmatch(_plain(text)):
        return None
    today, to_come = now(), timers.today() if timers else []
    to_do = lists.all.get("to do", []) if lists else []
    parts = [f"It's {today:%A}, {today:%B} {today.day}."]
    parts.append("Reminders: " + "; ".join(to_come[:6]) + (f"; and {len(to_come) - 6} more" if len(to_come) > 6 else "") + "." if to_come else "No more reminders today.")
    parts.append("To do: " + ", ".join(to_do[:8]) + (f", and {len(to_do) - 8} more" if len(to_do) > 8 else "") + "." if to_do else "Your to-do list is empty.")
    return " ".join([*parts, "I don't know what is in your calendar."])
