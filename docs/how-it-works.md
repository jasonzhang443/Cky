# How it works

```
microphone -> voice.py -> session.py -> commands.py (simple commands) ----+
                              |                                           v
screen -----> eye.py          +------> brain.py (Claude) -> steps.py -> runner.py -> hands.py -> mouse and keyboard
                |                          ^                              |
                +---- text list of the screen ----------------------------+
```

- **Eyes** (`eye.py`): grabs about 30 frames a second, finds the lines of text that changed and reads only those, on your computer. On Windows and Mac it also asks the system for the names of buttons and fields (`windows_tree.py`, `mac_tree.py`). The result is a numbered list of items with their positions.
- **Ears** (`voice.py`): cuts the microphone's sound into phrases at short pauses and turns them into text with Whisper, on your computer.
- **Deciding** (`session.py`, `commands.py`): stop words come first, then answers to an approval. A simple command runs at once. It counts as simple only when the whole sentence is understood. The rest goes to Claude.
- **Claude** (`brain.py`): gets your words and the text list, never a picture. It has five tools: `act`, `look`, `draw`, `restyle` and `ask_approval`. One `act` can hold many steps, also for screens that have not opened yet, because a step that names words waits for them to appear.
- **Hands** (`runner.py`, `hands.py`): carries the steps out, waits until the screen is still, and reports what changed. A stop ends the work between two key presses.
- **Pointer** (`mac_pointer.py`, `windows_pointer.py`, `motion.py`, `pointer_art.py`): Cky's own pointer is a picture that lets clicks through. Presses on buttons, links and fields go straight to the app under it. For anything the app doesn't take that way, such as most drags, Cky moves the system pointer there for an instant and puts it back. `motion.py` bends the path and slows it down at the end, as a hand would. `linux_pointer.py` only draws the picture, for tests and videos.
- **Look** (`look.py`): understands requests such as "make your cursor a star" and works out readable colors. A change is applied to the running app at once and saved.
- **Teaching** (`taught.py`): your phrases and things to remember, in `taught.json`.
- **Account** (`account.py`): keeps the API key.
- **Add-on** (`addon.py`): passes requests to a Claude Code that you run yourself, in place of `brain.py`. See its [setup page](../addon/README.md).

## Why text and not pictures

One changed line is read in about 80 ms on a 4-core test machine, and a new window full of text in about 0.7 s. The list is small, so Claude can answer sooner than with a picture, and nothing visual leaves the computer. The price is that photos, drawings and icons without a name can't be understood.

The claim about answering sooner is our reasoning. We have not measured it.
