"""Label Guess: speak nearby text for form controls a web page left unlabelled.

JAWS guesses a label from the text beside a control when the page gives none;
NVDA only says "radio button".  This fills the gap:
- browse mode: when you move to a control by quick navigation (F, R, X, E and
  so on) or Tab, the guessed label is spoken before the control type;
- focus mode: the control's name is the guessed label, for speech and braille.
Controls the page does label are left alone.
"""
import globalPluginHandler
import controlTypes
from controlTypes import OutputReason
from logHandler import log
from NVDAObjects import NVDAObject
import virtualBuffers
from virtualBuffers import VirtualBufferTextInfo

from . import guess

REASONS = {OutputReason.QUICKNAV, OutputReason.FOCUS}
_original = VirtualBufferTextInfo.__dict__.get("getControlFieldSpeech")  # usually None: inherited
_previous = VirtualBufferTextInfo.getControlFieldSpeech  # what runs without the add-on


def _needsGuess(attrs):
	if attrs.get("name"):
		return False
	if not guess.isTarget(guess._role(attrs), attrs.get("states", ())):
		return False
	return attrs.get("controlIdentifier_ID") is not None


DIAG = False  # set True: write what the add-on sees to the NVDA log


def _diag(self, attrs, fieldType, reason):
	try:
		role = guess._role(attrs)
		if role not in guess.TARGETS:
			return
		lines = [f"labelGuess: {type(self).__name__} reason={reason!r} fieldType={fieldType} role={role!r} "
			f"name={attrs.get('name')!r} id=({attrs.get('controlIdentifier_docHandle')!r}, {attrs.get('controlIdentifier_ID')!r}) "
			f"needs={_needsGuess(attrs)} spoken=({getattr(self, '_startOffset', '?')}, {getattr(self, '_endOffset', '?')})"]
		try:
			st, en = self._getOffsetsFromFieldIdentifier(int(attrs["controlIdentifier_docHandle"]), int(attrs["controlIdentifier_ID"]))
			lines.append(f"control offsets ({st}, {en})")
			r = guess._range(self, st, min(en + 120, self._getStoryLength()))
			for item in r.getTextWithFields():
				if isinstance(item, str):
					lines.append(f"  text {item!r}")
				elif item.command == "controlStart":
					f = item.field
					lines.append(f"  start {guess._role(f)!r} id={f.get('controlIdentifier_ID')!r} name={f.get('name')!r}")
				else:
					lines.append(f"  {item.command}")
			lines.append("after=" + repr(guess.textAfter(self, st, en, attrs["controlIdentifier_docHandle"], attrs["controlIdentifier_ID"])))
		except Exception as e:
			lines.append(f"error {e!r}")
		log.info("\n".join(lines[:60]))
	except Exception:
		log.info("labelGuess diag failed", exc_info=True)


def getControlFieldSpeech(self, attrs, ancestorAttrs, fieldType, formatConfig=None, extraDetail=False, reason=None):
	if DIAG:
		_diag(self, attrs, fieldType, reason)
	if reason in REASONS and _needsGuess(attrs):
		try:
			# Only the control being moved to, not a container it sits in.
			label = guess.guessLabel(self, attrs["controlIdentifier_docHandle"], attrs["controlIdentifier_ID"], guess._role(attrs), within=self)
		except Exception:
			log.debugWarning("label guess failed", exc_info=True)
			label = ""
		if label:
			attrs = type(attrs)(attrs)  # a plain copy would lose the ControlField type
			attrs["name"] = label
	return _previous(self, attrs, ancestorAttrs, fieldType, formatConfig, extraDetail, reason)


class GuessedName(NVDAObject):
	"""A control in a web page whose name, when empty, is guessed from nearby text."""

	def _get_name(self):
		name = super().name
		if name:
			return name
		try:
			ti = self.treeInterceptor
			if not isinstance(ti, virtualBuffers.VirtualBuffer) or not ti.isReady:
				return name
			info = ti.makeTextInfo(self)
			docHandle, ID = info._getFieldIdentifierFromOffset(info._startOffset)
			return guess.guessLabel(info, docHandle, ID, self.role) or name
		except Exception:
			log.debugWarning("label guess failed", exc_info=True)
			return name


class GlobalPlugin(globalPluginHandler.GlobalPlugin):

	def __init__(self):
		super().__init__()
		VirtualBufferTextInfo.getControlFieldSpeech = getControlFieldSpeech

	def terminate(self):
		if _original is None:
			del VirtualBufferTextInfo.getControlFieldSpeech
		else:
			VirtualBufferTextInfo.getControlFieldSpeech = _original
		super().terminate()

	def chooseNVDAObjectOverlayClasses(self, obj, clsList):
		# Cheapest checks first: this runs for every object NVDA makes.
		if not obj.windowClassName.startswith(("Chrome_", "Mozilla")) or obj.role not in guess.TARGETS:
			return
		if guess.isTarget(obj.role, obj.states):
			clsList.insert(0, GuessedName)
