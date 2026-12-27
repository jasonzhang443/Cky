"""How many everyday phrases run at once, without Claude. Run: python tests/phrases.py

LOCAL should run here. MODEL must not: they need judgement, and doing something literal would be wrong.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from cky import commands

APPS = {"chrome", "notepad", "spotify", "settings", "word", "google chrome", "slack"}
SCREEN = {"save", "file", "sign in", "inbox", "reply", "cancel", "next", "continue", "downloads", "send"}
LOCAL = """open chrome|can you open spotify please|open up slack|launch word|go ahead and open notepad|i want you to open settings
scroll down|scroll down a little|scroll down a bit more|scroll down three times|scroll up twice|scroll down a page|keep scrolling down
page down|scroll all the way down|scroll all the way up|go to the top of the page|scroll to the bottom of the page
click save|click on inbox|click the reply button|double click downloads|right click file|hit continue|press the save button|click next twice
new tab|open a new tab|close this tab|go to the next tab|switch to the next tab|go to tab 3|reopen the closed tab|new window|open a new window
go back|go back a page|refresh|refresh this page|zoom in|zoom in a bit
volume up|turn it up|turn the volume down|louder|quieter|turn it down a bit|mute it|mute the sound
pause|pause it|play the next song|skip this song|resume the music
copy that|paste it here|undo|undo that please|select all of it|save it now|save the file
press enter|press enter twice|hit escape|press control shift t|delete the last word|press tab three times
minimize this window|maximize the window|minimize the window|show me the desktop
go to youtube.com|open github.com|google best pizza in rome|search google for weather tomorrow|search youtube for lofi beats
find invoice on this page|switch to chrome|go back to slack|bring up spotify|switch to the word window|type hello there|type yes please|type thank you|new tab and go to youtube.com""".replace("\n", "|").split("|")
MODEL = """open the email from sam|scroll until you see the price|send it|delete that file|save this as budget|play some jazz
type up a summary|write an email to sam|search for flights to tokyo|what does this say|close everything|open my latest invoice
turn it into a table|turn down the invitation|go back to the email i was writing|find a cheaper one|find my keys|copy the address into the form
press the big red button|click the second one|scroll down and find the refund policy|pause the subscription|mute the group chat|zoom call with sam
new window seat please|undo the last three changes i made to the title|open a new account|refresh my memory about this|play the video about cats
search youtube for the video sam sent and share it|make it louder by editing the audio file|delete the last word document|back up my files
skip to the chorus|switch to the other account|go to the settings page of my router|bring up the topic with sam|go to tab manager|type a reply to anna|save the date in my calendar|select all of the unread emails""".replace("\n", "|").split("|")


def run(text):
    return commands.parse(text, lambda n: n.lower().strip() if n.lower().strip() in APPS else None,
                          lambda w: int(w.lower() in SCREEN))


if __name__ == "__main__":
    missed = [p for p in LOCAL if not run(p)]
    wrong = [(p, run(p)) for p in MODEL if run(p)]
    print(f"run at once: {len(LOCAL) - len(missed)} of {len(LOCAL)}. wrongly taken: {len(wrong)} of {len(MODEL)}")
    print("missed:", missed)
    print("wrong:", wrong)
    print("type yes please ->", run("type yes please"))
