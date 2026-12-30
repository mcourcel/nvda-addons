"""Applies dictionary entries while tracking positions, and converts dot numbers. No NVDA imports."""

BRAILLE_START = 0x2800
# While entries are applied, exact dots are held as private characters that real text never contains.
_HELD_START = 0x10F800
# What the braille table sees in place of exact dots. A letter keeps the punctuation around it normal.
PLACEHOLDER = "x"


def hold(braille):
	"""Turn Unicode braille into the private characters."""
	return "".join(chr(ord(c) - BRAILLE_START + _HELD_START) for c in braille)


def _heldCell(ch):
	cell = ord(ch) - _HELD_START
	return cell if 0 <= cell <= 0xFF else None


def insertDots(cells, cellToText, runs):
	"""Put exact dots over the cells of their placeholders.

	runs maps placeholder positions in the text to lists of cells.
	Returns the cells, their text positions, and the new place of every old cell and of the end.
	"""
	out = []
	outToText = []
	moved = []
	pending = sorted(runs)

	def insertUpTo(textPos):
		while pending and pending[0] <= textPos:
			run = pending.pop(0)
			starts[run] = len(out)
			out.extend(runs[run])
			outToText.extend([run] * len(runs[run]))

	starts = {}
	for cell, textPos in zip(cells, cellToText):
		insertUpTo(textPos)
		if textPos in runs:
			moved.append(starts[textPos])
			continue
		moved.append(len(out))
		out.append(cell)
		outToText.append(textPos)
	if pending:
		insertUpTo(pending[-1])
	moved.append(len(out))
	return out, outToText, moved


def parseDots(text):
	"""Turn "1-2-4 1-5" or "124 15" into Unicode braille. 0 is a blank cell. Raises ValueError."""
	cells = []
	for group in text.replace(",", " ").split():
		dots = group.replace("-", "")
		if dots == "0":
			cells.append(chr(BRAILLE_START))
			continue
		if not dots or any(d not in "12345678" for d in dots) or len(set(dots)) != len(dots):
			raise ValueError(group)
		cells.append(chr(BRAILLE_START + sum(1 << (int(d) - 1) for d in dots)))
	if not cells:
		raise ValueError(text)
	return "".join(cells)


def formatDots(text):
	"""Turn text made only of Unicode braille into dot numbers, or return None for other text."""
	if not text or any(not BRAILLE_START <= ord(c) <= BRAILLE_START + 0xFF for c in text):
		return None
	return " ".join(
		"-".join(str(d + 1) for d in range(8) if (ord(c) - BRAILLE_START) >> d & 1) or "0" for c in text
	)


class Result:
	"""Changed text with position maps.

	starts and ends have one item per old position plus one for the end of the text.
	They differ only inside a match, where they give the two edges of its replacement.
	newToOld has one item per new character.
	"""

	def __init__(self, text):
		self.text = text
		self.starts = list(range(len(text) + 1))
		self.ends = list(self.starts)
		self.newToOld = list(range(len(text)))
		self.changed = False

	def apply(self, compiled, expand):
		"""Replace every match of a compiled expression with expand(match)."""
		text = self.text
		size = len(text)
		out = []
		newToOld = []
		starts = [0] * (size + 1)
		ends = [0] * (size + 1)
		length = pos = 0

		def copy(upTo):
			nonlocal length, pos
			for i in range(pos, upTo):
				starts[i] = ends[i] = length + i - pos
			out.append(text[pos:upTo])
			newToOld.extend(self.newToOld[pos:upTo])
			length += upTo - pos
			pos = upTo

		found = False
		for m in compiled.finditer(text):
			replacement = expand(m)
			if replacement == m.group():
				continue
			found = True
			copy(m.start())
			old = self.newToOld[min(m.start(), size - 1)] if size else 0
			out.append(replacement)
			newToOld.extend([old] * len(replacement))
			for i in range(m.start(), m.end()):
				starts[i] = length
				ends[i] = length if i == m.start() else length + len(replacement)
			length += len(replacement)
			pos = m.end()
		if not found:
			return
		copy(size)
		starts[size] = ends[size] = length
		self.text = "".join(out)
		self.newToOld = newToOld
		self.starts = [starts[i] for i in self.starts]
		self.ends = [ends[i] for i in self.ends]
		self.changed = True

	def takeDots(self):
		"""Swap each run of held dots for one placeholder. Returns {position: [cells]}."""
		runs = {}
		out = []
		newToOld = []
		places = []
		inRun = False
		for ch, old in zip(self.text, self.newToOld):
			cell = _heldCell(ch)
			if cell is not None and inRun:
				places.append(len(out) - 1)
				runs[len(out) - 1].append(cell)
				continue
			inRun = cell is not None
			if inRun:
				runs[len(out)] = [cell]
			places.append(len(out))
			out.append(PLACEHOLDER if inRun else ch)
			newToOld.append(old)
		if runs:
			places.append(len(out))
			self.text = "".join(out)
			self.newToOld = newToOld
			self.starts = [places[i] for i in self.starts]
			self.ends = [places[i] for i in self.ends]
		return runs
