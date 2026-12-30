"""A dictionary for the braille display, applied just before text is translated to braille."""

import os

import braille
import braille.input
import config
import controlTypes
import globalPluginHandler
import globalVars
import gui
import wx
from braille.constants import SELECTION_SHAPE
from braille.regions.base import Region
from braille.regions.textInfo import CursorManagerRegion, ReviewTextInfoRegion, TextInfoRegion
from logHandler import log
from NVDAState import WritePaths
from scriptHandler import script
from speechDictHandler.types import EntryType, SpeechDict

from . import engine
from .dialogs import BrailleDictionaryDialog

SECTION = "brailleDictionary"
CATEGORY = "Braille dictionary"

dictionary = SpeechDict()


def _isEditing(region):
	"""Whether the region shows text the user could be typing in."""
	if not isinstance(region, TextInfoRegion) or isinstance(region, CursorManagerRegion):
		return False
	states = region.obj.states
	if controlTypes.State.READONLY in states:
		return False
	if isinstance(region, ReviewTextInfoRegion):
		# The review cursor can be on any object, not only those with a caret.
		return controlTypes.State.EDITABLE in states or region.obj.role in (
			controlTypes.Role.EDITABLETEXT,
			controlTypes.Role.DOCUMENT,
			controlTypes.Role.TERMINAL,
		)
	return True


def _shouldApply(region):
	# NVDA clears this flag while a dictionary dialog is open, so entries show as they were typed.
	if not dictionary or not region.rawText or not globalVars.speechDictionaryProcessing:
		return False
	if isinstance(region, TextInfoRegion) and braille.input.handler.untranslatedBraille:
		# NVDA needs exact positions for braille that is still being typed.
		return False
	return config.conf[SECTION]["inEditFields"] or not _isEditing(region)


def applyDictionary(text):
	result = engine.Result(text)
	for entry in dictionary:
		if engine.formatDots(entry.replacement):
			expand = lambda m, r=engine.hold(entry.replacement): r  # noqa: E731
		elif entry.type == EntryType.REGEXP:
			expand = lambda m, r=entry.replacement: m.expand(r)  # noqa: E731
		else:
			expand = lambda m, r=entry.replacement: r  # noqa: E731
		try:
			result.apply(entry.compiled, expand)
		except Exception:
			log.exception(f"Braille dictionary entry failed: {entry.pattern!r}")
	return result


def _insertDots(region, runs):
	cells, cellToText, moved = engine.insertDots(region.brailleCells, region.brailleToRawPos, runs)
	region.brailleCells = cells
	region.brailleToRawPos = cellToText
	region.rawToBraillePos = [moved[min(p, len(moved) - 1)] for p in region.rawToBraillePos]
	if region.brailleCursorPos is not None:
		region.brailleCursorPos = moved[min(region.brailleCursorPos, len(moved) - 1)]
	if region.selectionStart is None or region.selectionEnd is None:
		return
	if region.brailleSelectionStart is None or region.brailleSelectionEnd is None:
		return
	region.brailleSelectionStart = moved[min(region.brailleSelectionStart, len(moved) - 1)]
	region.brailleSelectionEnd = moved[min(region.brailleSelectionEnd, len(moved) - 1)]
	# NVDA marked the placeholder, so mark the dots that took its place.
	for pos in range(region.brailleSelectionStart, region.brailleSelectionEnd):
		if cellToText[pos] in runs:
			cells[pos] |= SELECTION_SHAPE


def _updateWith(region, result, original):
	"""Translate the changed text, then put the real text back and point all positions at it."""
	fields = ("rawText", "rawTextTypeforms", "cursorPos", "selectionStart", "selectionEnd")
	saved = {name: getattr(region, name) for name in fields}
	runs = result.takeDots()
	text, newToOld = result.text, result.newToOld
	if not text:
		# Nothing left. A blank keeps the cursor and routing valid.
		text, newToOld = " ", [0]
	size = len(saved["rawText"])
	last = len(text) - 1
	try:
		region.rawText = text
		forms = saved["rawTextTypeforms"]
		if forms is not None:
			region.rawTextTypeforms = [forms[p] if p < len(forms) else 0 for p in newToOld]
		if saved["cursorPos"] is not None:
			region.cursorPos = min(result.starts[min(saved["cursorPos"], size)], last)
		if saved["selectionStart"] is not None:
			region.selectionStart = result.starts[min(saved["selectionStart"], size)]
		if saved["selectionEnd"] is not None:
			region.selectionEnd = result.ends[min(saved["selectionEnd"], size)]
		original(region)
		if runs:
			_insertDots(region, runs)
		region.brailleToRawPos = [newToOld[min(p, last)] for p in region.brailleToRawPos]
		cells = region.rawToBraillePos
		region.rawToBraillePos = [cells[min(p, last)] for p in result.starts[:size]]
	finally:
		for name, value in saved.items():
			setattr(region, name, value)


def makeUpdate(original):
	def update(self):
		result = None
		try:
			if _shouldApply(self):
				result = applyDictionary(self.rawText)
		except Exception:
			log.exception("Could not apply the braille dictionary")
		if result is None or not result.changed:
			return original(self)
		try:
			_updateWith(self, result, original)
		except Exception:
			log.exception("Could not show braille dictionary replacements")
			original(self)

	return update


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = CATEGORY

	def __init__(self):
		super().__init__()
		config.conf.spec[SECTION] = {"inEditFields": "boolean(default=false)"}
		dictionary.load(os.path.join(WritePaths.configDir, "brailleDicts", "default.dic"))
		self._original = Region.update
		self._replacement = makeUpdate(self._original)
		Region.update = self._replacement
		self._menuItem = None
		if not globalVars.appArgs.secure:
			icon = gui.mainFrame.sysTrayIcon
			self._menuItem = icon.preferencesMenu.Append(wx.ID_ANY, "&Braille dictionary...")
			icon.Bind(wx.EVT_MENU, self.onOpen, self._menuItem)

	def onOpen(self, evt):
		gui.mainFrame.popupSettingsDialog(BrailleDictionaryDialog, dictionary, SECTION)

	@script(description="Opens the braille dictionary")
	def script_openDictionary(self, gesture):
		if not globalVars.appArgs.secure:
			wx.CallAfter(self.onOpen, None)

	def terminate(self):
		# Leave it alone if another add-on has wrapped the function since.
		if Region.update is self._replacement:
			Region.update = self._original
		dictionary.clear()
		if self._menuItem:
			try:
				gui.mainFrame.sysTrayIcon.preferencesMenu.Remove(self._menuItem)
			except Exception:
				log.debugWarning("Could not remove the braille dictionary menu item", exc_info=True)
		super().terminate()
