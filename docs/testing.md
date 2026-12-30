# What has been tested, and the limits

Cky is in beta. This page says what we have seen working, where, and what nobody has tried yet.

## What has been tested

| | Tested | Not tested |
| --- | --- | --- |
| **Mac** | Version 0.25.0, as an app, on one of GitHub's test Macs (macOS 26.7), and 0.24.0 on another (macOS 15.8): it passed the whole self-test for clicking, typing, scrolling and reading the screen, and half of the clicks landed within 190 ms of the command. Spoken answers ran there too, and stopped within 31 ms when cut short. Numbers stayed in place, and one was clicked. Its own window went to the left half and back. A word in typed text was changed by a correction command, given as text. TextEdit was hidden and closed. Cky's own windows were left out of what it sees. On one M1 MacBook Air, version 0.1.19 passed its self-test for clicking, typing, scrolling and reading the screen, and half of its clicks landed within 105 ms of the command. Version 0.7.3 with the real Claude Sonnet 5.6 and low thinking, twice on [our demo pages](../demo/site): it described a photo in 2.4 s, read a chart in 1.2 s, noticed a boat about 1.5 to 2 s after it came in, and booked a walk in 10.1 s, asking first. Opus 5.6 got everything right too, and was slower on most of these. The questions were typed and the clicks went straight into the page, so this didn't test speech, Cky's pointer or its approval buttons. Early 0.6 versions, with Opus 5.6 and low thinking on other made-up pages: it described a photo, read a chart, followed a moving ball, noticed a new scene in a video after 1.6 to 2.0 s, and got labeled passwords only as "(hidden)". | Timers, reminders, lists, instant answers, copying from the screen, setting the volume, the battery level, locking the screen, pages that keep scrolling, closing or hiding other apps, opening and searching websites by name, following a number on the screen, and correcting dictated text by speaking. "Read this to me", with a person listening. The fix for a freeze when the microphone is turned off, with a real microphone. Dragging the bar. Whether your own pointer always stays free: two checks of that failed on the MacBook Air in 0.1.19. They passed on GitHub's Macs in 0.24.0 and 0.25.0, where Cky borrowed the pointer only for scrolling. |
| **Windows** | Version 0.25.0 on one of GitHub's test machines with Windows Server 2025. It installed, opened and passed its self-test for clicking, typing, scrolling and reading the screen. Cky's own pointer did all 12 presses without borrowing the system's, and half of the clicks landed within 116 ms of the command. Installing it again while it was open, and removing it, worked too. Numbers stayed in place there as well, and its own window went to the left half and back. A word in typed text was changed by a correction command, given as text. Cky was told to hide and close Notepad, and reported both as done. The machine has no sound output: its voice spoke an answer into memory only. | An everyday Windows PC. Timers, reminders, lists, instant answers, copying from the screen, setting the volume, the battery level, locking the screen, pages that keep scrolling, closing or hiding other apps, opening and searching websites by name, following a number on the screen, and correcting dictated text by speaking. A microphone on Windows. Hearing spoken answers on Windows. "Read this to me", with a person listening. |
| **Linux** | The automatic tests pass on a virtual desktop, timers, reminders, lists, instant answers and copying from the screen among them. | Linux is not a supported system: apps can't be opened by name. |
| **Claude** | The connection, against a stand-in for Claude, and with the real Claude on the Mac above. The add-on on Linux, with the real Claude Code and a stand-in for Claude. Pictures of the screen, and blanking out labeled password fields, on Linux with a stand-in for Claude, and on the Mac above with the real Claude. | Pictures on a Windows PC, and in everyday apps. The API key route with a real key. The add-on with a real Claude account, on a Mac or on a Windows PC. |

To test your own computer, double-click `Test Cky.bat`, or run `Test Cky.command` the way you start the app. It takes about a minute, works only in its own practice window, stops if another window is in the way, sends Claude a picture and the text of that window only, and saves `check-report.txt` with timings and nothing from your screen. Reports are welcome as [issues](../../../issues).

## The clips on the project page

They show Cky working, filmed on a virtual Linux desktop with pages made for that and a synthetic voice. They aren't sped up. Takes in which a command was misheard were filmed again. Commands can take a little longer on your computer: the table above has times for Mac and Windows.

- Booking the walk, the questions about the photo and the chart, and the boat: Claude's answers and steps are those of Claude Sonnet 5.6 with low thinking from the test in the table, replayed at about the same pace.
- Mac and Windows show the same dot. On Linux it is switched on only for filming, and each click goes through the system pointer, which the clips leave out.
- [demo/record.py](../demo/record.py) films them.

## Limits

- Simple commands work by words, so they can't find a photo, a drawing or an icon without a name. Claude can look at those if you allow pictures. It gets single frames, not smooth video, so it can miss fast movement.
- It watches one display at a time, the one with the front window.
- Speech is made for English. You can choose one of 14 other languages in the settings, but that has not been tested with real speech, and there only "stop" is understood without Claude.
- It does mishear. With synthetic voices, 5 of 20 short commands had a wrong word in one test.
- An AI that works your computer can make mistakes, and text on a web page can try to mislead it. Watch what it does, and don't leave it alone with anything important.
