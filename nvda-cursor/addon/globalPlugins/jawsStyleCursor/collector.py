# Reads the visible text of a window, with its position, through UI Automation.
# The UIA interface module is passed in, so this can be tested outside NVDA.
# Everything here must run on one thread that has joined the multithreaded apartment.

import time

from .screenModel import Segment, cleanText, wrapText

# Property ids
P_RECT, P_TYPE, P_NAME = 30001, 30003, 30005
P_CLASS, P_PASSWORD, P_OFFSCREEN = 30012, 30019, 30022
P_HAS_TEXT, P_VALUE, P_RANGE_VALUE, P_TOGGLE = 30040, 30045, 30047, 30086
P_HAS_RANGE, P_HAS_VALUE, P_HAS_TOGGLE = 30033, 30043, 30041
P_SELECTED, P_HAS_SELECTION_ITEM = 30079, 30036
PROPERTIES = (
	P_RECT, P_TYPE, P_NAME, P_CLASS, P_PASSWORD, P_OFFSCREEN, P_HAS_TEXT, P_VALUE,
	P_RANGE_VALUE, P_TOGGLE, P_HAS_RANGE, P_HAS_VALUE, P_HAS_TOGGLE, P_SELECTED, P_HAS_SELECTION_ITEM,
)
TEXT_PATTERN = 10014
SCOPE_ELEMENT, SCOPE_CHILDREN = 1, 2
UNIT_LINE = 3

# Control types
(
	T_BUTTON, _cal, T_CHECKBOX, T_COMBO, T_EDIT, T_LINK, T_IMAGE, T_LISTITEM, T_LIST, _menu, T_MENUBAR,
	T_MENUITEM, T_PROGRESS, T_RADIO, T_SCROLLBAR, T_SLIDER, T_SPINNER, _status, _tab, T_TABITEM, T_TEXT,
	_toolbar, _tooltip, T_TREE, T_TREEITEM, T_CUSTOM, _group, T_THUMB, T_DATAGRID, T_DATAITEM, T_DOCUMENT,
	T_SPLITBUTTON, _window, _pane, _header, T_HEADERITEM, _table, T_TITLEBAR, T_SEPARATOR,
) = range(50000, 50039)

SKIP = {T_SCROLLBAR, T_THUMB, T_SEPARATOR}
#: Controls whose own name is worth reading when nothing inside them had text.
NAMED = {
	T_BUTTON, T_CHECKBOX, T_LINK, T_IMAGE, T_LISTITEM, T_MENUITEM, T_RADIO, T_TABITEM, T_TEXT,
	T_TREEITEM, T_DATAITEM, T_SPLITBUTTON, T_HEADERITEM,
}
CENTRED = {T_BUTTON, T_TABITEM, T_MENUITEM, T_SPLITBUTTON}
#: Old style lists that can hold thousands of rows, all of them reported as children.
BIG_LISTS = ("SysListView32", "SysTreeView32", "ListBox", "WindowsForms10.SysListView32")
TERMINALS = ("TermControl", "TermControl2")


