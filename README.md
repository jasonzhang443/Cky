<p align="center"><img src="docs/media/banner.svg" width="100%" alt="Cky. Talk to your computer. Cky does the clicking."></p>

<p align="center">
<b>Voice control for your whole computer, on Windows and Mac.</b><br>
Say what you want. Cky reads the screen, moves its own pointer, and clicks, types and scrolls for you.
</p>

<p align="center">
<a href="#get-started"><b>Get started</b></a> &nbsp;·&nbsp; <a href="#what-it-can-do">What it can do</a> &nbsp;·&nbsp; <a href="docs/guide.md">Guide</a> &nbsp;·&nbsp; <a href="#privacy-and-safety">Privacy and safety</a> &nbsp;·&nbsp; <a href="#faq">FAQ</a>
</p>

![Voice commands scroll a page, search it for cliffs, open the Lighthouse trail and go back](docs/media/voice.gif)

> **Beta.** Cky is new, and some parts haven't been tried on everyday computers yet. See [what has been tested](docs/testing.md).

## Why Cky

- **Quick.** Simple commands run on your computer right away, without AI or an account.
- **Smart when you need it.** Connect Claude, and hand over a whole task in one sentence.
- **Out of your way.** Cky has a pointer of its own, so that yours can stay free.
- **You decide.** Claude is told to ask before it sends, buys or deletes something. "Stop" stops it.

## What it can do

### Hand over a whole task

Say the result you want instead of every step. Cky works through the screens, and asks for your OK where it matters.

![Asked to book a walk for two people on Saturday, Cky picks the day and the group, asks for approval and books it](docs/media/task.gif)

<sub>A re-enactment on Linux with real answers of Claude, from a test on a Mac. <a href="docs/media/task.mp4">Watch with sound</a></sub>

### Ask about anything on the screen

Photos, charts and drawings count too, if you allow pictures.

![Asked about a photo and a chart, Cky describes Earth rising over the Moon and names July as the busiest month](docs/media/pictures.gif)

<sub>A re-enactment on Linux with real answers of Claude, from a test on a Mac. <a href="docs/media/pictures.mp4">Watch with sound</a></sub>

### Let it keep an eye on things

Ask Cky to tell you when something happens in a video or on a live page. It can watch for a while during a request.

![Asked to say when a boat appears, Cky watches a harbor camera and tells when a sailing boat comes in](docs/media/watch.gif)

<sub>A re-enactment on Linux with real answers of Claude, from a test on a Mac. <a href="docs/media/watch.mp4">Watch with sound</a></sub>

### Dictate anywhere

Talk, and Cky types. "New line" and "scratch that" work as you go.

![Cky types dictated sentences into a note, starts a new line, takes one sentence back and types another](docs/media/dictate.gif)

### Teach it a phrase, or take something back

Say what a phrase should do, and it can do several things at once. "Undo that" reverses what Cky just did.

<p align="center">
<img src="docs/media/teach.gif" width="410" alt="After learning what good morning means, Cky turns on the kitchen lights and the coffee machine on a demo page">
<img src="docs/media/undo.gif" width="410" alt="Cky types packing list, makes it bold and undoes that">
</p>

### Make it yours

Say how the pointer and the bar should look, and they change while you watch.

<p align="center">
<img src="docs/media/pointer.gif" width="410" alt="Voice commands turn Cky's dot into a star and a heart, with new colors and sparkles">
<img src="docs/media/bar.gif" width="410" alt="Voice commands make Cky's bar dark, green, see-through and solid">
</p>

