# NVDA cursor: a screen reviewing cursor that behaves like the JAWS cursor.
# Reviews the whole foreground window as lines of text, with the mouse following along.

import functools
import queue
import threading
import time

import api
import comtypes
import comtypes.client
import config
import controlTypes
import globalPluginHandler
import mouseHandler
import queueHandler
import speech
import textInfos
import ui
import winUser
import wx
from comInterfaces import UIAutomationClient as UIA
from ctypes import byref
from ctypes.wintypes import RECT
from logHandler import log
from scriptHandler import getLastScriptRepeatCount, script
from winBindings import user32

from . import brailleLine
from .collector import Collector
from .screenModel import Screen, Segment, cleanText, mergeExtra

CATEGORY = "NVDA cursor"
NVDA, INVISIBLE = "NVDA cursor", "Invisible cursor"

#: How old, in seconds, the picture of the window may be before a key press asks for a new one.
MAX_AGE = 1.5
#: How long, in milliseconds, a key press waits for the new picture before using the old one.
WAIT_WITH_OLD = 250
#: The same when there is no picture yet.
WAIT_WITHOUT = 4000
#: Windows of these kinds never draw in the way the display model can see.
NO_DISPLAY_MODEL = ("Chrome_WidgetWin", "Mozilla", "ApplicationFrame", "Windows.UI", "CASCADIA", "WinUI")

MENU_ROLES = {
	controlTypes.Role.MENU,
	controlTypes.Role.POPUPMENU,
	controlTypes.Role.MENUITEM,
	controlTypes.Role.CHECKMENUITEM,
	controlTypes.Role.RADIOMENUITEM,
}

#: Keys that belong to the cursor only while it is on.
CURSOR_KEYS = {
	"priorLine": ("upArrow", "numpad8"),
	"nextLine": ("downArrow", "numpad2"),
	"priorCharacter": ("leftArrow", "numpad4"),
	"nextCharacter": ("rightArrow", "numpad6"),
	"priorWord": ("control+leftArrow", "control+numpad4"),
	"nextWord": ("control+rightArrow", "control+numpad6"),
	"lineStart": ("home", "numpad7"),
	"lineEnd": ("end", "numpad1"),
	"windowTop": ("pageUp", "numpad9", "control+home", "control+numpad7"),
	"windowBottom": ("pageDown", "numpad3", "control+end", "control+numpad1"),
	"sayLine": ("NVDA+upArrow", "NVDA+numpad8"),
	"sayAll": ("NVDA+downArrow", "NVDA+numpad2"),
	"sayCharacter": ("numpad5",),
	"sayWord": ("NVDA+numpad5",),
	"sayToCursor": ("NVDA+home", "NVDA+numpad7"),
	"sayFromCursor": ("NVDA+pageUp", "NVDA+numpad9"),
	"sayCursor": ("alt+delete", "alt+numpadDelete"),
	"leftClick": ("numpadDivide", "shift+numpadDivide", "control+numpadDivide"),
	"rightClick": ("numpadMultiply", "control+numpadMultiply"),
}


def _normalize(key):
	return "kb:" + "+".join(sorted(key.lower().split("+")))


KEY_MAP = {_normalize(key): name for name, keys in CURSOR_KEYS.items() for key in keys}


def _windowRect(hwnd):
	rect = RECT()
	user32.GetWindowRect(hwnd, byref(rect))
	return rect.left, rect.top, rect.right, rect.bottom