class Collector:
	def __init__(self, UIA, createObject):
		client = createObject(UIA.CUIAutomation8._reg_clsid_, interface=UIA.IUIAutomation2)
		client.AutoSetFocus = False
		client.ConnectionTimeout = 1500
		client.TransactionTimeout = 1500
		self.UIA = UIA
		self.client = client
		self.cache = client.CreateCacheRequest()
		for prop in PROPERTIES:
			self.cache.AddProperty(prop)
		self.cache.TreeScope = SCOPE_ELEMENT
		self.condition = client.ControlViewCondition
		self.cache.TreeFilter = self.condition
		self.walker = client.ControlViewWalker

	def collect(self, hwnd, bounds, budget=2.0):
		"""Return (segments, complete) for the window, spending about budget seconds at most."""
		self.deadline = time.monotonic() + budget
		self.complete = True
		self.out = []
		self.count = 0
		self.inTitleBar = False
		root = self.client.ElementFromHandleBuildCache(hwnd, self.cache)
		title = cleanText(root.CachedName)
		self._children(root, bounds, 0)
		if title and not any(s.text == title and s.top < bounds[1] + 60 for s in self.out):
			self.out.append(Segment(title, (bounds[0], bounds[1] + 4, bounds[2], bounds[1] + 28)))
		return self.out, self.complete

	# ---------------------------------------------------------------- walking

	def _late(self):
		if time.monotonic() > self.deadline:
			self.complete = False
			return True
		return False

	def _children(self, element, clip, depth, className=""):
		if depth > 60 or self._late():
			return
		if className.startswith(BIG_LISTS) and self._visibleRows(element, clip, depth):
			return
		try:
			found = element.FindAllBuildCache(SCOPE_CHILDREN, self.condition, self.cache)
			length = found.Length if found else 0
		except Exception:
			self.complete = False
			return
		for i in range(length):
			if self._late():
				return
			try:
				self._visit(found.GetElement(i), clip, depth + 1)
			except Exception:
				# One control that vanished or misbehaves must not hide the others.
				self.complete = False

	def _visibleRows(self, element, clip, depth):
		"""Start at the row at the top of a long list and stop at the bottom edge."""
		from ctypes.wintypes import POINT

		row = None
		for dy in (6, 34):
			try:
				hit = self.client.ElementFromPointBuildCache(
					self._point(POINT, clip[0] + 12, clip[1] + dy), self.cache,
				)
				for _i in range(4):
					if hit.CachedControlType in (T_LISTITEM, T_TREEITEM, T_DATAITEM):
						row = hit
						break
					hit = self.walker.GetParentElementBuildCache(hit, self.cache)
					if not hit:
						break
			except Exception:
				continue
			if row:
				break
		# A tree's rows are nested, so stepping along one level would miss some.
		if not row or row.CachedControlType == T_TREEITEM:
			return False
		# The row must belong to this list, not to a window lying over it.
		try:
			parent = self.walker.GetParentElement(row)
			if not self.client.CompareElements(parent, element):
				return False
		except Exception:
			return False
		header = self.walker.GetFirstChildElementBuildCache(element, self.cache)
		if header and header.CachedControlType not in (T_LISTITEM, T_DATAITEM):
			self._visit(header, clip, depth + 1)
		while row and not self._late():
			# Rows scrolled out of view report either a place below the list or no place at all.
			r = self._rect(row)
			if r[1] >= clip[3] or r[3] <= r[1] or row.CachedIsOffscreen:
				break
			self._visit(row, clip, depth + 1)
			try:
				row = self.walker.GetNextSiblingElementBuildCache(row, self.cache)
			except Exception:
				break
		return True

	def _point(self, POINT, x, y):
		kind = getattr(self.UIA, "tagPOINT", POINT)
		return kind(int(x), int(y))

	@staticmethod
	def _rect(element):
		r = element.CachedBoundingRectangle
		return (r.left, r.top, r.right, r.bottom)

	def _visit(self, element, clip, depth):
		self.count += 1
		kind = element.CachedControlType
		# In a title bar the only menu is the icon for Move, Size and Close, which nobody sees as text.
		if kind in SKIP or (kind == T_MENUBAR and self.inTitleBar):
			return
		rect = self._rect(element)
		empty = rect[2] <= rect[0] or rect[3] <= rect[1]
		if not empty:
			if element.CachedIsOffscreen and kind != T_TREEITEM:
				return
			shown = (
				max(rect[0], clip[0]), max(rect[1], clip[1]), min(rect[2], clip[2]), min(rect[3], clip[3]),
			)
			if shown[2] - shown[0] < 2 or shown[3] - shown[1] < 2:
				return
		else:
			shown = clip
		before = len(self.out)
		className = element.CachedClassName or ""

		if kind == T_EDIT or className in TERMINALS:
			if not empty:
				self._editable(element, shown)
			return
		if kind == T_COMBO:
			text = self._value(element) or cleanText(element.CachedName)
			if text and not empty:
				self._add(element, kind, text, rect, shown)
			return
		if kind in (T_SLIDER, T_PROGRESS, T_SPINNER):
			text = self._value(element)
			if not text and element.GetCachedPropertyValue(P_HAS_RANGE):
				text = f"{element.GetCachedPropertyValue(P_RANGE_VALUE):g}"
			label = cleanText(element.CachedName)
			if not empty and (text or label):
				self._add(element, kind, f"{label} {text}".strip(), rect, shown)
			return
		if kind == T_TITLEBAR:
			self.inTitleBar = True
			try:
				self._children(element, shown, depth)
			finally:
				self.inTitleBar = False
			title = self._value(element) or cleanText(element.CachedName)
			if title and not any(s.text == title for s in self.out[before:]):
				right = min([s.left for s in self.out[before:]] + [shown[2]])
				self.out.append(Segment(title, (shown[0] + 8, shown[1], max(right, shown[0] + 20), shown[3])))
			return
		if className == "_WwG" and not empty and self._textLines(element, shown):
			return

		# A list can scroll its rows under its own edge, so what is inside is cut to what shows.
		# The branches under a tree item are the exception: they lie below it, not in it.
		self._children(element, clip if kind == T_TREEITEM else shown, depth, className)
		inner = self.out[before:]

		if empty:
			return
		if kind == T_DOCUMENT and not inner:
			self._textLines(element, shown)
			return
		if kind == T_TREEITEM:
			self._treeItem(element, rect, shown, before)
			return
		name = cleanText(element.CachedName)
		if inner:
			state = self._state(element, kind)
			if name and kind in NAMED and not any(s.text in name or name in s.text for s in inner):
				# Only extras were found inside, such as the Close button of a browser tab.
				right = min(s.left for s in inner)
				if right - shown[0] < 20:
					right = shown[2]
				self.out.append(Segment(name, (shown[0], shown[1], right, shown[3]), state=state))
			elif state and len(inner) == 1:
				inner[0].state = state
			return
		if kind in NAMED:
			if not name and kind in (T_LISTITEM, T_DATAITEM):
				name = self._value(element)
			if not name and kind in (T_BUTTON, T_SPLITBUTTON):
				name = "unlabelled button"
			if name:
				self._add(element, kind, name, rect, shown)
		elif kind == T_CUSTOM and name and rect[3] - rect[1] < 60:
			self._add(element, kind, name, rect, shown)

	# ---------------------------------------------------------------- text

	def _treeItem(self, element, rect, shown, before):
		"""A branch can be as tall as everything under it, so its own line is found from the top."""
		name = cleanText(element.CachedName)
		if not name or element.CachedIsOffscreen:
			return
		inner = self.out[before:]
		bottom = min(rect[3], rect[1] + 24) if rect[3] - rect[1] > 40 else rect[3]
		own = [s for s in inner if s.centreY < bottom and s.text in name]
		for seg in own:
			self.out.remove(seg)
		if shown[1] < bottom:
			left = own[0].left if own else shown[0]
			self.out.append(Segment(name, (left, shown[1], shown[2], min(bottom, shown[3]))))

	def _value(self, element):
		if not element.GetCachedPropertyValue(P_HAS_VALUE) or element.CachedIsPassword:
			return ""
		value = element.GetCachedPropertyValue(P_VALUE)
		return cleanText(value) if isinstance(value, str) else ""

	def _state(self, element, kind):
		if kind in (T_CHECKBOX, T_BUTTON, T_LISTITEM, T_TREEITEM, T_MENUITEM):
			if element.GetCachedPropertyValue(P_HAS_TOGGLE):
				value = element.GetCachedPropertyValue(P_TOGGLE)
				if kind in (T_BUTTON, T_MENUITEM):
					return "pressed" if value == 1 else ""
				return {0: "not checked", 1: "checked"}.get(value, "half checked")
		if kind in (T_RADIO, T_TABITEM) and element.GetCachedPropertyValue(P_HAS_SELECTION_ITEM):
			chosen = element.GetCachedPropertyValue(P_SELECTED)
			if kind == T_RADIO:
				return "checked" if chosen else "not checked"
			return "selected" if chosen else ""
		return ""

	def _add(self, element, kind, text, rect, shown):
		state = self._state(element, kind)
		if kind == T_TEXT and rect[3] - rect[1] >= 30 and len(text) > 20:
			if element.GetCachedPropertyValue(P_HAS_TEXT) and self._textLines(element, shown):
				return
			for seg in wrapText(text, rect):
				if shown[1] <= seg.centreY <= shown[3]:
					self.out.append(seg)
			return
		self.out.append(
			Segment(text, shown, centred=kind in CENTRED, state=state, exact=kind in (T_TEXT, T_LINK)),
		)

	def _editable(self, element, shown):
		if element.CachedIsPassword:
			return
		if element.GetCachedPropertyValue(P_HAS_TEXT) and self._textLines(element, shown):
			return
		text = self._value(element)
		if text:
			self.out.extend(s for s in wrapText(text, shown))

	def _textLines(self, element, shown):
		"""Read the visible lines of a text control with their real positions."""
		try:
			pattern = element.GetCurrentPattern(TEXT_PATTERN)
			if not pattern:
				return False
			pattern = pattern.QueryInterface(self.UIA.IUIAutomationTextPattern)
			visible = pattern.GetVisibleRanges()
			added = 0
			for i in range(visible.Length):
				whole = visible.GetElement(i)
				line = whole.Clone()
				# Collapse to the start, then take in the line that point is on.
				line.MoveEndpointByRange(1, whole, 0)
				line.ExpandToEnclosingUnit(UNIT_LINE)
				for _n in range(300):
					if self._late() or line.CompareEndpoints(0, whole, 1) >= 0:
						break
					text = cleanText(line.GetText(2000))
					if text:
						added += self._addTextLine(text, line.GetBoundingRectangles(), shown)
					if not line.Move(UNIT_LINE, 1):
						break
			return added > 0
		except Exception:
			return False

	def _addTextLine(self, text, numbers, shown):
		numbers = list(numbers or ())
		boxes = [numbers[i:i + 4] for i in range(0, len(numbers) - 3, 4)]
		boxes = [b for b in boxes if b[2] > 0 and b[3] > 0]
		if not boxes:
			return 0
		rect = (
			int(max(min(b[0] for b in boxes), shown[0])),
			int(min(b[1] for b in boxes)),
			int(min(max(b[0] + b[2] for b in boxes), shown[2])),
			int(max(b[1] + b[3] for b in boxes)),
		)
		if rect[2] <= rect[0] or not shown[1] <= (rect[1] + rect[3]) / 2 <= shown[3]:
			return 0
		# Some controls give the rectangle of the whole row, not of its text.
		self.out.append(Segment(text, rect, exact=(rect[2] - rect[0]) < len(text) * 14))
		return 1
