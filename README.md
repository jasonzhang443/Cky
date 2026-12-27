# Cky

Control your computer by talking to it. Cky follows your screen live, understands what you say, and clicks, types and scrolls for you.

Powered by Claude. Cky is an independent project. It is not made, endorsed or supported by Anthropic.

> **Early version.** See [what has been tested](#what-has-been-tested) before you rely on it.

## See it work

Real recordings of version 0.2.0, not cut or sped up, only labeled and made smaller. They were filmed on a virtual Linux desktop with a synthetic voice, and the web page was made for filming. The app hears each sentence, reads the screen and acts by itself. These are all commands that run without Claude. We have not filmed the Claude part or a real Mac or Windows PC yet.

**Search a page and press a button** ([video with sound](docs/media/browser.mp4))

![Voice commands scroll a web page, search it and reserve a spot](docs/media/browser.gif)

**Write and edit a document** ([video with sound](docs/media/writer.mp4))

![Voice commands type two lines in a document, make them bold, undo that and delete a word](docs/media/writer.gif)

**Change how Cky looks** ([video with sound](docs/media/look.mp4))

![Voice commands make the Cky bar bigger, change its colors and switch it to dark mode](docs/media/look.gif)

On Linux, Cky uses the normal pointer. Its own orange and purple pointer is for Mac and Windows.

## What it does

- **Simple commands run at once, on your computer, without AI:** "open Chrome", "scroll down", "click Save", "press Control S", "type hello", "new tab", "volume up". Say "again" to repeat the last one.
- **Anything else goes to Claude:** "find the cheapest flight to Tokyo in May". Keep talking to add to it or correct it.
- **No pictures leave your computer.** Cky reads the live screen on your computer and gives Claude a text list of what is on it. Speech is turned into text on your computer too.
- **It asks first.** Claude is told to ask before it sends, buys, permanently deletes or installs something, and key combinations that can send or permanently delete are also blocked in code until you approve.
- **You can always stop it:** press Escape twice, say "stop", or press Stop.

## Start it

You need Windows 10 or 11 (64-bit), or a Mac with Apple silicon and macOS 14 or later. Download this repository with **Code > Download ZIP** and unzip it.

**Windows:** double-click `Start Cky.bat`. If Windows shows a blue warning, choose More info, then Run anyway.

**Mac:** open Terminal, type `bash ` (with a space), drag `Start Cky.command` into the window and press Return. macOS asks for Accessibility, Screen Recording and Microphone access for Terminal. Turn them on in System Settings > Privacy & Security, then start Cky again.

The first start installs [uv](https://docs.astral.sh/uv/) if you don't have it, then downloads Python, the app's parts and a speech model. That takes a few minutes.

### Connect Claude

The simple commands work without this step. For everything else, press **Connect Claude** and paste your own [Anthropic API key](https://platform.claude.com/settings/keys). **Anthropic bills API use to you, per use.** Each request includes a text list of your screen, so long tasks cost more. The key is kept in the Mac's keychain, or encrypted for your account on Windows. Cky runs Claude Code, through Anthropic's Agent SDK, to talk to Claude. We have not tested this with a real key yet, so please report problems.

**No API key?** If you already use Claude Code, an experimental add-on lets your own Claude Code do the thinking instead. It has not been tested with a real Claude account, or on a real Mac or Windows PC. [Set up the add-on](addon/README.md)

Press **Ctrl + Alt + Space** (Control + Option + Space on a Mac) to start talking, and again to stop. You can also type in the bar.

## Teach it

- **Your own phrases:** "when I say good morning, open Slack and open Chrome". From then on, "good morning" does that. Simple steps run at once, and anything else goes to Claude.
- **Things to remember:** "remember that my manager is Priya", "in Mail, always sign with Best, Sam". Claude gets these with your requests.
- **Look and undo:** "what have you learned?", "forget good morning", "forget about my manager", "forget everything I taught you".

This is kept on your computer in `taught.json`, next to the settings. Cky won't keep anything that looks like a password or card number. A taught phrase can't replace "stop" or "approve", and Cky still asks before anything it normally asks about.

"What can you do?" shows examples in the bar.

## Change how it looks

Ask for it, by voice or in the bar. It changes at once, without Claude and without a restart, and stays that way.

- Size: "make Cky bigger", "make yourself a bit smaller", "make your text bigger", "make your pointer bigger"
- Text: "change your text to What next?", "change your listening text to All ears"
- Colors: "make yourself blue", "make your highlights green", "change your background to navy", "Cky, dark mode"
- Shape and place: "make your corners square", "make yourself compact", "move yourself to the bottom left"
- Then just "bigger", "make it red", "again" or "undo that". "Reset yourself" brings back the standard look.

Say its name, "yourself" or "your", so that it knows you mean the app and not something on your screen. Looser wishes, such as "look like a sunset", go to Claude. Stop, Approve and Don't do it always keep their words and stay on screen.

## Privacy

- The text on the display that has your front window is sent to Claude with each request that goes to Claude. Close anything private first.
- Pictures, video and sound never leave your computer. Frames stay in memory.
- Cky keeps a log of how long things took. It never records what was said or shown.

## Limits

- It cannot understand photos, drawings, games or icons without a name.
- It watches one display at a time, the one with the front window.
- Speech is English only, and it does mishear. With synthetic voices, 5 of 20 short commands had a wrong word in one test. When we filmed the videos, takes with a misheard command were filmed again.
- An AI that works your computer can make mistakes, and text on a web page can try to mislead it. Watch what it does, and don't leave it alone with anything important.

## What has been tested

| | Tested | Not tested |
| --- | --- | --- |
| **Mac** | On one M1 MacBook Air, an earlier version (0.1.19 with the first version of the pointer) passed its self-test for clicking, typing, scrolling and reading the screen, and did two short tasks with the live Claude model. Half of its clicks landed within 105 ms of the command. | Version 0.2.0 and later, including a fix for a freeze when the microphone is turned off, which has not been tried with a real microphone. Whether your own pointer always stays free: two checks of that failed in the earlier version, and the fixes have not been tested on a Mac since. |
| **Windows** | Parts of earlier versions, under Wine, which imitates Windows on Linux. | A real Windows PC. Cky's own pointer on Windows. |
| **Linux** | The automatic tests of 0.3.0 pass on a virtual desktop. | Linux is not a supported system: apps can't be opened by name. |
| **Claude** | The connection, against a stand-in for Claude, and the two live tasks above. The add-on on Linux, with the real Claude Code and a stand-in for Claude. | The API key route with a real key. The add-on with a real Claude account, on a Mac or on a Windows PC. |

To test your own computer, double-click `Test Cky.bat`, or run `Test Cky.command` the way you start the app. It takes about a minute, works only in its own practice window, and saves `check-report.txt` with timings and nothing from your screen. Reports are welcome as [issues](../../issues).

## Settings

Edit `settings.json` and restart. It is in `%APPDATA%\Cky` on Windows and `~/Library/Application Support/Cky` on a Mac.

- `model` picks the Claude model. `claude-haiku-5-5` may answer sooner and costs less.
- `effort` trades speed for care: `low`, `medium` or `high`.
- `speech_model` can be `tiny.en`, `base.en` or `small.en`.

## More

- [How it works](docs/how-it-works.md)
- [Contributing](CONTRIBUTING.md) and [changes](CHANGELOG.md)
- [License](LICENSE) (MIT) and [other people's work](THIRD_PARTY.md)

Claude and Claude Code are products of Anthropic.
