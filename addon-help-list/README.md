# Add-on Help List for NVDA

[Download version 1.0](https://github.com/mcourcel/nvda-addons/releases/download/addon-help-list-1.0/addonHelpList-1.0.nvda-addon). It is tested with NVDA 2026.3.

Lists the help files of all your installed NVDA add-ons, so you can pick one and read it.

## How to use it

1. Press NVDA+Alt+H from anywhere. You can also open the NVDA menu, then Tools, then Add-on help list.
2. Use the arrow keys to find an add-on, or type the first letter of its name.
3. Press Enter to read its help in your web browser. Escape closes the list.

## Good to know

- The list opens on the help file you read last.
- You get the help in NVDA's language if there is one, then English. If there is only another language, its name comes after the add-on's name.
- Add-ons that are turned off are listed too, with the word disabled.
- Add-ons without a help file are not listed. Press Tab to hear which ones they are.
- You can change NVDA+Alt+H in Input Gestures, in the Add-on Help List category.

## Building and testing

`python build.py` makes the add-on file. `python tests/test_help.py` runs the tests on Windows with the NVDA installed in Program Files and your own installed add-ons, which it only reads. It does not start NVDA.
