# Changes

Speeds were measured on a 4-core cloud machine with a virtual Linux desktop, unless it says otherwise.

## 0.42.1

- "Turn on dark mode" and "Switch to light mode" change the whole computer, at once. "Undo that" changes it back. "Cky, dark mode" still changes only Cky.
- "Am I online?" checks the internet, and whether Claude can be reached.
- "What computer is this?" tells you the system, the processor and the memory. "How long has this computer been on?" works too.
- "Click here" in a text now also moves the cursor to your mouse. In 0.41.0 it only gave the text field the keyboard.
- The self-test on GitHub's computers now also tries selecting the last word, deleting a line, going to the start and end of a line, "Click here" and dark mode.
- None of this has been tried on a real Mac or PC yet.

## 0.42.0

Not released for download, because the new part of the self-test left the mouse somewhere else. Its changes are in 0.42.1.

## 0.41.0
Many more everyday commands now work at once, without Claude:
- While writing: "Make this bold", "Underline this", "Select the last word", "Delete this line", "Go to the end of the line".
- "Click here", "Double-click" and "Right-click here" click where your mouse is.
- In a browser: "Open my history", "Show my bookmarks", "Open the downloads page", "View source", "Refresh without cache".
- "Take a screenshot of part of the screen", "Record my screen" and "Open my last screenshot".
- "Show all my windows", "Go back to the last app", "Quit this app", "Open the start menu", "Open Spotlight", "Open the emoji picker", "Next slide", "Lower the volume", "Press the down arrow three times".
- "What's the weather in Paris tomorrow?" opens Google's weather in your browser.
- "Stop listening" turns the microphone off. "Hello", "Thank you" and "Good morning" get a short answer, unless you taught Cky to do something else then.
- Copying a page's link waits longer for slow computers.
- The new commands have not been tried on a real Mac or PC yet.

## 0.40.0
- Focus sessions: "Start a focus session" gives you 25 minutes of work and a 5 minute break, four times over, and tells you when each part begins. "Focus for 50 minutes" or "Start a 45 minute focus session with 10 minute breaks" change the lengths. "Skip the break" and "Stop the focus session" work too. A session goes on after Cky is restarted.
- "What's on today?" tells the reminders that are still to come and your to-do list. It doesn't know your calendar.
- Neither has been tried on a real Mac or PC yet.

## 0.39.1
- The browser commands from 0.39.0 now ask which window has the keyboard. If another window was set to stay on top of all others, they said that no browser was in front.
- "What windows are open?" says "Windows Terminal" and "File Explorer".
- Not tried in a browser on a real Mac or PC yet.

## 0.39.0
- In a browser: "Copy the link to this page" puts the page's address on the clipboard. "Save this page for later" keeps it with your notes, and "Open the page I saved" or "Open the page I saved about gardens" goes back to it. "Go to the address bar" and "Open a private window" work too. Cky first checks that a browser is in front, and otherwise presses nothing.
- "Search this page for budget" and "Find the word budget" work like "Find budget on this page", and "Next match" and "Previous match" go on from there.
- "Zoom in three times", "Go back twice" and the like repeat a command at once, without Claude.
- "What windows are open?" shows apps by their proper names on Windows, and only the last part of a file path.
- Copying, saving, the private window and finding were tried in Chromium on Linux. Nothing here has been tried on a real Mac or PC yet.

## 0.38.0
- With more than one screen: "Move this window to the other screen", "Move Slack to the left monitor". The window keeps its size if it fits, a window that filled the screen fills the new one, and "Undo that" brings it back.
- "What windows are open?" lists them on the bar, by app. Claude is not given the list.
- "Hide everything else" leaves only the window you are in.
- None of these has been tried on a real Mac or PC yet, and moving to another screen has only been tried with made-up screens.

## 0.37.0
- Notes by voice: "Take a note: the spare key is with Ada", or "Make a note of this" for the text you have selected. "Read my notes", "What did I note yesterday?" and "Find my note about the key" show them on the bar, "Type my last note" writes one where you are typing, and "Delete my last note" removes it. "Undo that" brings it back. Notes stay in a file on your computer, and Claude is not given them.
- On Windows, Cky now makes sure that a page of the computer's settings comes to the front when it opens.
- Neither has been tried on a real Mac or PC yet.

