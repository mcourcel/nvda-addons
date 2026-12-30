"""Guess a label for a form control that the page left unlabelled.

Works on any browse mode text (virtual buffer).  The control is found by its
field identifier, and the text around it is read with getTextWithFields.
Nothing here imports NVDA modules except textInfos and controlTypes, so the
tests can drive it with a fake document.
"""
import controlTypes
from textInfos.offsets import Offsets

Role = controlTypes.Role

# Controls whose label normally comes after them, then before.
AFTER_FIRST = {Role.CHECKBOX, Role.RADIOBUTTON, Role.SWITCH}
# Controls whose label normally comes before them.
BEFORE_FIRST = {Role.EDITABLETEXT, Role.COMBOBOX, Role.LIST, Role.SPINBUTTON, Role.SLIDER, Role.PASSWORDEDIT}
TARGETS = AFTER_FIRST | BEFORE_FIRST
# Anything that counts as another control: a label never runs past one.
STOPPERS = TARGETS | {Role.BUTTON, Role.TOGGLEBUTTON, Role.LINK, Role.MENUBUTTON, Role.GRAPHIC}



def isTarget(role, states):
	"""A control that should have a label.  HTML lists share the list box role,
	so a list counts only when it can take focus."""
	if role == Role.LIST:
		return controlTypes.State.FOCUSABLE in states
	return role in TARGETS


LOOK = 300     # characters of document to read on each side
MAX_LEN = 150  # longest label to speak


def _role(field):
	r = field.get("role")
	try:
		return Role(r) if r is not None else None
	except ValueError:
		return None


def _isUs(field, docHandle, ID):
	# Browsers give these as text ("-71636"), NVDA's own lookups as numbers.
	return str(field.get("controlIdentifier_docHandle")) == str(docHandle) and str(field.get("controlIdentifier_ID")) == str(ID)


def _clean(text):
	text = " ".join(text.split())
	if len(text) > MAX_LEN:
		cut = text[:MAX_LEN].rsplit(" ", 1)[0]
		text = cut or text[:MAX_LEN]
	return text


def _range(info, start, end):
	return info.obj.makeTextInfo(Offsets(start, end))


def textAfter(info, start, end, docHandle, ID):
	"""Text that follows the control inside the same parent, up to the next control."""
	r = _range(info, start, min(end + LOOK, info._getStoryLength()))
	seen = False   # passed our own controlStart
	inside = 0     # depth within our own control
	done = False   # passed our own controlEnd
	depth = 0      # depth below our parent after the control
	out = []
	for item in r.getTextWithFields():
		if not done:
			if isinstance(item, str):
				continue
			if item.command == "controlStart":
				if not seen and _isUs(item.field, docHandle, ID):
					seen = True
				elif seen:
					inside += 1
			elif item.command == "controlEnd" and seen:
				if inside:
					inside -= 1
				else:
					done = True
			continue
		if isinstance(item, str):
			out.append(item)
			continue
		if item.command == "controlStart":
			if _role(item.field) in STOPPERS:
				break
			depth += 1
		elif item.command == "controlEnd":
			if not depth:
				break  # the parent ended
			depth -= 1
	return _clean("".join(out))


def textBefore(info, start, end, docHandle, ID, wide=False):
	"""Text that comes before the control, back to the previous control.

	Normally only text inside the control's own parent counts.  With wide, the
	nearest text outside it counts too (a label in the table cell before)."""
	r = _range(info, max(0, start - LOOK), end)
	stack = [[]]       # text gathered at each open level
	flat = []          # all text since the last control, any level
	skip = 0           # depth inside another control
	for item in r.getTextWithFields():
		if isinstance(item, str):
			if not skip:
				stack[-1].append(item)
				flat.append(item)
			continue
		if item.command == "controlStart":
			if _isUs(item.field, docHandle, ID):
				near = _clean("".join(stack[-1]))
				if near or not wide:
					return near
				return _clean("".join(flat))
			if skip:
				skip += 1
			elif _role(item.field) in STOPPERS:
				skip = 1
			else:
				stack.append([])
		elif item.command == "controlEnd":
			if skip:
				skip -= 1
				if not skip:
					# Text before another control belongs to that one.
					stack = [[] for _ in stack]
					flat = []
			elif len(stack) > 1:
				child = stack.pop()
				stack[-1].extend(child)
			else:
				# An ancestor that began before the range ended: what came
				# before was inside it, which still counts as near.
				pass
	return ""


def guessLabel(info, docHandle, ID, role, within=None):
	"""The guessed label of the control with this identifier, or ''.
	With within, only when the control starts inside that text."""
	start, end = info._getOffsetsFromFieldIdentifier(int(docHandle), int(ID))
	if within is not None and not within._startOffset <= start < max(within._endOffset, within._startOffset + 1):
		return ""
	if role in AFTER_FIRST:
		return textAfter(info, start, end, docHandle, ID) or textBefore(info, start, end, docHandle, ID)
	return textBefore(info, start, end, docHandle, ID, wide=True)
