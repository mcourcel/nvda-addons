# The line under the NVDA cursor, shown on the braille display for as long as the cursor is on.

import braille
import config
from config.configFlags import BrailleMode
from braille.regions.base import Region
from logHandler import log


class CursorRegion(Region):
	"""One line of the window, with the braille cursor where the NVDA cursor is."""

	focusToHardLeft = True

	def __init__(self, plugin, text, columns, column):
		super().__init__()
		self.plugin = plugin
		#: NVDA compares this with the object that has the focus.  It must never match.
		self.obj = object()
		self.rawText = text
		#: For each letter shown, the column of the line it belongs to.
		self.columns = columns
		self.cursorPos = columns.index(column) if column in columns else None

	def routeTo(self, braillePos):
		if 0 <= braillePos < len(self.brailleToRawPos):
			raw = min(self.brailleToRawPos[braillePos], len(self.columns) - 1)
			self.plugin.brailleRoute(self.columns[raw])

	def nextLine(self):
		self.plugin.brailleLine(1)

	def previousLine(self, start=False):
		self.plugin.brailleLine(-1, atEnd=not start)


def _ready():
	handler = braille.handler
	return (
		handler
		and handler.enabled
		and config.conf["braille"]["mode"] != BrailleMode.SPEECH_OUTPUT.value
	)


def _current():
	regions = braille.handler.mainBuffer.regions
	return regions[-1] if regions and isinstance(regions[-1], CursorRegion) else None


def show(plugin, line, column, moved=True):
	"""Put the line on the display.  moved is False when only the picture of the window was renewed."""
	try:
		if not _ready():
			return
		text, columns = line.brailleText
		region = CursorRegion(plugin, text, columns, column)
		old = _current()
		if not moved and old and (old.rawText, old.cursorPos) == (text, region.cursorPos):
			# Nothing changed, so leave the display where the reader has panned it.
			return
		handler = braille.handler
		if moved and handler.buffer is handler.messageBuffer:
			handler._dismissMessage(shouldUpdate=False)
		region.update()
		handler._doNewObject([region])
	except Exception:
		log.error("jawsStyleCursor: could not show the line in braille", exc_info=True)


def release():
	"""Give the display back to whatever NVDA would normally show."""
	try:
		if _ready() and _current():
			braille.handler.initialDisplay()
	except Exception:
		log.error("jawsStyleCursor: could not give the braille display back", exc_info=True)
