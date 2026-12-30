"""Shows emoji names in braille by wrapping NVDA's braille translation function."""

import os
from functools import lru_cache

import globalPluginHandler
import globalVars
import languageHandler
import louisHelper
from logHandler import log

from . import names

louis = louisHelper.louis


@lru_cache(maxsize=8)
def _namesForTable(table):
	language = louisHelper.getTableLanguage(table) or languageHandler.getLanguage()
	return names.loadNames(os.path.join(globalVars.appDir, "locale"), language)


# A permanently unassigned character, so no braille table defines it.
_UNKNOWN = "\U000ffffe"


@lru_cache(maxsize=8192)
def _cells(tables, ch):
	return louis.translate(list(tables), ch, mode=louis.dotsIO | louis.noUndefined)[0]


def _isUndefined(tables, ch):
	# Depending on the table, unknown characters give nothing, a blank or a fixed sign.
	return _cells(tables, ch) == _cells(tables, _UNKNOWN)


def _prepare(tableList, inbuf):
	if inbuf.isascii():
		return None
	tables = tuple(tableList)
	return names.substitute(inbuf, _namesForTable(tables[0]), lambda ch: _isUndefined(tables, ch))


def makeTranslate(original):
	def translate(tableList, inbuf, typeform=None, cursorPos=None, mode=louisHelper.TranslationMode.NONE):
		result = None
		try:
			inbuf = inbuf.replace("\0", "")
			result = _prepare(tableList, inbuf)
		except Exception:
			log.exception("Could not look up emoji names for braille")
		if not result or not result[0]:
			return original(tableList, inbuf, typeform=typeform, cursorPos=cursorPos, mode=mode)
		text, oldToNew, newToOld = result
		last = len(text) - 1
		if typeform is not None:
			typeform = [typeform[old] if old < len(typeform) else 0 for old in newToOld]
		if cursorPos is not None:
			cursorPos = min(oldToNew[cursorPos], last) if cursorPos < len(oldToNew) else len(text)
		cells, cellToNew, newToCell, cellCursor = original(
			tableList, text, typeform=typeform, cursorPos=cursorPos, mode=mode
		)
		cellToOld = [newToOld[min(p, last)] for p in cellToNew]
		oldToCell = [newToCell[min(p, last)] for p in oldToNew]
		return cells, cellToOld, oldToCell, cellCursor

	return translate


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	def __init__(self):
		super().__init__()
		self._original = louisHelper.translate
		self._replacement = makeTranslate(self._original)
		louisHelper.translate = self._replacement

	def terminate(self):
		# Leave it alone if another add-on has wrapped the function since.
		if louisHelper.translate is self._replacement:
			louisHelper.translate = self._original
		super().terminate()