## 0.36.1
- Open a page of your computer's settings at once: "Open the Bluetooth settings", "Open Wi-Fi settings", "Go to the display settings". There are about 30. For names that apps and websites use too, say "Open my computer's privacy settings".
- "What's on my clipboard?" shows it on the bar, and "Clear the clipboard" empties it. Neither goes to Claude.
- "How much storage is left?" answers at once.
- "Print this page" opens the print window, "Bookmark this page", "Reset the zoom" and "Exit full screen" work without Claude, and "Open the task manager" opens Activity Monitor on a Mac.
- On a Mac, if the app in front doesn't take the keyboard, Cky brings it forward, or types nothing and says so. Until now that only worked while Cky's own window had the keyboard.
- On Windows, an emoji that Cky types could now and then get lost. In some apps it could also land before the letters typed just ahead of it. Cky now waits a moment before an emoji, sends its two halves as separate key presses, and says so if Windows doesn't let it type.
- On test Macs, five of the settings pages opened and typing into an app without the keyboard worked. The rest has not been tried on a real Mac or PC yet.

## 0.35.0
- Reminders can come back: "Remind me every 30 minutes to stretch", "Remind me every weekday at 9 to plan my day", "Remind me to take out the trash every Monday and Thursday at 7 PM". "Stop reminding me to stretch" ends one. After the computer was asleep, you hear of a missed one once, not for every time.
- Reminders on a day of the week: "Remind me on Friday at 10 to call Ada".
- "Snooze" brings back a reminder or timer that just went off after 10 minutes. "Remind me again in an hour" and "Remind me again tomorrow at 9" work too.
- Not heard on a real Mac or PC yet.

## 0.34.0
- Claude can now rewrite the text you have selected. Select some and say "Fix the spelling", "Make this friendlier", "Make this shorter" or "Translate this into Spanish". The new words take the place of the old ones, and your clipboard stays as it was. "Undo that" brings the old ones back.
- "Summarize this", "Explain this in simple words" and "What does this mean?" give Claude exactly the text you have selected. If nothing is selected, it looks at the screen as before.
- If you select something else while Claude is writing, nothing gets replaced. The new text goes to your clipboard.
- Tested with a stand-in for Claude. Not tried with the real Claude, or on a real Mac or PC, yet.

## 0.33.1
- Put selected text on a list: "Add this to my shopping list". Every line becomes one thing on it, without its bullet or number. If nothing is selected, Claude looks at what you mean.
- "Remind me about this in an hour" and "Remind me tomorrow at 9 about this" set a reminder with the text you have selected. Before, the reminder was about the word "this".
- "Undo that" takes both back.
- Neither has been tried on a real Mac or PC yet. The self-test now also tries a saved text in TextEdit on test Macs.
- 0.33.0 has no installers: a mistake in the self-test made it wait forever on a Mac. Cky itself wasn't affected.

## 0.32.0
- Save texts that you use often: select one and say "Save this as my address". Then "Insert my address" pastes it wherever you are typing, with its line breaks. "Save what I copied as my signature" works too.
- "What have I saved?" lists them, "What's my address?" shows one, and "Forget my address" removes it. They stay in a file on your computer, and Claude is not told what is in them. Passwords and card numbers are not kept.
- Mac: if no app has the keyboard, Cky types nothing and says so.
- Changing selected text works on Macs: with 0.31.1, "hello" became "HELLO" in TextEdit on test Macs with macOS 15 and 26. The notes for 0.31.1 still said that it didn't. Saved texts have not been tried on a real Mac or PC yet.

## 0.31.1
- Mac: when one of Cky's own windows has the keyboard, Cky now gives way to your app first, as newer versions of macOS want it. In a test of 0.31.0 the check for this did not help.
- Selecting all and copying with the shortcut keys worked in TextEdit on a test Mac (macOS 15). So the earlier failure seems to have been in the self-test's own window. Changing selected text is now tried in TextEdit too; that is not confirmed yet.

