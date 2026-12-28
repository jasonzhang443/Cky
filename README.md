# Cky

Control your computer by talking to it. Cky reads your screen as it changes, understands what you say, and clicks, types and scrolls for you with a pointer of its own.

![Voice commands turn Cky's orange and purple dot into a star, recolor it and reset it](docs/media/cursor.gif)

Powered by Claude. Cky is an independent project. It is not made, endorsed or supported by Anthropic.

> **Early version.** See [what has been tested](#what-has-been-tested) before you rely on it.

**On this page:** [See it work](#see-it-work) · [Start it](#start-it) · [Tutorial](#tutorial) · [Connect Claude](#connect-claude) · [How it works](#how-it-works) · [Privacy](#privacy) · [Limits](#limits) · [Settings](#settings)

## See it work

These are real recordings of version 0.4.0, not sped up and with nothing cut out, only labeled and made smaller. The one at the top also shows just the upper part of the screen. A synthetic voice speaks each command, and Cky hears it, reads the screen and acts by itself. Click a title for the video with sound.

**[Search a page and press a button](docs/media/browser.mp4)**

![Voice commands scroll a web page, search it and reserve a spot, and Cky's dot moves to what it clicks](docs/media/browser.gif)

**[Write and edit a document](docs/media/writer.mp4)**

![Voice commands type two lines in a document, make them bold, undo that and delete a word](docs/media/writer.gif)

**[Change the pointer](docs/media/cursor.mp4)** (the recording at the top)

**[Change the bar](docs/media/look.mp4)**

![Voice commands make the bar bigger, dark, almost see-through and solid again](docs/media/look.gif)

<details>
<summary>How these were filmed</summary>

On a virtual Linux desktop, with a web page made for filming. The orange and purple dot is Cky's own pointer, drawn by the same code as on Mac and Windows. On Linux it is switched on only for filming, and each click borrows the system pointer (the small black arrow) for an instant. All the commands shown run without Claude. The Claude part, a real Mac and a real Windows PC have not been filmed yet. Takes in which a command was misheard were filmed again. You can film them yourself with [demo/record.py](demo/record.py).
</details>

## Start it

You need Windows 10 or 11 (64-bit), or a Mac with Apple silicon and macOS 14 or later.

1. On this page, choose **Code > Download ZIP** and unzip it.
2. Start it:
   - **Windows:** double-click `Start Cky.bat`. If Windows shows a blue warning, choose More info, then Run anyway.
   - **Mac:** open Terminal, type `bash ` (with a space), drag `Start Cky.command` into the window and press Return.
3. **Mac only:** give Cky [the permissions it needs](#permissions-on-a-mac), then start it again.

   **Don't use the microphone while the bar asks for a permission.** Until all of them are on, Cky can still act on your Mac, but the keys that stop it may not work. A fix is on its way.

The first start installs [uv](https://docs.astral.sh/uv/) if you don't have it, then downloads Python, the app's parts and a speech model. That takes a few minutes.

### Permissions on a Mac

Cky needs three permissions, all in **System Settings > Privacy & Security**:

1. **Microphone,** to hear you.
2. **Screen Recording,** to read your screen.
3. **Permission to control other apps,** to click, to type and to notice the keys that stop it. Its place depends on your macOS version, as shown below.

**Which app gets them?** When you start Cky from its source, macOS asks for **Terminal**, not for Cky. Then every command and script that you run in Terminal gets the same access. If you don't want that, wait for the Cky app, which is being tested now. With the app, give the access to Cky and not to Terminal.

**macOS 27.3 or later.** The Accessibility page now lists only apps that Apple has approved as assistive technology, and Cky isn't one. Use the new page instead. If you allowed the app before you updated to 27.3, Apple says that it stays allowed.

1. Open **System & App Protection Override**, click **+** and choose the app.
2. Click **Bypass System Protections** and confirm each action that macOS lists. The button may have a slightly different name on your Mac.
3. Click **Allow System & App Protection Override**, enter your password and click **Modify Settings**.
4. Quit Cky and start it again.

> **This lets the app read and control everything on your Mac,** including your files, your messages and the websites where you are signed in. macOS doesn't limit it to what Cky needs. Allow it only if you trust Cky and accept that risk.

macOS also offers **Choose Apps**, which limits the access to apps that you pick. Cky hasn't been tested that way, and the keys that stop it may not work, so don't rely on it yet.

**macOS 27.0 to 27.2.** Turn the app on under **Device Control and Data Access**. We haven't tried these versions.

**macOS 14 to 26.** Turn the app on under **Accessibility**.

To take the access back on 27.3, select the app on the same page and click **−**. Apple explains these permissions [on its support page](https://support.apple.com/149699).

## Tutorial

Steps 1 to 5 work without Claude and without an account.

### 1. Say hello

Press **Ctrl + Alt + Space** (Control + Option + Space on a Mac). The bar appears and says "Listening". Say:

> "What can you do?"

The bar shows what it heard and a few examples. Press the same keys again to stop listening. If you'd rather not speak, type in the bar.

### 2. Give it something to do

Open a web page and try these one at a time:

| Say | What happens |
| --- | --- |
| "Scroll down" | The page scrolls. |
| "Click Contact" | Cky's dot glides to the word Contact and clicks it. Use any word you can see. |
| "Go back" | The browser goes back. |
| "Open Notepad" or "Open Notes" | The app opens. |
| "Type hello from Cky" | It types into the front window. |
| "Press Control B" (Command B on a Mac) | It presses the keys. |
| "Start dictating" | It types everything you say, with "new line", "new paragraph" and "scratch that", until you say "stop dictating". "New line" can still send in some places, such as a search box or form on a web page on Windows. Slack, Discord and Messages are untested, so try it there first with something harmless. Your next request to Claude comes with what you dictated, so "make that friendlier" works. |
| "Undo that" | It takes back the last thing Cky did, for up to two minutes. |
| "Again" | It repeats the last command. |

### 3. Stop it

Learn this before you hand it bigger tasks. Any of these stops Cky at once:

- Press **Escape twice**. On a Mac this needs [the permissions](#permissions-on-a-mac) first.
- Say **"stop"**.
- Press **Stop** in the bar.

If you type in another app while Cky works, it pauses. Say "continue" when it may carry on.

### 4. Make the pointer yours

Cky's pointer is a flat orange dot with a purple edge. Ask for another one and it changes while you watch:

![Twelve pointers: dot, arrow, ring, diamond, star, heart, striped triangle, blue drop, feathered arrow, checked circle, sparkly heart and wavy green star](docs/media/pointers.png)

| To change | Say something like |
| --- | --- |
| Shape | "Make your cursor a star", or an arrow, a ring, a diamond, a heart, a triangle, a drop |
| Color | "Make your cursor blue with pink highlights" |
| Texture | "Give your cursor stripes", or dots, sparkles, waves, checks, grain, feathers |
| Outline | "Give your cursor a white outline" |
| Size | "Make your cursor bigger" |
| Click effect | "Change your click effect to sparks" |
| Back to the dot | "Make your cursor normal" |

Prefer clicking? Say "open your settings" and choose [Pointer](#settings).

"**Your** cursor" is Cky's. "**My** cursor" is yours, and Cky never changes how that looks.

The bar changes the same way:

- "Make yourself bigger", "Cky, dark mode", "make your highlights green"
- "Make yourself 90% transparent". Only the background fades, down to 7%. Text and buttons stay solid, and a question that needs your OK always gets a solid background.
- "Make yourself compact", "move yourself to the bottom left", or drag the bar anywhere, on any screen.
- "Change your text to What next?"

After a change you can just say "bigger", "undo that" or "make yourself normal". Everything stays that way after a restart. Stop, Approve and Don't do it always keep their words and stay on screen.

### 5. Teach it

> "When I say good morning, open Slack and open Chrome."

From then on, "good morning" does that. You can also tell it things to remember, which Claude gets with your requests:

> "Remember that my manager is Priya."

Ask "what have you learned?" to see the list, and say "forget good morning" or "forget everything I taught you" to remove things. This is kept on your computer. Cky won't keep anything that looks like a password or card number, and a taught phrase can't replace "stop" or "approve".

### 6. Hand it a whole task

Connect Claude first ([how](#connect-claude)). Then say what you want instead of each step:

> "Find the cheapest flight to Tokyo in May."

The first time there is something that words can't describe, Cky asks whether Claude may see parts of your screen as pictures ([what that means](#privacy)). It works either way.

Cky works through the screens and tells you when it's done. Keep talking to add to the request or correct it, or say "undo that" afterwards to have Claude reverse it. Looser wishes about its look, such as "look like a sunset", go to Claude too.

When Claude wants to send, buy, permanently delete or install something, it is told to ask you first. The bar shows the question. Say "approve" or "no", or press a button. Key combinations that can send or permanently delete are also blocked in code until you approve.

## Connect Claude

You need this only for whole tasks. There are two ways:

**With an API key.** Press **Connect Claude** and paste your own [Anthropic API key](https://platform.claude.com/settings/keys). **Anthropic bills API use to you, per use.** Each request includes a text list of your screen, and pictures if you allow them, so long tasks cost more. In our test, a page with a photo, a chart and a drawing added about 560 tokens, and a picture of the whole display adds up to about 1,700. The key is kept in the Mac's keychain, or encrypted for your account on Windows. Not tested with a real key yet.

**With your own Claude Code (experimental).** If you already use Claude Code, an add-on lets it do the thinking, so you don't need an API key. Not tested yet with a real Claude account, or on a real Mac or Windows PC. [Set up the add-on](addon/README.md)

Cky runs Claude Code, through Anthropic's Agent SDK, to talk to Claude.

## How it works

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

[More about each part](docs/how-it-works.md)

## Privacy

- The text on the display that has your front window is sent to Claude with each request that goes to Claude. Close anything private first.
- **Pictures go to Claude only if you say yes.** Cky asks once, before the first one. Then, while Claude works on a request, it gets pictures of the photos, charts, drawings, video and moving things on that display when they are new or change. It can also ask for any other part, or the whole display, and watch for up to 10 seconds. Outside a request, nothing is sent.
- A small eye stands on the bar for as long as Claude can get pictures. Click it to turn them off.
- On Mac and Windows, a thin frame that says "Claude sees this" shows for a moment around each part that is sent.
- **To turn pictures off,** say "stop looking at my screen", or use the switch under Claude in the settings. Claude then gets text only.
- **Password and card fields are blanked out in pictures, but this can miss some.** Cky finds them by their labels and by the type of field, so one without a clear label can be sent. One that can be read on the screen is also taken out of the text, by the same labels and with the same limits. Keep passwords, codes and card numbers off the screen while Claude works. Cky's own bar is blanked out too.
- Sound never leaves your computer.
- Cky saves no pictures and no conversations. It keeps a log of how long things took, and what you taught it. Anthropic handles what is sent to Claude under [its own terms](https://code.claude.com/docs/en/data-usage).
- **If you used a version before 0.6.0:** Claude Code, which Cky uses to reach Claude, kept a record of each conversation on your computer, with the text that was on the screen. No new ones are made. To remove the old ones, close Cky and delete the folder `claude/projects` inside [Cky's settings folder](#settings).
- With the [Claude Code add-on](addon/README.md), Claude gets no pictures, and the window that Cky opens keeps no records of the conversations. Versions before 0.6.2 could keep them, and [the add-on's page](addon/README.md) says where they are.

## Limits

- Simple commands work by words, so they can't find a photo, a drawing or an icon without a name. Claude can look at those if you allow pictures. It gets single frames, not smooth video, so it can miss fast movement.
- It watches one display at a time, the one with the front window.
- Speech is made for English. You can choose one of 14 other languages in the settings, but that has not been tested with real speech, and there only "stop" is understood without Claude.
- It does mishear. With synthetic voices, 5 of 20 short commands had a wrong word in one test.
- An AI that works your computer can make mistakes, and text on a web page can try to mislead it. Watch what it does, and don't leave it alone with anything important.

## What has been tested

| | Tested | Not tested |
| --- | --- | --- |
| **Mac** | On one M1 MacBook Air. Version 0.1.19 passed its self-test for clicking, typing, scrolling and reading the screen, and half of its clicks landed within 105 ms of the command. Early 0.6 versions, with the real Claude on made-up test pages: it described a photo, read a chart, followed a moving ball, noticed a new scene in a video after 1.6 to 2.0 s, and got labeled passwords only as "(hidden)". | The fix for a freeze when the microphone is turned off, with a real microphone. Dragging the bar. Whether your own pointer always stays free: two checks of that failed in 0.1.19, and the fixes have not been tested since. |
| **Windows** | Parts of earlier versions, under Wine, which imitates Windows on Linux. | A real Windows PC. Cky's own pointer on Windows. |
| **Linux** | The automatic tests pass on a virtual desktop. | Linux is not a supported system: apps can't be opened by name. |
| **Claude** | The connection, against a stand-in for Claude, and with the real Claude on the Mac above. The add-on on Linux, with the real Claude Code and a stand-in for Claude. Pictures of the screen, and blanking out labeled password fields, on Linux with a stand-in for Claude, and on the Mac above with the real Claude. | Pictures on a Windows PC, and in everyday apps. The API key route with a real key. The add-on with a real Claude account, on a Mac or on a Windows PC. |

To test your own computer, double-click `Test Cky.bat`, or run `Test Cky.command` the way you start the app. It takes about a minute, works only in its own practice window, and saves `check-report.txt` with timings and nothing from your screen. Reports are welcome as [issues](../../issues).

## Settings

Click the gear on the bar, or say "open your settings". Changes count at once, except where it says "from the next start".

![The settings window on its Pointer page, with a preview of the dot, nine shapes, eight textures, size and colors](docs/media/settings.png)

- **Look** and **Pointer**: everything you can also ask for by voice.
- **Voice**: microphone, language, how exact the speech recognition is, how long a pause ends a phrase, and when listening starts and ends.
- **Claude**: the model, how much it thinks, whether it may see pictures, and your account. Of a saved key, only the last four letters are ever shown.
- **Keys and start**: the keys that start listening and stop the work, opening Cky when you sign in to your computer, its own pointer, and how often it looks at the screen.
- **Taught**: your phrases and what it remembers.

Asking before it sends, buys or deletes something can't be turned off here, and the keys that stop it can't be turned off either. (On a Mac they need [its permissions](#permissions-on-a-mac) first.) The settings are kept in `settings.json`, `look.json` and `taught.json`, in `%APPDATA%\Cky` on Windows and `~/Library/Application Support/Cky` on a Mac.

## More

- [Contributing](CONTRIBUTING.md) and [changes](CHANGELOG.md)
- [License](LICENSE) (MIT) and [other people's work](THIRD_PARTY.md)

Claude and Claude Code are products of Anthropic.
