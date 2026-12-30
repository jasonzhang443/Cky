<p align="center"><img src="docs/media/banner.png" width="100%" alt="Cky. Talk to your computer. Cky does the clicking."></p>

<h3 align="center">Voice control for your whole computer</h3>

<p align="center">Say what you want. Cky clicks, types and scrolls for you.<br>For Windows and Mac. Free and open source.</p>

<p align="center">
<a href="#get-started"><b>Get started</b></a> &nbsp;·&nbsp; <a href="#see-it-work">See it work</a> &nbsp;·&nbsp; <a href="docs/guide.md">Guide</a> &nbsp;·&nbsp; <a href="#faq">FAQ</a>
</p>

<p align="center"><img src="docs/media/voice.gif" width="100%" alt="Voice commands scroll a page, search it for cliffs and open the Lighthouse trail"></p>

## See it work

### Hand over a whole task

"Book the lighthouse trail for two people on Saturday." Cky does the steps, and asks before it books.

<img src="docs/media/task.gif" width="100%" alt="Cky opens the walk, picks Saturday and two people, asks for an OK and books it">

### Ask about anything you see

Photos, charts, a whole page. Just ask. Say "speak your answers" to hear them out loud.

<img src="docs/media/pictures.gif" width="100%" alt="Cky describes a photo of Earth above the Moon and finds the busiest month in a chart">

### Let it watch for you

"Tell me when you see a boat." To wait for a word on the screen, say "Tell me when it says Done". That works without Claude.

<img src="docs/media/watch.gif" width="100%" alt="Cky watches a harbor camera and says when a sailing boat comes in">

### Click by number

Say "show numbers on everything", then the number you want. Handy for buttons without a name.

<img src="docs/media/numbers.gif" width="100%" alt="Small numbers appear on a page, and saying number 12 opens the Pine hill climb">

### Talk instead of typing

Say "new line" or "scratch that" as you go.

<img src="docs/media/dictate.gif" width="100%" alt="Cky types what is said, starts a new line and takes a sentence back">

### Teach it your phrases

One "good morning" can do several things.

<img src="docs/media/teach.gif" width="100%" alt="After learning what good morning means, Cky turns on the kitchen lights and the coffee machine on a page">

### Make it yours

Ask for another pointer or another color, and it changes while you watch.

<img src="docs/media/pointer.gif" width="100%" alt="Cky's dot becomes a star and a heart, with new colors and sparkles">

<img src="docs/media/pointers.png" width="100%" alt="Twelve of Cky's pointers, among them a dot, an arrow, a star, a striped triangle and a sparkly heart">

There's more: [undo by voice, the settings and every command](docs/guide.md).

## Get started

Cky is in **beta**. You need Windows 10 or 11 (64-bit), or a Mac with Apple silicon and macOS 14 or later.

**1. Download Cky.**

| Newest version | Then |
| --- | --- |
| [**Cky for Mac**](https://github.com/jasonzhang443/Cky/releases/latest/download/Cky-Mac.dmg) (about 420 MB) | Open the file and drag Cky to Applications. |
| [**Cky for Windows**](https://github.com/jasonzhang443/Cky/releases/latest/download/Cky-Windows-Setup.exe) (about 370 MB) | Run the file. It asks nothing, and starts Cky when it's done. |

**2. Open it.** Your computer warns you the first time, because Cky isn't signed with a paid certificate:

- **Mac:** macOS says that it can't check Cky for malware. Click Done, open System Settings > Privacy & Security, scroll down and click **Open Anyway**.
- **Windows:** SmartScreen may say "Windows protected your PC". Click **More info**, then **Run anyway**. Some workplaces block this.

Only do this if you trust the source. The [release notes](https://github.com/jasonzhang443/Cky/releases/latest) say what's new and list the files' SHA-256 sums.

<details>
<summary>Start it from the source instead</summary>
<br>

**1. Download.** Choose [**Download ZIP**](https://github.com/jasonzhang443/Cky/archive/refs/heads/main.zip) and unzip it.

**2. Open it.** The first start takes a few minutes, because it downloads what Cky needs.

- **Windows:** Double-click `Start Cky.bat`. If Windows shows a blue warning, choose **More info**, then **Run anyway**.
- **Mac:** Open Terminal, type `bash` and a space, drag `Start Cky.command` into the window and press Return.
</details>

**3. Follow the setup guide.** It opens by itself and takes you through [the permissions](#permissions-on-a-mac) and connecting Claude, one step at a time.

<img src="docs/media/setup.png" width="100%" alt="Three steps of the setup guide: letting Cky see the screen, letting it click and type, and connecting Claude">

**4. Say hello.** Press **Ctrl + Alt + Space** (Control + Option + Space on a Mac) and say "What can you do?"

### Do I need Claude?

Not for simple commands, dictation and your own phrases. For whole tasks and questions, connect Claude with your own [Anthropic API key](https://platform.claude.com/keys/api-keys). **Anthropic bills you for what you use.** Or [use your own Claude Code](addon/README.md) (experimental).

To update Cky, download it again. On a Mac you'll probably have to allow its permissions again. To remove it, drag it to the Trash on a Mac or use Settings > Apps on Windows. The installers include Claude Code, unmodified, under [Anthropic's terms](https://code.claude.com/docs/en/legal-and-compliance).

### Permissions on a Mac

Cky needs the microphone, screen recording, and permission to control your Mac. **That last one is far-reaching:** it lets Cky read and control everything on it, so allow it only if you trust Cky. If you start Cky from Terminal, the permission goes to Terminal and everything you run there. [Step by step](docs/mac-permissions.md)

## You stay in control

- **Stop it any time.** Say "stop", press Escape twice, or press Stop on the bar.
- **It's told to ask first** before it sends, buys or deletes something.
- **Your voice stays on your computer.**
- **Claude gets the text on your screen** with each request you give it, and pictures only if you say yes.
- **Keep passwords and card numbers off the screen** while Claude works. Cky hides the ones it recognizes, but it can miss some.
- **AI makes mistakes.** Stay close when it matters.

[More about privacy](docs/privacy.md)

## FAQ

<details>
<summary><b>What does it cost?</b></summary>
<br>

Cky is free. If you connect Claude with an API key, Anthropic bills you for each request.
</details>

<details>
<summary><b>Does it take over my mouse?</b></summary>
<br>

Cky has its own pointer, so you can usually keep using yours. Some things only answer to the real one. Then Cky borrows it for an instant and puts it back.
</details>

<details>
<summary><b>Which Claude model does it use?</b></summary>
<br>

Claude Sonnet 5.6 with low thinking. You can choose another one in the settings.
</details>

<details>
<summary><b>Which languages does it understand?</b></summary>
<br>

English works best. You can choose 14 others in the settings. Those are untested, and they need Claude for everything except "stop".
</details>

<details>
<summary><b>How well is it tested?</b></summary>
<br>

It's a beta. It works on a MacBook Air and on Mac and Windows test machines. Nobody has tried it on an everyday Windows PC yet, or connected it with a real API key. [All the details](docs/testing.md)
</details>

<details>
<summary><b>Is Cky made by Anthropic?</b></summary>
<br>

No. It's an independent project that uses Claude. Anthropic doesn't make, endorse or support it.
</details>

---

<p align="center">
<a href="docs/guide.md">Guide</a> · <a href="docs/how-it-works.md">How it works</a> · <a href="CHANGELOG.md">What's new</a> · <a href="CONTRIBUTING.md">Contribute</a> · <a href="../../issues">Report a problem</a> · <a href="LICENSE">MIT License</a> · <a href="THIRD_PARTY.md">Credits</a>
</p>
