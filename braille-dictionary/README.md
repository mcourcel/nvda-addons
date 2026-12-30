# Braille dictionary for NVDA

This works like NVDA's speech dictionary, but for your braille display. Speech is not changed.

[Download version 0.1.0](https://github.com/mcourcel/nvda-addons/releases/download/braille-dictionary-0.1.0/brailleDictionary-0.1.0.nvda-addon). It needs NVDA 2026.3.

## Opening it

Press NVDA+N, then choose Preferences, Braille dictionary. You can also assign a key in Input Gestures, under Braille dictionary.

## Entries

Pattern, comment, case sensitive and type work as they do in the speech dictionary. Entries are applied in order from the top. Leave the replacement empty to hide the text.

For example, the pattern `Recycle Bin` with the replacement `trash` shows "trash" in braille while speech still says "Recycle Bin".

## Exact dots

Type the dots in the replacement field and check "Replacement is braille dots". Put a space between cells: `1-2-4 1-5` and `124 15` mean the same. Use 0 for a blank cell.

## Where you type

Entries are not used in edit fields, documents being edited and terminals, so you always feel the real text there. A check box in the dictionary turns them on in those places.

## Good to know

- Every routing key over a replaced word goes to the start of the original word.
- While a dictionary dialog is open, entries are paused so you can read them as they were typed.

## Building and testing

`python build.py` makes the add-on file. `python tests/test_dictionary.py` runs the tests on Windows, using the modules and braille tables of the NVDA installed in Program Files, without starting NVDA.
