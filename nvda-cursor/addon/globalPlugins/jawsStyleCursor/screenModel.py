# Screen model for the NVDA cursor add-on.
# Turns loose pieces of text with screen positions into lines that can be reviewed.
# Nothing here depends on NVDA, so it can be tested on its own.

import re
import time

_junk = re.compile(r"[\s\u200b-\u200f\u202a-\u202e\u2060-\u2069\ufeff\ufffc\x00-\x1f]+")
_word = re.compile(r"\S+")

#: Typical width of one character, used when only the size of a whole control is known.
CHAR_WIDTH = 8

#: The same signs NVDA itself uses for these in braille.
BRAILLE_STATES = {
	"checked": "⣏⣿⣹", "not checked": "⣏⣀⣹", "half checked": "⣏⣸⣹", "pressed": "⢎⣿⡱", "selected": "sel",
}


def cleanText(text):
	return _junk.sub(" ", text or "").strip()


class Segment:
	"""A piece of text on one screen line."""

	__slots__ = ("text", "left", "top", "right", "bottom", "centred", "state", "xs", "exact")

	def __init__(self, text, rect, centred=False, state="", xs=None, exact=False):
		self.text = text
		self.left, self.top, self.right, self.bottom = rect
		self.centred = centred
		self.state = state
		#: Known centre of each character, or None when it has to be estimated.
		self.xs = xs if xs and len(xs) == len(text) else None
		#: True when the rectangle is that of the text itself, not of a whole control.
		self.exact = exact

	@property
	def rect(self):
		return (self.left, self.top, self.right, self.bottom)

	@property
	def centreY(self):
		return (self.top + self.bottom) / 2

	def charXs(self):
		if self.xs:
			return self.xs
		n = len(self.text)
		width = self.right - self.left
		textWidth = width if self.exact else min(width, n * CHAR_WIDTH)
		start = self.left + ((width - textWidth) / 2 if self.centred else 0)
		step = textWidth / n
		return [int(start + (i + 0.5) * step) for i in range(n)]

	def __repr__(self):
		return f"Segment({self.text!r}, {self.rect})"