## 0.31.0
- A stopwatch, without Claude: "Start a stopwatch", "How long has it been?", "Stop the stopwatch", "Resume the stopwatch".
- Leave it to chance: "Flip a coin", "Roll two dice", "Pick a number between 1 and 50", "Choose between pizza, sushi and soup". "Type the answer" writes a number that came out.
- Mac: before it presses keys or types, Cky now makes sure that its own windows don't have the keyboard. If it can't get the keyboard to your app, it types nothing and says so.
- Known problem: "Make this uppercase" and other commands for selected text did not work in tests on a Mac with 0.30.1. The change above may fix that. It is not confirmed yet.

## 0.30.1
- Mac: in 0.30.0, a test on a Mac found no selected text, so "Make this uppercase" and the like did nothing there. Cky now reads and writes the Mac's clipboard directly, which should fix this. Not confirmed on a Mac yet.
- If it still fails, the self-test now says at which step.

## 0.30.0
- More for the text you have selected, without Claude: "Add up these numbers", "What's the average of these?", "Calculate this" and "Read the selection to me". After a sum, "Type the answer" writes the result.
- "Paste without formatting" pastes only the words of what you copied.
- Changing selected text says "Done" at least 0.4 seconds sooner. Your own clipboard comes back in the background, unless you have copied something new by then.

## 0.29.0
- Select some text anywhere and say what to do with it, without Claude: "Make this uppercase", "Capitalize this", "Put this in quotes", "Turn this into a bullet list", "Sort these lines", "Remove the line breaks". "Undo that" takes it back.
- "Count the words" counts the words and characters in it, and "Google this" searches for it. Before, "Google this" searched for the word "this".
- What you had copied before, a picture too, is on the clipboard again afterwards.
- In a terminal window on Windows and Linux Cky leaves the selection alone, because the keys for copying can stop a running program there.
- The self-test changes selected text on test machines.

## 0.28.0
- Emoji by name: "Type a heart emoji", "Insert three fire emojis". It works while dictating too: "Great job clapping hands emoji" is typed as "Great job 👏".
- Signs by name: "Insert a check mark", "Type a degree sign", "Type an em dash".
- "Type today's date" and "Insert the current time" write them the way your computer does.
- The self-test now types an emoji too.

## 0.27.0
- Find files by name, without Claude: "Find the file called budget", "Open the PDF called lease", "Open the folder called taxes". Cky looks on your desktop and in your documents, downloads, pictures, videos and music. If it finds several, it lists them, and you say "the second one". Programs, installers and archives are only shown in their folder.
- The self-test now times a click up to the moment the button goes down. Before, it counted about 100 ms more on Windows and Macs, for which its own practice button stays down. So its numbers for "command to click" are lower than in earlier versions without Cky being faster.

## 0.26.0
- Your folders, without Claude: "Open my downloads", "Open the documents folder", "Open the trash".
- "Open my last download" opens the newest file in Downloads if it is a document, picture, sound or video. Anything else, such as a program or an archive, is only shown in its folder. "Show me my last download" always shows it there.
- The self-test now says how much of the time from a command to its click is the click itself, and how much is the test's own safety check.

## 0.25.0
- Follow a number on the screen: "Tell me when the total changes", "Tell me when the price drops below 50", "Let me know when my score reaches 20". Cky says which number it follows, and tells you once with the old and the new one. All on your computer, without Claude.
- "Open Gmail" and "Search Gmail for lunch with Ana" work without Claude.

## 0.24.0
- Websites open by name, without Claude: "Open YouTube", "Go to Reddit". An installed app with the same name comes first.
- Search in them the same way: "Search Amazon for headphones", "Look up Ada Lovelace on Wikipedia", "Open YouTube and search for lofi beats".
- Google Maps: "Directions to the airport", "Walking directions from Central Park to Times Square", "Find coffee near me". And "Create a new Google Doc".

## 0.23.0
- The time elsewhere, at once and without Claude: "What time is it in Tokyo?", "What's 3 PM London time here?", "What time is it in Sydney when it's 5 PM here?" and "Time difference between Paris and New York". It uses the computer's own time zones, so summer time is right and nothing is looked up online.
- The self-test now also dictates a sentence into its practice window and corrects it by voice. On test machines, it also opens, hides and closes a text editor.