class Reader(threading.Thread):
	"""Reads windows on a thread of its own, so a slow program cannot freeze NVDA."""

	def __init__(self):
		super().__init__(name="jawsStyleCursor.Reader", daemon=True)
		self.jobs = queue.Queue()

	def run(self):
		comtypes.CoInitializeEx(comtypes.COINIT_MULTITHREADED)
		collector = None
		while True:
			job = self.jobs.get()
			if job is None:
				break
			hwnd, bounds, started, done = job
			segments, complete = [], False
			try:
				if collector is None:
					collector = Collector(UIA, comtypes.client.CreateObject)
				segments, complete = collector.collect(hwnd, bounds)
			except Exception:
				log.debugWarning("jawsStyleCursor: could not read the window", exc_info=True)
			wx.CallAfter(done, hwnd, segments, complete, started)
		del collector
		comtypes.CoUninitialize()


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = CATEGORY

	def __init__(self):
		super().__init__()
		self.mode = None
		self.hwnd = 0
		self.screen = None
		self.pos = None
		#: Where the cursor is on the screen, kept so it stays put when the window is read again.
		self.anchor = (0, 0)
		#: The column that Up and Down try to keep.
		self.column = 0
		self.invisibleSpot = None
		self.pending = []
		self.timer = None
		self.busy = False
		self.notBefore = 0
		self.ownMouseMove = 0
		self.noDisplayModel = set()
		self.reader = Reader()
		self.reader.start()

	def terminate(self):
		self.mode = None
		if self.timer:
			self.timer.Stop()
		self.reader.jobs.put(None)
		super().terminate()

	# ---------------------------------------------------------------- switching

	def getScript(self, gesture):
		# This can run on the keyboard hook's thread, so it only does quick and safe things.
		if self.mode:
			if winUser.getForegroundWindow() != self.hwnd:
				queueHandler.queueFunction(queueHandler.eventQueue, self._leave)
			else:
				for identifier in gesture.normalizedIdentifiers:
					name = KEY_MAP.get(identifier)
					if name:
						return getattr(self, "script_" + name)
		return super().getScript(gesture)

	def _enter(self, mode, spot=None):
		hwnd = winUser.getForegroundWindow()
		if hwnd != self.hwnd:
			self.screen = None
		if self.mode == INVISIBLE:
			self.invisibleSpot = (self.hwnd, self.anchor)
		self._dropPending()
		self.mode, self.hwnd, self.pos = mode, hwnd, None
		left, top, right, bottom = _windowRect(hwnd)
		if spot is None and mode == INVISIBLE and self.invisibleSpot and self.invisibleSpot[0] == hwnd:
			spot = self.invisibleSpot[1]
		if spot is None:
			spot = winUser.getCursorPos()
		if not (left <= spot[0] < right and top <= spot[1] < bottom):
			spot = (left, top)
		self.anchor = (int(spot[0]), int(spot[1]))
		self.column = self.anchor[0]
		if self.screen:
			self.pos = self.screen.nearest(*self.anchor)
			self._showBraille()
		self._refresh()

	def _leave(self, announce=True):
		if not self.mode:
			return
		if self.mode == INVISIBLE:
			self.invisibleSpot = (self.hwnd, self.anchor)
		self.mode = None
		self._dropPending()
		if announce:
			speech.speakMessage("PC cursor")
		brailleLine.release()

	def event_foreground(self, obj, nextHandler):
		if self.mode and winUser.getForegroundWindow() != self.hwnd:
			self._leave()
		nextHandler()

	def event_gainFocus(self, obj, nextHandler):
		# A menu needs the arrow keys for itself.
		if self.mode and obj.role in MENU_ROLES:
			self._leave()
		nextHandler()
		# NVDA has just put the focus on the braille display, but the cursor is still being used.
		self._showBraille(moved=False)

	def event_caret(self, obj, nextHandler):
		nextHandler()
		self._showBraille(moved=False)

	def event_mouseMove(self, obj, nextHandler, x=None, y=None):
		# The cursor has already spoken, so NVDA must not also read what the mouse landed on.
		if self.mode and time.monotonic() - self.ownMouseMove < 0.5:
			return
		nextHandler()

	# ---------------------------------------------------------------- reading the window

	def _refresh(self):
		if self.busy or not self.mode:
			return
		self.busy = True
		self.reader.jobs.put((self.hwnd, _windowRect(self.hwnd), time.monotonic(), self._arrived))

	def _arrived(self, hwnd, segments, complete, started):
		self.busy = False
		if not self.mode:
			return
		if hwnd != self.hwnd or started < self.notBefore:
			self._refresh()
			return
		screen = Screen(hwnd, mergeExtra(segments, self._displayModel(hwnd)), complete)
		screen.time = started
		# An empty result from a program that was busy must not wipe out a good one.
		if screen or not self.screen:
			self.screen = screen
			self.pos = screen.nearest(*self.anchor) if screen else None
			self._showBraille(moved=False)
		self._flush()

	def _displayModel(self, hwnd):
		"""Text that older programs draw themselves, which they do not report as controls."""
		if hwnd in self.noDisplayModel:
			return []
		started = time.monotonic()
		result = []
		try:
			if winUser.getClassName(hwnd).startswith(NO_DISPLAY_MODEL):
				self.noDisplayModel.add(hwnd)
				return []
			obj = api.getForegroundObject()
			if obj.windowHandle != hwnd or not obj.appModule.helperLocalBindingHandle:
				return []
			import displayModel

			info = displayModel.DisplayModelTextInfo(obj, textInfos.POSITION_ALL)
			_fields, rects, lineEnds, _chunks = info._storyFieldsAndRects
			text = info._getStoryText()
			if len(text) != len(rects):
				return []
			start = 0
			for end in lineEnds:
				result.extend(self._pieces(text[start:end], rects[start:end], hwnd))
				start = end
		except Exception:
			log.debugWarning("jawsStyleCursor: display model failed", exc_info=True)
			self.noDisplayModel.add(hwnd)
		if time.monotonic() - started > 0.2:
			self.noDisplayModel.add(hwnd)
		return result

	@staticmethod
	def _pieces(text, rects, hwnd):
		"""Cut one drawn line where there is a wide gap, so each column can be judged by itself."""
		pieces, current = [], []
		for char, rect in zip(text, rects):
			if current and rect.left - current[-1][1].right > 12:
				pieces.append(current)
				current = []
			current.append((char, rect))
		pieces.append(current)
		for piece in pieces:
			while piece and piece[0][0].isspace():
				piece.pop(0)
			while piece and piece[-1][0].isspace():
				piece.pop()
			if not piece:
				continue
			boxes = [r.toPhysical(hwnd) for _c, r in piece]
			words = "".join(c for c, _r in piece)
			yield Segment(
				cleanText(words),
				(
					min(b.left for b in boxes), min(b.top for b in boxes),
					max(b.right for b in boxes), max(b.bottom for b in boxes),
				),
				xs=[(b.left + b.right) // 2 for b in boxes],
				exact=True,
			)

	# ---------------------------------------------------------------- doing things in turn

	def _do(self, action):
		"""Run action once there is a recent enough picture of the window."""
		if not self.mode:
			self._enter(NVDA)
		if winUser.getForegroundWindow() != self.hwnd:
			self._leave()
			return
		self.pending.append(action)
		screen = self.screen
		if screen and screen.time >= self.notBefore and time.monotonic() - screen.time < MAX_AGE:
			self._flush()
			return
		self._refresh()
		if not self.timer:
			self.timer = wx.CallLater(WAIT_WITH_OLD if screen else WAIT_WITHOUT, self._flush)

	def _dropPending(self):
		self.pending = []
		if self.timer:
			self.timer.Stop()
			self.timer = None

	def _flush(self):
		actions = self.pending
		self._dropPending()
		if not actions or not self.mode:
			return
		if not self.screen or self.pos is None:
			ui.message("No text found in this window")
			return
		for i, action in enumerate(actions):
			# When keys were pressed faster than the window could be read, only the last one speaks.
			action(i == len(actions) - 1)

	# ---------------------------------------------------------------- moving and speaking

	def _goTo(self, pos, keepColumn=False):
		self.pos = pos
		line = self.screen.lines[pos[0]]
		self.anchor = (line.xs[pos[1]], line.y)
		if not keepColumn:
			self.column = self.anchor[0]
		if self.mode == NVDA:
			self._moveMouse(*self.screen.point(pos))

	def _showBraille(self, moved=True):
		if self.mode and self.screen and self.pos is not None:
			brailleLine.show(self, self._line, self.pos[1], moved)

	def brailleLine(self, delta, atEnd=False):
		"""The display was panned past the end, or the start, of the line."""

		def action(speak):
			index = self.pos[0] + delta
			if not 0 <= index < len(self.screen.lines):
				return
			self._goTo((index, len(self.screen.lines[index].text) - 1 if atEnd else 0))
			self._showBraille()
			if speak and config.conf["braille"]["speakOnNavigatingByUnit"]:
				self._sayLine()

		self._do(action)

	def brailleRoute(self, column):
		"""A routing button was pressed: go to that letter, or click if the cursor is already there."""
		if self.pos is not None and column == self.pos[1]:
			self._click("Left click", mouseHandler.doPrimaryClick)
			return

		def action(speak):
			self._goTo((self.pos[0], min(column, len(self._line.text) - 1)))
			self._showBraille()
			if speak and config.conf["braille"]["speakOnRouting"]:
				self._sayCharacter()

		self._do(action)

	def _moveMouse(self, x, y):
		self.ownMouseMove = time.monotonic()
		with mouseHandler.ignoreInjection():
			winUser.setCursorPos(int(x), int(y))

	@property
	def _line(self):
		return self.screen.lines[self.pos[0]]

	def _say(self, text):
		speech.speakText(text)

	def _sayLine(self):
		self._say(self._line.spoken)

	def _sayWord(self, spell=False):
		start, end = self.screen.wordSpan(self.pos)
		word = self._line.text[start:end]
		if spell:
			speech.speakSpelling(word)
		else:
			self._say(word)

	def _sayCharacter(self):
		speech.speakSpelling(self._line.text[self.pos[1]])

	def _move(self, mover, say, keepColumn=False):
		def action(speak):
			# At an edge the cursor stays where it is and the same thing is read again, as in JAWS.
			self._goTo(mover() or self.pos, keepColumn)
			if speak:
				self._showBraille()
				say()

		self._do(action)

	def _speakOnly(self, say):
		self._do(lambda speak: say() if speak else None)

	# ---------------------------------------------------------------- always available

	@script(
		description="Turns on the NVDA cursor. Pressed twice, turns on the invisible cursor, which leaves the mouse alone",
		gesture="kb:numpadMinus",
	)
	def script_jawsCursor(self, gesture):
		mode = INVISIBLE if getLastScriptRepeatCount() else NVDA
		self._enter(mode)
		speech.speakMessage(mode)

	@script(description="Returns to the PC cursor", gesture="kb:numpadPlus")
	def script_pcCursor(self, gesture):
		self._leave(announce=False)
		speech.speakMessage("PC cursor")

	@script(
		description="Brings the NVDA cursor, or the invisible cursor, to the PC cursor",
		gesture="kb:NVDA+numpadMinus",
	)
	def script_routeToPc(self, gesture):
		mode = self.mode or NVDA
		self._enter(mode, self._pcSpot())
		if mode == NVDA:
			self._moveMouse(*self.anchor)
			speech.speakMessage("Route NVDA to PC")
		else:
			speech.speakMessage("Route invisible to PC")

	def _pcSpot(self):
		try:
			point = api.getCaretPosition().pointAtStart
			if point.x or point.y:
				return point.x, point.y + 4
		except Exception:
			log.debug("jawsStyleCursor: no caret position, using the focus")
		location = api.getFocusObject().location
		if not location:
			return None
		return location.left + min(10, location.width // 2), location.top + min(location.height // 2, 40)

	@script(
		description="Brings the PC cursor to the NVDA cursor, or to the invisible cursor",
		gesture="kb:NVDA+numpadPlus",
	)
	def script_routePcTo(self, gesture):
		if not self.mode:
			ui.message("The NVDA cursor is not on")
			return

		def action(speak):
			name = "invisible" if self.mode == INVISIBLE else "NVDA"
			x, y = self.screen.point(self.pos)
			self._leave(announce=False)
			try:
				worked = self._bringPcTo(x, y)
			except Exception:
				log.debugWarning("jawsStyleCursor: could not move the focus", exc_info=True)
				worked = False
			ui.message(f"Route PC to {name}" if worked else "PC cursor. That item cannot take the focus")

		self._do(action)

	def _bringPcTo(self, x, y):
		obj = api.getDesktopObject().objectFromPoint(x, y)
		if not obj:
			return False
		interceptor = api.getFocusObject().treeInterceptor
		if interceptor and interceptor.isReady and not interceptor.passThrough and obj in interceptor:
			info = interceptor.makeTextInfo(obj)
			info.collapse()
			interceptor.selection = info
			return True
		for _i in range(6):
			if not obj:
				break
			states = obj.states
			if obj.role in (controlTypes.Role.EDITABLETEXT, controlTypes.Role.TERMINAL) or (
				controlTypes.State.EDITABLE in states
			):
				# Only a click puts the caret at the right place in the text.
				self._moveMouse(x, y)
				mouseHandler.doPrimaryClick()
				return True
			if controlTypes.State.FOCUSABLE in states:
				obj.setFocus()
				return True
			obj = obj.parent
		return False

	# ---------------------------------------------------------------- only while the cursor is on

	@script(description="NVDA cursor: prior line")
	def script_priorLine(self, gesture):
		self._move(lambda: self.screen.moveLine(self.pos, -1, self.column), self._sayLine, True)

	@script(description="NVDA cursor: next line")
	def script_nextLine(self, gesture):
		self._move(lambda: self.screen.moveLine(self.pos, 1, self.column), self._sayLine, True)

	@script(description="NVDA cursor: prior character")
	def script_priorCharacter(self, gesture):
		self._move(lambda: self.screen.moveChar(self.pos, -1), self._sayCharacter)

	@script(description="NVDA cursor: next character")
	def script_nextCharacter(self, gesture):
		self._move(lambda: self.screen.moveChar(self.pos, 1), self._sayCharacter)

	@script(description="NVDA cursor: prior word")
	def script_priorWord(self, gesture):
		self._move(lambda: self.screen.moveWord(self.pos, -1), self._sayWord)

	@script(description="NVDA cursor: next word")
	def script_nextWord(self, gesture):
		self._move(lambda: self.screen.moveWord(self.pos, 1), self._sayWord)

	@script(description="NVDA cursor: start of line")
	def script_lineStart(self, gesture):
		self._move(lambda: (self.pos[0], 0), self._sayCharacter)

	@script(description="NVDA cursor: end of line")
	def script_lineEnd(self, gesture):
		self._move(lambda: (self.pos[0], len(self._line.text) - 1), self._sayCharacter)

	@script(description="NVDA cursor: top of window")
	def script_windowTop(self, gesture):
		self._move(lambda: (0, 0), self._sayLine)

	@script(description="NVDA cursor: bottom of window")
	def script_windowBottom(self, gesture):
		self._move(lambda: (len(self.screen.lines) - 1, 0), self._sayLine)

	@script(description="NVDA cursor: say line. Pressed twice, spells it")
	def script_sayLine(self, gesture):
		if getLastScriptRepeatCount():
			self._speakOnly(lambda: speech.speakSpelling(self._line.text))
		else:
			self._speakOnly(self._sayLine)

	@script(description="NVDA cursor: say word. Pressed twice, spells it")
	def script_sayWord(self, gesture):
		self._speakOnly(functools.partial(self._sayWord, bool(getLastScriptRepeatCount())))

	@script(description="NVDA cursor: say character. Pressed twice, says it phonetically")
	def script_sayCharacter(self, gesture):
		phonetic = bool(getLastScriptRepeatCount())
		self._speakOnly(
			lambda: speech.speakSpelling(self._line.text[self.pos[1]], useCharacterDescriptions=phonetic),
		)

	@script(description="NVDA cursor: read from here to the bottom of the window")
	def script_sayAll(self, gesture):
		def say():
			for line in self.screen.lines[self.pos[0]:]:
				speech.speakText(line.spoken)

		self._speakOnly(say)

	@script(description="NVDA cursor: say from the start of the line to the cursor")
	def script_sayToCursor(self, gesture):
		self._speakOnly(lambda: self._say(self._line.text[: self.pos[1] + 1]))

	@script(description="NVDA cursor: say from the cursor to the end of the line")
	def script_sayFromCursor(self, gesture):
		self._speakOnly(lambda: self._say(self._line.text[self.pos[1]:]))

	@script(description="NVDA cursor: say which cursor is on and where it is")
	def script_sayCursor(self, gesture):
		def say():
			x, y = self.screen.point(self.pos)
			part = "" if self.screen.complete else ". Not all of this window could be read"
			ui.message(
				f"{self.mode}, line {self.pos[0] + 1} of {len(self.screen.lines)}, "
				f"column {self.pos[1] + 1}, {x} across, {y} down{part}",
			)

		self._speakOnly(say)

	@script(description="NVDA cursor: left click")
	def script_leftClick(self, gesture):
		self._click("Left click", mouseHandler.doPrimaryClick)

	@script(description="NVDA cursor: right click")
	def script_rightClick(self, gesture):
		self._click("Right click", mouseHandler.doSecondaryClick)

	def _click(self, name, press):
		def action(speak):
			# The invisible cursor leaves the mouse elsewhere, so it is brought over for the click.
			self._moveMouse(*self.screen.point(self.pos))
			speech.speakMessage(name)
			press()
			# What was read before the click no longer counts.
			self.notBefore = time.monotonic() + 0.2
			wx.CallLater(300, self._refresh)

		self._do(action)
