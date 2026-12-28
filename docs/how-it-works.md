# How it works

```mermaid
flowchart LR
    mic([Your voice]) --> ears["Speech to text<br>on your computer"]
    screen([Your screen]) --> eyes["Screen reader<br>on your computer"]
    ears --> choose{"Simple<br>command?"}
    choose -- yes --> hands["Pointer and keyboard"]
    choose -- no --> claude["Claude"]
    eyes -- "text list, and pictures<br>of what words can't describe" --> claude
    claude -- "steps" --> hands
    hands -- "what changed" --> claude
```

1. **It listens.** Whisper turns each phrase into text on your computer.
2. **It reads the screen.** Cky looks at the live screen up to 30 times a second, but reads only the lines that changed. The result is a list such as "button Save, here". On Mac and Windows it also asks the system for the names of buttons and fields.
3. **It decides.** "Stop" always comes first. If the whole sentence is a simple command, it runs at once, without AI. Everything else goes to Claude, with the text list. Photos, charts, drawings, video and things that move go along as small pictures, if you allow it.
4. **It acts.** Cky's pointer moves in a slight curve, as a hand would, while yours is meant to stay free. Where an app only answers to the real pointer, Cky borrows it for an instant and puts it back.
5. **It checks.** Cky waits until the screen is still, and tells Claude what changed, so that Claude can go on or say it's done.

## Part by part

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
- **Claude** (`brain.py`): gets your words, the text list and, if you allow it, pictures of what words can't describe. It has six tools: `act`, `look`, `see`, `draw`, `restyle` and `ask_approval`. One `act` can hold many steps, also for screens that have not opened yet, because a step that names words waits for them to appear.
- **Setup** (`guard.py`, `guide.py`, `permissions.py`): nothing is heard, sent or done until the system allows what Cky needs and the stop keys work. The guide shows what is missing and opens the right page. You allow it yourself.
- **Sight** (`sight.py`): while a request runs, keeps the last 3 seconds of frames in memory and finds the parts that are not text, controls or plain background. Claude gets a part when it is new or has changed, with the request and after each act. Something that moves goes as 3 frames with their times. With `see`, Claude can ask for any part, or watch for up to 10 seconds and get up to 8 frames. Places for passwords and card numbers are grayed out, going by labels and field types, and only frames whose text has been read are used. The eye on the bar shows for as long as pictures can go out. The add-on doesn't get `see`, because a person's own Claude Code would save the pictures. When it waits for a change in something that always moves, such as a video, another scene counts as one: each small frame is compared with the one before, with the camera's movement taken out. What changed while Claude was thinking counts too.
- **Hands** (`runner.py`, `hands.py`): carries the steps out, waits until the screen is still, and reports what changed. A stop ends the work between two key presses.
- **Pointer** (`mac_pointer.py`, `windows_pointer.py`, `motion.py`, `pointer_art.py`): Cky's own pointer is a picture that lets clicks through. Presses on buttons, links and fields go straight to the app under it. For anything the app doesn't take that way, such as most drags, Cky moves the system pointer there for an instant and puts it back. `motion.py` bends the path and slows it down at the end, as a hand would. `linux_pointer.py` only draws the picture, for tests and videos.
- **Look** (`look.py`): understands requests such as "make your cursor a star" and works out readable colors. A change is applied to the running app at once and saved.
- **Dictation** (`dictation.py`): types each phrase in turn, without Claude. The recognizer gets the words before as a hint.
- **Teaching** (`taught.py`): your phrases and things to remember, in `taught.json`.
- **Account** (`account.py`): keeps the API key.
- **Add-on** (`addon.py`): passes requests to a Claude Code that you run yourself, in place of `brain.py`. See its [setup page](../addon/README.md).

## Why text first

One changed line is read in about 80 ms on a 4-core test machine, and a new window full of text in about 0.7 s. The list is small, so Claude should be able to answer sooner than with pictures of the whole screen. Pictures only fill the gaps: photos, charts, drawings and movement. With a stand-in for Claude, a change on the screen reached it as a picture in about 0.13 s.

The claim about answering sooner is our reasoning. We have not measured it.