## 0.22.0
- While dictating, correct what you said by voice: "change Monday to Tuesday", "capitalize friday", "put nice in quotes", "delete the last two words". Cky goes back only as far as needed and types the rest again. If the words weren't dictated a moment ago, or you clicked or typed since, the sentence is typed like any other.

## 0.21.0
- "Close Chrome", "Quit Slack", "Hide Spotify" and "Close Chrome and Slack" work at once, without Claude. Cky asks the app to close, as its own menu would, so it can still ask about unsaved work, and tells you if it stays open. "Undo that" opens it again.
- One sentence can hold more kinds of commands without Claude: "Set the volume to 30 and open Spotify", "Close Slack and lock the screen".

## 0.20.0
- "Keep scrolling" and "Scroll slowly" let a page scroll by itself, so you can read with your hands free. "Faster" and "slower" change the pace while it goes. It ends when you say "stop", press Escape twice, type, or ask for something else, and at the end of the page. "Undo that" scrolls back.

## 0.19.0
- "Set the volume to 30", "Full volume", "What's the volume?", "How much battery is left?" and "Lock the screen", all without Claude. "Undo that" brings the old volume back.
- "Mute" and "Unmute" now do what they say. Before, both pressed the same key, so "Unmute" could mute.
- Macs: Cky now notices if its own windows show in the picture that should leave them out, from its number tags. It then goes back to the ordinary picture, in which it covers the tags up. The self-test now reports more about this. (An earlier note here said that they did show on a test Mac. A stricter count found none on macOS 15 and 26, so that was most likely a counting mistake.)

## 0.18.0
- Copy what you see, by voice: "Copy the email address", "Copy the phone number", "Copy the link", "Copy the code", "Copy the line that says Total", "Copy the text on this page". It works on anything Cky can read, also where nothing can be selected, such as in a picture, a paused video or a dialog. If there are several, Cky lists them, and "the second one" picks one.
- This happens on your computer. Claude is told that something was copied, not what. "Undo that" brings back the text your clipboard had before.

## 0.17.0
- Windows go where you say, without Claude: "Put this window on the left half", "Put Chrome on the left and Notes on the right", "Move this window to the top right corner", "Center this window", "Fill the screen with Slack". Halves, thirds and corners. An app that isn't open yet is opened. "Undo that" puts the window back where it was.
- Claude can place windows the same way, as part of a longer task.
- Macs: Cky's own number tags and pointer could still be in a single picture at the moment they came up. Now that picture is taken again without them.
- The self-test moves its practice window to the left half and back, and says how often each text reader was used.

## 0.16.0
- "Click Edit" when several things are called Edit: a number appears on just those, and you say the one you mean. "Right-click" and "double-click" are remembered for the number. "Click the second Edit" and "Click the last Edit" click that one straight away. Before, all of these went to Claude, which takes some seconds.
- "What can you do?" also mentions reading aloud, timers, lists and sums.

## 0.15.0
- Lists by voice, without Claude: "Add milk and eggs to my shopping list", "What's on my shopping list?", "Take milk off it", "Type my shopping list". To-do, packing, gift and other lists work the same way, and "Make a list called camping" starts your own. "Undo that" takes back the last change. The lists are kept in a file on this computer.
- Mac: where the text reader of macOS takes longer than a tenth of a second for a few lines, as on a virtual Mac, Cky's own reader takes over for small changes, if it is at least twice as quick there. With a stand-in for such a slow reader, a changed line took about 25 ms to read, down from 331. Whole windows still go to the reader of macOS. Not yet tested on a Mac.

## 0.14.0
- Sums, units, the time and dates are answered at once on the computer, without Claude: "What's 15% of 240?", "What's a 20% tip on 45?", "72 Fahrenheit in Celsius", "How many days until Friday?", "What's the date in 3 weeks?". "Times 3" goes on with the last result for two minutes, and "Type the answer" writes it where the text cursor is. Anything it is not sure about goes to Claude as before, currencies and the time in other cities among them.

