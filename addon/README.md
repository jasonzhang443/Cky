# Use Cky with your own Claude Code

> **Experimental.** See [what has been tested](#what-has-been-tested). Cky is an independent project, and Anthropic has not reviewed or approved this add-on.

If you use [Claude Code](https://code.claude.com/docs/en/overview), it can do the thinking for Cky, so you don't need an API key. It counts toward whatever plan or account your Claude Code is signed in with. You keep Cky's voice, screen reading and pointer.

Cky does not sign you in, and never sees your account. You install Claude Code from Anthropic and sign in there as usual. Cky then joins it as an add-on.

## Set it up once

1. [Install Claude Code](https://code.claude.com/docs/en/setup), run `claude` in a terminal and sign in.
2. Start Cky once, as described in [Get started](../README.md#get-started), and give it the permissions it asks for. The first start also sets up the `.venv` folder that the commands below use.

## Start it

1. Start Cky as usual and leave it open.
2. Open a second terminal window in this repository's folder and run:

   - **Mac:** `.venv/bin/python -m cky.addon --start`
   - **Windows:** `.venv\Scripts\python -m cky.addon --start`

If you built the installed app yourself with the scripts in `packaging`, use **Cky with Claude Code** in the Windows Start menu, or on a Mac paste this into Terminal: `/Applications/Cky.app/Contents/MacOS/Cky -m cky.addon --start`

Claude Code opens in a terminal window. The first time, it asks whether you trust the empty folder it starts in. Every time, it asks you to confirm a "development channel": [channels](https://code.claude.com/docs/en/channels) let an add-on hand messages to Claude, they are still a preview, and Cky is not on Anthropic's approved list. Cky says when it is connected. Keep the window open while you use Cky. Close it to stop using Claude Code.

On a Team or Enterprise plan, an owner has to turn channels on first.

## Good to know

- For that window, Claude Code's own tools, such as running commands and editing files, are switched off. Claude can use only Cky's tools. Cky still asks you before Claude sends, buys or permanently deletes something.
- Stop works at once: Cky refuses anything Claude still tries for the stopped request.
- The text on your screen goes to Claude with each request, as in the rest of Cky. Pictures don't: Claude can't see photos, charts or drawings through the add-on.
- Claude Code normally [keeps a record of each conversation](https://code.claude.com/docs/en/data-usage) on your computer. For the window that `--start` or the Start menu opens, that is switched off, because the records would include the text on your screen. Your other Claude Code conversations are recorded as before.
- In earlier versions of the add-on it was not switched off. Records from then are in `~/.claude/projects`, in the folder whose name ends in `Cky-claude-code`. Claude Code removes them after 30 days, unless you changed that. You can also delete that folder yourself.

## What has been tested

Tested on Linux: the real Claude Code with a stand-in for Claude, from a request to the click and the answer, and stopping, adding to a request and closing the window. Not tested yet: a real Claude account, a Mac, and a Windows PC. Speed with the real Claude is not measured.