![Twelve of Cky's pointers, among them a dot, an arrow, a star, a striped triangle and a sparkly heart](docs/media/pointers.png)

### Prefer to click? It's all in the settings

![The settings window changes the pointer to a striped blue star, live](docs/media/settings.gif)

<details>
<summary>How these clips were made</summary>
<br>

They are real recordings of Cky 0.7.3, not sped up. Some show only part of the screen. They were filmed on a virtual Linux desktop, on pages made for filming, and a synthetic voice speaks the commands. Takes in which a command was misheard were filmed again.

- Three clips are re-enactments. Claude Sonnet 5.6 with low thinking answered the same requests about the same pages in a test on a Mac, and got all of them right in both runs. A stand-in repeats the words and steps of the first run here, at roughly the same pace. The questions were typed in that test, and the clicks went straight into the page. The rest of Cky ran as usual for the clips.
- Mac and Windows show the same dot. On Linux it is switched on only for filming, and each click goes through the system pointer, which is hidden except in the settings clip. A message about that borrowing was left out.
- With sound: [voice](docs/media/voice.mp4), [dictation](docs/media/dictate.mp4), [phrases](docs/media/teach.mp4), [undo](docs/media/undo.mp4), [pointer](docs/media/pointer.mp4), [bar](docs/media/bar.mp4), [settings](docs/media/settings.mp4)
- Film them yourself with [demo/record.py](demo/record.py). The photo of Earth is by NASA (Apollo 8, AS08-14-2383).
</details>

## Get started

You need Windows 10 or 11 (64-bit), or a Mac with Apple silicon and macOS 14 or later.

**1. Download.** Choose [**Download ZIP**](https://github.com/jasonzhang443/Cky/archive/refs/heads/main.zip) and unzip it.

**2. Start it.**

- **Windows:** Double-click `Start Cky.bat`. If Windows shows a blue warning, choose **More info**, then **Run anyway**.
- **Mac:** Open Terminal, type `bash` and a space, drag `Start Cky.command` into the window and press Return.

The first start takes a few minutes. It installs [uv](https://docs.astral.sh/uv/) if you don't have it, and downloads Python, Cky's parts and a speech model.

**3. Follow the setup guide.** It opens by itself and takes one step at a time: [the permissions Cky needs](#permissions-on-a-mac), connecting Claude, and a short try-out. You allow everything yourself, and the guide shows a check mark when a step is done.

![Three steps of the setup guide: letting Cky see the screen, letting it click and type, and connecting Claude with an API key](docs/media/setup.png)

<sub>As the Cky app will show it on macOS 27.3. Started from its source, it says Terminal where the picture says Cky.</sub>

**Connecting Claude** is only needed for whole tasks, so you can choose **Later**. You paste your own [Anthropic API key](https://platform.claude.com/keys/api-keys), and **Anthropic bills you for what you use.** This route hasn't been tried with a real key yet. You can also [use your own Claude Code](addon/README.md) (experimental).

**4. Say hello.** Press **Ctrl + Alt + Space** (Control + Option + Space on a Mac) and say "What can you do?"

The [guide](docs/guide.md) shows everything else, one step at a time.

### Permissions on a Mac

Cky needs the microphone, screen recording, and permission to control other apps. **The last one is far-reaching:** it lets the app you allow read and control everything on your Mac. Allow it only if you trust Cky with that. When you start Cky from its source, the access goes to Terminal and everything you run in it.

[Step by step, also for macOS 27.3](docs/mac-permissions.md)

## Privacy and safety

- **Your voice stays on your computer.** So does reading the screen.
- **Claude gets the text on your screen** with each request you hand to it. It gets pictures only if you say yes, and only while it works on a request. An eye on the bar shows when it can.
- **Password fields are left out where Cky recognizes them, but it can miss some.** Keep passwords and card numbers off the screen while Claude works.
- **Stop it any time:** say "stop", press Escape twice, or press Stop on the bar.
- **AI makes mistakes,** and text on a web page can try to mislead it. Watch what it does, and don't leave it alone with anything important.

[Everything about privacy](docs/privacy.md)

## FAQ

<details>
<summary><b>What does it cost?</b></summary>
<br>

Cky is free and open source. Simple commands, dictation and your own phrases need no account. If you connect Claude with an API key, Anthropic bills you for each request.
</details>

<details>
<summary><b>Which Claude model does it use?</b></summary>
<br>

Claude Sonnet 5.6 with low thinking, unless you choose another one in the settings.
</details>

<details>
<summary><b>Does it take over my mouse?</b></summary>
<br>

It's built not to. Cky moves a pointer of its own. A few things only answer to the real pointer, and then Cky borrows yours for an instant and puts it back.
</details>

<details>
<summary><b>Which languages does it understand?</b></summary>
<br>

English. You can choose 14 others in the settings, but they haven't been tested with real speech, and without Claude only "stop" works in them.
</details>

<details>
<summary><b>Does it work on Linux?</b></summary>
<br>

Linux isn't supported. It's used for testing and filming.
</details>

<details>
<summary><b>Is Cky made by Anthropic?</b></summary>
<br>

No. Cky is powered by Claude, but it's an independent project. It is not made, endorsed or supported by Anthropic.
</details>

## Learn more

[Guide](docs/guide.md) · [How it works](docs/how-it-works.md) · [Privacy](docs/privacy.md) · [What has been tested](docs/testing.md) · [Changes](CHANGELOG.md) · [Contributing](CONTRIBUTING.md) · [Report a problem](../../issues)

Released under the [MIT License](LICENSE), with thanks to [other people's work](THIRD_PARTY.md). Claude and Claude Code are products of Anthropic.
