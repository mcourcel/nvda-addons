# Label Guess for NVDA

[Download version 0.1.2](https://github.com/mcourcel/nvda-addons/releases/download/label-guess-0.1.2/labelGuess-0.1.2.nvda-addon). It is tested with NVDA 2026.3.

Some web pages have check boxes, radio buttons, edit fields and combo boxes with no label, so NVDA only says something like "radio button". This add-on speaks the text beside the control as its label, the way JAWS does.

It works when you move to a control with quick navigation, such as F, R, X or E, or with Tab, and in focus mode. For check boxes and radio buttons it looks at the text after the control first, then before. For edit fields and combo boxes it looks at the text before.

Controls that already have a label are left alone. There are no settings or keys. A label is a guess, so on some pages it can be the wrong text.

## Building and testing

`python build.py` makes the add-on file. `python tests/test_guess.py` runs the tests on Windows, using the NVDA installed in Program Files, without starting NVDA.
