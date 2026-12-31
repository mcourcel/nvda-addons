# Shortcut Finder for NVDA

[Download version 1.0](https://github.com/mcourcel/nvda-addons/releases/download/shortcut-finder-1.0/shortcutFinder-1.0.nvda-addon). It is tested with NVDA 2026.3.

Finds which NVDA command uses a keyboard shortcut, and takes you to it in the Input Gestures dialog so you can change or remove it.

## How to use it

1. Go to the program where the shortcut gets in your way. NVDA only lists the commands that apply there.
2. Press NVDA+Alt+G, then the shortcut to find. The shortcut itself does nothing this time.
3. Input Gestures opens on that shortcut, showing only the commands that use it. NVDA says the name and category of the command.
4. Press Delete to remove the shortcut, or use the Change or Remove button. Then choose OK to save, or press Escape to leave everything as it was.

## Good to know

- If several commands use the shortcut, you start on the one that actually runs. Type in the filter box to search all commands again.
- Some add-ons have shortcuts that Input Gestures does not list. Shortcut Finder names the add-on and offers to remove the shortcut.
- To undo a removal, search for the same shortcut again. If no other NVDA command uses it there, you are offered to put it back.
- Escape cancels the search, so you cannot look up Escape itself. The search also ends after 15 seconds.
- You can change NVDA+Alt+G in Input Gestures, in the Shortcut Finder category.

## Building and testing

`python build.py` makes the add-on file. `python tests/test_finder.py <folder>` runs the tests on Windows without showing a window. It needs wxPython, and a folder holding `inputCore.py` and `gui/inputGestures.py` from the NVDA source, side by side.