## 0.13.0
- Timers and reminders, without Claude: "Set a timer for 10 minutes for the pasta", "Remind me at 3 pm to call Ada", "Remind me in half an hour to stretch". When one is due, the bar opens, beeps and says what it was for. "How much time is left?" lists them, "Cancel the pasta timer" ends one. They go on while the bar is closed and are kept on this computer for the next start.
- Mac: macOS 15 shows Cky its own pointer and shapes, even though it is asked not to. Where that is so, words under them could be misread. Cky now takes the picture without its own windows, after checking on each start that this gives the same picture as the ordinary way. If it does not, or takes much longer, the ordinary way stays in use. The self-test says which one is used. Not yet tested on a Mac.

## 0.12.0
- "Read this to me" reads the text on the screen out loud with the computer's own voice, without Claude. It picks the column with the most sentences, or the one under the mouse pointer, and leaves out menus, side boxes and reference numbers. "Read from" and some words starts there, and "read 12 to me" at that number while numbers are shown. "Keep reading" goes on after a stop or after scrolling down. Every few sentences there is a short pause in which Cky can hear "stop". Escape twice ends it at any time. It reads what is on the screen, so for a long page you scroll in between.
- Self-test: it says how long each step takes from a change on the screen to the text: taking the picture, comparing it, finding the lines and reading them.

## 0.11.1
- "Show numbers": the numbers stay where they are, also on systems that show Cky its own numbers. There, Cky read them as text and numbered everything again several times a second, so no number could be clicked. That is certain on Linux; whether some versions of macOS do it too is not known yet. Cky now puts back what was under each number before it reads the screen. In the worst case, 0 of 38 numbers stayed in place before and 38 of 38 do now.
- Self-test: it puts numbers on the practice window, checks that they stay, clicks one, and says whether the system left them out of what Cky sees. On a Mac it also counts how often each text reader was used; that line no longer shows on Windows, where it was wrong.

## 0.11.0
- "Show numbers" puts a small number on every button, link, field and icon on the screen. Say "12" or "click 12", "right-click 12" or "double-click 12", and Cky clicks it. This works without Claude, and also for icons without a name or several buttons with the same one. The numbers follow when things move, and go away after a click, with "hide numbers" or after two minutes. "Show numbers on everything" adds them to text too. A longer request, such as "click 12, then write a reply", goes to Claude together with what 12 stands for.
- Self-test: on a Mac, it now says whether macOS's own text reader was in use or the slower stand-in.

## 0.10.1
- Spoken answers: on a Windows PC without speakers or without a voice, Cky now says which one is missing.

## 0.10.0
- Spoken answers: say "speak your answers", or use the switch under Voice in the settings, and Cky says Claude's answers out loud with the computer's own voice. News from "Tell me when it says Done" is spoken too. "Stop talking" ends it, and "say that again" repeats the last answer. It's off at first. While Cky speaks, the microphone gets silence, so it can't take its own words for yours. It speaks only when no work is going on, and Esc twice or a new typed request cuts it short.
- Settings: a switch now follows at once when you change the same thing by saying it, such as "stop looking at my screen".

## 0.9.0
- "Tell me when it says Done": Cky watches the screen for those words, then beeps and says so on the bar. "Tell me when it no longer says Uploading" waits until they are gone, and "Done or Failed" waits for either. It needs no Claude, sends nothing and only tells. "What are you watching for?" lists it, and "stop" ends it, or closing the bar. When it isn't about exact words, such as "tell me when the download is finished", it goes to Claude as before.
- Self-test: before every click, scroll and key press it checks that its practice window is on top there, or has the keyboard. If another window is in the way, it stops and says so instead of acting on that one.

## 0.8.1
- Scrolling: when an app ignores a scroll from Cky's own pointer, Cky does it again with yours. Before, any change on the screen, such as a blinking text cursor, counted as proof that the first one had worked, so nothing scrolled and Cky went on. Now only movement at the place itself counts. On a web page on a test machine, Cky noticed all 57 scrolls that moved the page, and never saw one that hadn't happened. This stopped the self-test of 0.8.0 on a Mac at scrolling.
- Self-test: its part with Claude used to send what was on the screen, also outside the practice window. Now Claude gets only the practice window, as that window draws itself, so other windows can't be in it, not even one lying over it.

