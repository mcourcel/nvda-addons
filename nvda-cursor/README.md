# NVDA cursor for NVDA

[Download version 0.2.0](https://github.com/mcourcel/nvda-addons/releases/download/nvda-cursor-0.2.0/nvdaCursor-0.2.0.nvda-addon). It needs NVDA 2026.3.

This add-on reviews the whole window as lines of text, from top to bottom, the way the JAWS cursor does. You do not have to move from object to object. It is made for the desktop keyboard layout, with Num Lock off.

## Switching cursors

- Numpad Minus: NVDA cursor. The mouse follows it
- Numpad Minus twice quickly: invisible cursor. The mouse stays where it is
- Numpad Plus: back to the PC cursor
- NVDA+Numpad Minus: bring the NVDA cursor to the PC cursor
- NVDA+Numpad Plus: bring the PC cursor to the NVDA cursor

Opening a menu or moving to another window also goes back to the PC cursor.

## While the NVDA or invisible cursor is on

The arrow keys and the numpad arrows do the same thing.

- Up and Down Arrow: prior and next line
- Left and Right Arrow: prior and next character
- Control+Left and Control+Right Arrow: prior and next word
- Home and End: start and end of the line
- Page Up and Page Down: top and bottom of the window
- NVDA+Up Arrow: say line. Twice spells it
- NVDA+Numpad 5: say word. Twice spells it
- Numpad 5: say character. Twice says it phonetically
- NVDA+Down Arrow: read from here to the bottom
- NVDA+Home and NVDA+Page Up: say to the cursor, and from the cursor, on this line
- Numpad Slash: left click at the cursor
- Numpad Star: right click at the cursor
- Alt+Delete: say which cursor is on and where it is

All other keys go to the program as usual.

## Braille

- While the NVDA or invisible cursor is on, the display shows the line it is on, with the braille cursor at the same letter.
- Panning past the end of a line goes on to the next line, and panning back past the start goes to the prior one.
- A routing button moves the cursor to that letter. Pressed again at the same letter, it left clicks there.

## Good to know

- Numpad Plus no longer starts NVDA's say all in review. NVDA+Down Arrow still reads everything with the PC cursor.
- With the PC cursor on, the numpad keys do what NVDA normally does with them.
- Only what is visible in the window is read. Scroll to see more.
- Password fields are skipped.
- Where a program only gives the position of a whole control, the position of each letter in it is an estimate.
- Very full windows may not be read completely in the time allowed. Alt+Delete tells you when that happened.

## Building and testing

`python build.py` makes the add-on file. For a rehearsal on Windows without starting NVDA, open the test window with `python tests/test_window.py 60`, and within that minute run `python tests/rehearse.py`. It uses the NVDA installed in Program Files. The mouse and clicks are only recorded.
