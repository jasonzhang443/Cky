# Privacy

- The text on the display that has your front window is sent to Claude with each request that goes to Claude. Close anything private first.
- When you ask Claude to rewrite, translate or explain what you have selected, it gets all of the selected text, also the part you have to scroll to.
- **Pictures go to Claude only if you say yes.** Cky asks once, before the first one. Then, while Claude works on a request, it gets pictures of the photos, charts, drawings, video and moving things on that display when they are new or change. It can also ask for any other part, or the whole display, and watch for up to 10 seconds. Outside a request, nothing is sent.
- A small eye stands on the bar for as long as Claude can get pictures. It doesn't show which part is sent. Click it to turn them off.
- **To turn pictures off,** say "stop looking at my screen", or use the switch under Claude in the settings. Claude then gets text only.
- **Password and card fields are blanked out in pictures, but this can miss some.** Cky finds them by their labels and by the type of field, so one without a clear label can be sent. One that can be read on the screen is also taken out of the text, by the same labels and with the same limits. Keep passwords, codes and card numbers off the screen while Claude works. Cky's own bar is blanked out too.
- Sound never leaves your computer.
- When you ask "Am I online?", Cky opens an empty connection to Anthropic and to Google, to see if they answer. Like any website, they can see your internet address. Nothing you said and nothing on your screen is sent along.
- Cky saves no pictures and no conversations. It keeps a log of how long things took, and what you taught it. Anthropic handles what is sent to Claude under [its own terms](https://code.claude.com/docs/en/data-usage).
- **Texts you save by name**, such as your address, stay in a file on your computer (`snippets.json` in Cky's folder), unprotected like any other file of yours. Claude is not given that file. If a saved text is on the screen while Claude works, it sees it like everything else there.
- **Notes you take by voice**, and the title and address of pages you save for later, stay in a file on your computer too (`notes.json` in Cky's folder), just as unprotected. Claude is not given them, but sees a note that is on the screen while it works.
- **If you used a version before 0.6.0:** Claude Code, which Cky uses to reach Claude, kept a record of each conversation on your computer, with the text that was on the screen. No new ones are made. To remove the old ones, close Cky and delete the folder `claude/projects` inside [Cky's settings folder](guide.md#settings).
- With the [Claude Code add-on](../addon/README.md), Claude gets no pictures, and the window that Cky opens keeps no records of the conversations. Versions before 0.6.2 could keep them, and [the add-on's page](../addon/README.md) says where they are.