## 0.8.0
- A setup guide opens when Cky starts and something it needs isn't allowed yet. It goes through one step at a time, with a button to the right settings, a drawing of what to press, and a check mark as soon as it's done. It knows the new names in macOS 27.3. Cky opens itself again when a permission needs that, and the last step is a short try-out. You can open the guide again in the settings, under "Keys and start". On Windows it covers the microphone and Claude.
- The guide also connects Claude. Paste an API key, and Cky checks it with Anthropic right away. Or let your own Claude Code do the thinking (experimental): Cky opens it for you, and you sign in and answer its questions there. "Connect Claude" on the bar and in the settings opens the same page.
- Mac: reading the screen no longer stays slow when Apple's text reader isn't ready at the start. Before, Cky could be stuck with its own slower reader until it was opened again. Now it keeps trying with new helper processes. In a test on a Mac, macOS turned down three of them, and the fourth got the reader, after 203 seconds. While the slower one stands in and there is no task, it now mostly rests: on a made-up screen that changes all the time, it took 56% of one processor core on an M1 MacBook Air instead of 171%.
- The guide was tried on one Mac with macOS 27.3, before its last small changes. Not tested yet: other versions of macOS, and on Windows the microphone page, saving a key and the window with Claude Code. On the Mac, the whole app with the change to the text reader.

## 0.7.3
- **Safety fix, please update.** On a Mac with Accessibility or Screen Recording missing, the bar asked for the permission and its text field was off, but the microphone still worked. What you said went to Claude, and Cky could act, while double Esc, the hotkey and pausing when you type did not work. Every version with Mac support before this one is affected.
- Now nothing is heard, sent to Claude or done until all permissions are there and the stop keys work. If one goes away while Cky runs, the task ends and Cky stays off until you open it again.
- On Windows, the system can drop an app's keyboard listener without telling it. The stop keys could then be gone while Cky went on acting. Every version before this one is affected. Cky now checks before every act that they work, tries to restart them if not, and otherwise stops and says why. This was tested under Wine, not on a real PC.
- On Windows, Cky doesn't act while a program that runs as administrator is in front, because Windows keeps the keys you press there from other apps. Click another window to go on.
- The bar names the right page of the Mac's settings for your macOS version, and has a button that opens it.
- New copies use Claude Sonnet 5.6 with low thinking, which costs less than Opus 5.6. A copy that has been opened before keeps the model in its settings. You can change it there under Claude. The figures for the real Claude in the entries below were measured with Opus 5.6 and low thinking.
- Windows: uninstalling or updating while Cky is open now closes it first. Tested only in part, under Wine.
- The frame that said "Claude sees this" is gone. The eye on the bar still shows when Claude can get pictures, and a click on it turns them off.

## 0.7.2
- Mac: in a box for one line, such as a search box or a form field on a web page, "new line" no longer presses anything, and the bar says why. Tested with stand-ins only. On Windows, it can still submit such a box on a web page.
- "Scratch that" deletes the right amount in Hindi, Thai, Hebrew and Arabic with vowel signs, and with a flag right after another emoji. In 0.7.1 it could delete too much or leave some behind. The count matches Chrome, a Qt text box and, except for emoji, a Windows text box under Wine.
- The self-test works on small screens, skips the microphone check if there is no microphone, and says more when it stops early.

## 0.7.1
- **Fixes "new line" while dictating, which could send your message in 0.7.0.** In a Mac's own text boxes that send on Return, Shift+Enter counted as Return. In some Windows dialogs it pressed the default button. Please update before you dictate.
- On a Mac, "new line" now presses Shift+Option+Enter, which added a line without sending in a native and a web test box. In Windows' own text boxes, Cky checks first, and doesn't press anything if it would press a button. Tested under Wine, not on a real PC.
- "New line" can still submit a search box or form on a web page. Slack, Discord and Messages are untested.
- "Scratch that" deletes exactly what was typed, also with accents and emoji. Before, it could delete some letters too many.
- Long text is typed in small pieces, so that "stop" and Esc twice can still stop it halfway.