def wrapText(text, rect):
	"""Split text in a tall rectangle into estimated lines, for text whose real lines are unknown."""
	left, top, right, bottom = rect
	width, height = right - left, bottom - top
	if height < 30 or len(text) < 12 or width <= 0:
		return [Segment(text, rect)]
	# Letters are taken to be about 2.6 times as tall, line spacing included, as they are wide.
	lineHeight = min(max((2.6 * width * height / len(text)) ** 0.5, 14), 40)
	count = max(1, round(height / lineHeight))
	if count == 1 or len(text) * CHAR_WIDTH * 0.7 < width:
		return [Segment(text, rect)]
	perLine = max(1, -(-len(text) // count))
	lines, current = [], ""
	for word in text.split(" "):
		if current and len(current) + 1 + len(word) > perLine and len(lines) < count - 1:
			lines.append(current)
			current = word
		else:
			current = f"{current} {word}" if current else word
	lines.append(current)
	step = height / len(lines)
	return [
		Segment(line, (left, int(top + i * step), right, int(top + (i + 1) * step)))
		for i, line in enumerate(lines)
	]


def _contains(outer, inner, slack=3):
	return (
		outer[0] - slack <= inner[0]
		and outer[1] - slack <= inner[1]
		and outer[2] + slack >= inner[2]
		and outer[3] + slack >= inner[3]
	)


class Line:
	__slots__ = ("segments", "text", "xs", "y")

	def __init__(self, segments):
		kept = []
		for seg in sorted(segments, key=lambda s: (s.left, s.right)):
			# The same words given twice for the same place, such as a button and its label.
			if any(
				seg.text == k.text and (_contains(k.rect, seg.rect) or _contains(seg.rect, k.rect))
				for k in kept
			):
				continue
			kept.append(seg)
		self.segments = kept
		self.y = int(sum(s.centreY for s in kept) / len(kept))
		self.text = " ".join(s.text for s in kept)
		self.xs = []
		for i, seg in enumerate(kept):
			if i:
				self.xs.append(seg.left)
			self.xs.extend(seg.charXs())

	@property
	def spoken(self):
		return " ".join(f"{s.text} {s.state}" if s.state else s.text for s in self.segments)

	@property
	def brailleText(self):
		"""The line for a braille display, and for each letter of that the column it stands for."""
		text, columns, start = "", [], 0
		for seg in self.segments:
			if text:
				text += " "
				columns.append(start - 1)
			text += seg.text
			columns.extend(range(start, start + len(seg.text)))
			if seg.state:
				state = " " + BRAILLE_STATES.get(seg.state, seg.state)
				text += state
				columns.extend([start + len(seg.text) - 1] * len(state))
			start += len(seg.text) + 1
		return text, columns

	def segmentAt(self, col):
		start = 0
		for seg in self.segments:
			if col <= start + len(seg.text):
				return seg
			start += len(seg.text) + 1
		return self.segments[-1]

	def nearestColumn(self, x):
		return min(range(len(self.xs)), key=lambda i: abs(self.xs[i] - x))


def buildLines(segments):
	groups = []
	for seg in sorted((s for s in segments if s.text), key=lambda s: s.centreY):
		if groups:
			group = groups[-1]
			centre = sum(s.centreY for s in group) / len(group)
			height = min(seg.bottom - seg.top, min(s.bottom - s.top for s in group))
			if seg.centreY - centre <= min(max(height * 0.5, 4), 10):
				group.append(seg)
				continue
		groups.append([seg])
	return [Line(g) for g in groups]


class Screen:
	"""What one window showed at one moment."""

	def __init__(self, hwnd, segments, complete=True):
		self.hwnd = hwnd
		self.lines = buildLines(segments)
		self.complete = complete
		self.time = time.monotonic()

	def __bool__(self):
		return bool(self.lines)

	def nearest(self, x, y):
		index = min(range(len(self.lines)), key=lambda i: abs(self.lines[i].y - y))
		return index, self.lines[index].nearestColumn(x)

	def point(self, pos):
		line = self.lines[pos[0]]
		return line.xs[pos[1]], line.segmentAt(pos[1]).centreY.__int__()

	def wordSpan(self, pos):
		text = self.lines[pos[0]].text
		for m in _word.finditer(text):
			if pos[1] < m.end():
				return m.span()
		return 0, len(text)

	def moveLine(self, pos, delta, x):
		"""Move by lines, staying as near as possible to the column at x.  None at the edge."""
		index = min(max(pos[0] + delta, 0), len(self.lines) - 1)
		if index == pos[0]:
			return None
		return index, self.lines[index].nearestColumn(x)

	def moveChar(self, pos, delta):
		index, col = pos
		col += delta
		if col < 0:
			return (index - 1, len(self.lines[index - 1].text) - 1) if index else None
		if col >= len(self.lines[index].text):
			return (index + 1, 0) if index + 1 < len(self.lines) else None
		return index, col

	def moveWord(self, pos, delta):
		index, col = pos
		starts = [m.start() for m in _word.finditer(self.lines[index].text)]
		if delta > 0:
			later = [s for s in starts if s > col]
			if later:
				return index, later[0]
			return (index + 1, 0) if index + 1 < len(self.lines) else None
		earlier = [s for s in starts if s < self.wordSpan(pos)[0]]
		if earlier:
			return index, earlier[-1]
		if not index:
			return None
		return index - 1, [m.start() for m in _word.finditer(self.lines[index - 1].text)][-1]


def mergeExtra(segments, extra):
	"""Add text found another way, but only where nothing was found yet."""
	result = list(segments)
	for seg in extra:
		x, y = (seg.left + seg.right) / 2, seg.centreY
		if not any(s.left - 2 <= x <= s.right + 2 and s.top - 2 <= y <= s.bottom + 2 for s in segments):
			result.append(seg)
	return result
