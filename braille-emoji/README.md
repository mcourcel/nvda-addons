# Braille emoji names for NVDA

[Download version 0.1.0](https://github.com/mcourcel/nvda-addons/releases/download/braille-emoji-0.1.0/brailleEmojiNames-0.1.0.nvda-addon). It needs NVDA 2026.3.

Emojis appear in braille by name, for example "hot beverage" or "police car light", using the same names NVDA speaks. They are translated with your chosen braille table, in that table's language when NVDA has names for it.

Only characters your braille table does not know are changed. There are no settings or keys. To go back to the codes, disable the add-on in the Add-on Store.

## Building and testing

`python build.py` makes the add-on file. `python tests/test_real_liblouis.py` runs the tests on Windows, using the NVDA installed in Program Files, without starting NVDA.