## 0.7.0
- Dictation: say "start dictating", and Cky types what you say wherever your cursor is, until you say "stop dictating". "New line", "new paragraph" and "scratch that" work as you go. It runs on your computer without Claude. A new line is Shift+Enter, which in this version could send a message (see 0.7.1).
- "Scratch that" only deletes what Cky just typed, and does nothing if you typed or clicked since.
- After dictating, you can go on with "make that friendlier" or "translate it": Claude gets the dictated text with your next request.
- The bar says "Opening Cky…" until the screen has been read for the first time, and then "Ready".
- The dictation commands are in English only for now. "Stop" ends it in every supported language.

## 0.6.4
- Mac: an API key below its label is also taken out of the text when macOS misreads the label, for example with Cyrillic letters that look like "API". Those letters are now turned into Latin ones, unless one of your languages is written in Cyrillic.
- Mac: if Apple's text reader isn't ready soon after the start, the bar says that reading the screen can be slower for the first minutes.
- The installed app is about 100 MB smaller, because parts that Cky never uses are left out.
- With the real Claude on a Mac, a new scene in a playing video was reported after 1.6 to 2.0 s in three tries. In 0.6.2 it took up to 12.7 s.

## 0.6.3
- Claude notices a new scene in a playing video as soon as it comes, also when that happens while it is still thinking. Before, it could only watch for a fixed time, up to 10 seconds. In 120 made-up videos it found 113 of the scene changes, including all 90 hard cuts, with 6 false alarms in about 10 minutes. In a playing test video, the new scene was ready for Claude after 0.24 s. Slow fades can be missed.
- Passwords, codes and card numbers that can be read on the screen are taken out of the text for Claude: in a field for one, after a label such as "Password:", and right beside or below it. One without a clear label can still be missed.
- When you say something while Claude is watching the screen, it stops watching and listens.
- Switching pictures off while Claude is watching ends that at once, and nothing more is sent.

## 0.6.2
- Add-on for Claude Code: its window no longer keeps a record of the conversations. Your other Claude Code conversations are recorded as before.
- Add-on: what you ask Cky to remember now reaches Claude there too.
- The question before the first picture also says that a password field without a clear label can be missed.
- Mac: the check of the installed parts includes the Mac's own text reader.

## 0.6.1
- Claude can see what words can't describe: photos, charts, drawings, video and things that move. While it works for you, it gets fresh pictures of those parts of the live view, sent when they are new or change. It can also look closer, or watch for some seconds until something changes or stops.
- Pictures go out only during a request, and Cky asks you once before the first. An eye on the bar shows that Claude can see pictures, and a frame on the screen shows which part it got. They are cut to the part that matters and never saved. Places for passwords and card numbers are blanked out, and so is Cky's own bar. "Stop looking at my screen", a click on the eye, or the switch in the settings turns them off.
- With a stand-in for Claude on a test machine, a change on screen reached it in about 0.13 s, and a request with three new pictures started 0.07 s later than one without. Not measured with the live model yet.
- Conversations are no longer recorded on your computer. Until now, Claude Code, which Cky uses to reach Claude, kept a record of each one, with the text that was on the screen. Records made before stay until Claude Code removes them.
- Mac: the screen is read with Apple's own text recognition, about five times as fast on a new page, and with less than half the processor use.
- "Click Contact" clicks that word, also when several links in a row were read as one line.
- "Reset yourself" works when it is heard as "re-sec yourself".

## 0.5.0
- A settings window, behind the gear on the bar or "open your settings": the look, the pointer, microphone, language, speech recognition, Claude's model and account, the keys, opening at sign-in, and everything you taught Cky. Changes count at once, and follow what you ask by voice. Asking before sending, buying or deleting can't be turned off there, and there are always keys that stop Cky.
- Cky can listen in 14 more languages. "Stop" works in each. Other short commands are understood at once in English only and otherwise go to Claude. Not tested with real speech yet.
- A voice from a video or from other people in the room no longer keeps speech recognition busy for seconds: 3 s of mixed voices took 0.7 s instead of 4.9 s on a Mac.

