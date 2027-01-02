# Claude Image Describer

Press NVDA+Alt+I on a picture in File Explorer, on the desktop or on a web page, and Claude describes it. NVDA speaks the description.

## What you need

- NVDA 2026.1 or later. Tested with NVDA 2026.3.
- [Claude Code](https://claude.com/claude-code), installed on the same computer and signed in to your own Claude account. The add-on does not contain an account or a key.
- An internet connection.

## How to use it

1. In File Explorer or on the desktop, move to a picture file. On a web page, move to a graphic, for example with G.
2. Press NVDA+Alt+I. NVDA says "Describing", then reads the description, usually after a few seconds.
3. Press it again on the same picture to hear the description again.
4. Press it twice quickly to read the description in a window. Escape closes it.

You can change the shortcut in Input Gestures, in the Claude Image Describer category.

## Good to know

- The picture is sent to Anthropic, the company that makes Claude, through your own account, and counts toward your usage.
- On a web page, the add-on downloads the picture from its address. If it can't, it scrolls to the picture and captures that part of the screen, so stay on the page until the description comes. With the screen curtain on, capturing needs NVDA 2026.3 or later.
- Web pages were tested in Chrome. Edge and Firefox have not been tested.
- Claude can make mistakes, so check anything important another way.

## Building

Run `python build.py` to make the `.nvda-addon` file.
