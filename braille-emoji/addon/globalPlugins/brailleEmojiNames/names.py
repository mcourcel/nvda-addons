"""Replaces characters a braille table cannot show with their names. No NVDA imports."""

import os

VS16 = "\ufe0f"
# Invisible characters that only alter or join emojis: variation selectors and zero width joiner.
INVISIBLE = {"\ufe0e", VS16, "\u200d"}


def loadNames(localeDir, language):
	"""Return {first character: [(sequence, name), ...]}, longest sequences first."""
	names = {}
	lang = language or "en"
	for folder in dict.fromkeys(("en", lang.split("_")[0], lang)):
		path = os.path.join(localeDir, folder, "cldr.dic")
		if not os.path.isfile(path):
			continue
		with open(path, encoding="utf-8-sig") as f:
			for line in f:
				parts = line.rstrip("\r\n").split("\t")
				if len(parts) < 2 or not parts[1].strip() or parts[0].isascii():
					continue
				key = parts[0].replace(VS16, "")
				if key:
					names[key] = parts[1].strip()
	index = {}
	for key, name in names.items():
		index.setdefault(key[0], []).append((key, name))
	for entries in index.values():
		entries.sort(key=lambda e: -len(e[0]))
	return index


def _match(text, pos, key):
	"""Return the end of key in text at pos, ignoring variation selectors, or None."""
	for ch in key:
		while pos < len(text) and text[pos] == VS16:
			pos += 1
		if pos >= len(text) or text[pos] != ch:
			return None
		pos += 1
	return pos


def substitute(text, index, isUndefined):
	"""Return (new text, old to new positions, new to old positions), or None if unchanged."""
	out = []
	oldToNew = []
	newToOld = []
	changed = False
	needSpace = False
	i = 0

	def add(s, old):
		out.extend(s)
		newToOld.extend([old] * len(s))

	while i < len(text):
		ch = text[i]
		end = name = None
		if not ch.isascii():
			if ch in INVISIBLE and isUndefined(ch):
				oldToNew.append(len(out))
				changed = True
				i += 1
				continue
			for key, candidate in index.get(ch, ()):
				end = _match(text, i, key)
				if end is not None:
					if any(isUndefined(c) for c in key):
						name = candidate
					break
		if name is None:
			if needSpace and ch.isalnum():
				add(" ", i)
			needSpace = False
			oldToNew.append(len(out))
			add(ch, i)
			i += 1
			continue
		if out and not out[-1].isspace():
			add(" ", i)
		oldToNew.extend([len(out)] * (end - i))
		add(name, i)
		changed = needSpace = True
		i = end
	if not changed:
		return None
	return "".join(out), oldToNew, newToOld