## 0.4.0
- The pointer is now a flat orange dot with a purple edge and a soft glow, without the dark outline. It clicks with its middle.
- Change the pointer while Cky runs: "make your cursor a star", "give the cursor stripes", "make it bigger", "change your click effect to sparks". It shows itself for a moment.
- The bar's background can fade much further, down to 7%. Text and buttons stay solid.
- Drag the bar anywhere, on any screen. It stays there, also after a restart, and comes back into view if that screen is gone.
- When the bar makes room for a click, it goes back afterwards.
- A phrase that you taught Cky can change its look, and comes before Cky's own guess about the same words.
- "Undo that" takes back whatever Cky did last, for up to two minutes: it scrolls back, undoes typing, drops something it just learned, or asks Claude to reverse a task. "Undo" alone is still the undo of the app in front.
- An experimental [add-on for Claude Code](addon/README.md): your own Claude Code can do the thinking, so you don't need an API key. Tested on Linux with a stand-in for Claude, not yet with a real Claude account, on a Mac or on a Windows PC.

## 0.3.0
- Teach Cky your own phrases: "when I say good morning, open Slack and open Chrome".
- Tell it things to remember: "remember that my manager is Priya". "What have you learned?" lists them, and "forget ..." removes them.
- "What can you do?" shows examples in the bar.
- "Talk lighthouse" is taken as "type lighthouse", which is what was said.

## 0.2.1
- Steps now run while Claude is still writing the next ones.
- When a request is finished and the screen proves it, Cky says so at once, without waiting for a second answer from Claude. With a stand-in for Claude at realistic speed, a one-click request took 1.8 s instead of 2.7 s, and one with seven steps 2.1 s instead of 3.7 s. Not measured with the live model yet.

## 0.2.0
- A new look: a rounder bar, dark or light like your system, and an orange and purple pointer.
- Change the look by asking, while it runs: "make yourself bigger", "change your text to What next?", "make yourself blue", "undo that".
- Mac: turning the microphone off could freeze the window. The microphone now runs in a process of its own. Not tested with a real microphone yet.
- Windows: Cky has its own pointer too, so yours stays free. It presses buttons, links and fields without your mouse, and borrows yours for an instant for the rest. Pressing without your mouse has not been tested on a real Windows PC yet.
- Moving your mouse no longer stops the work. Typing in another app pauses it.

## 0.1.20
- The app is now called Cky. Settings from its earlier names carry over.
- Mac: Cky has its own pointer that moves in curves, and tries to leave yours alone. Not proven yet.
- Claude is connected with your own Anthropic API key.
- "Hey Cky, stop" stops at once. "Zoom in" no longer waits 2.5 s for more words.

## 0.1.19
- Mac: the bar no longer disappears behind other apps.
- Very full screens: buttons and tabs are always listed, and Claude is told what was left out.

## 0.1.18
- Works offline after the first start, except for Claude.
- Speech files are kept as plain files, which Windows handles better.

## 0.1.17
- Windows: "switch to" now brings other programs to the front. Tested under Wine.

## 0.1.16
- "Switch to Chrome" and "go back to Slack" go to the open window.

## 0.1.15
- Clicks next to spinners and streaming text settle in about 0.17 s, down from 1.5 s.

## 0.1.14
- Many more commands run without Claude, such as "scroll down three times" and "search YouTube for ...".

## 0.1.13
- Follows the front window to a second display.

## 0.1.12
- A new window full of text is read in about 0.7 s, down from about 0.9 s.

## 0.1.11
- The Windows taskbar and the Mac Dock can be used.

## 0.1.10
- Buttons without a name are listed with their tooltip or the words on them.

## 0.1.9
- Handles a display that is swapped, resized or rescaled.

## 0.1.7 and 0.1.8
- Stopping is more dependable, also while you talk over running work.

## 0.1.2 to 0.1.6
- Reads large text, reads several lines at once, and sends Claude a shorter description of the screen.

## 0.1.1
- From the last word to text in about 0.44 s, down from 1.17 s, with synthetic speech.

## 0.1.0
- First version.
