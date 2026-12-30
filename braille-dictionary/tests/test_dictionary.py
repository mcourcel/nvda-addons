"""Runs the add-on inside the installed NVDA's own modules and liblouis, without starting NVDA."""
import os, sys, types, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nvda_env import *
import louisHelper, brailleTables, globalVars, controlTypes, wx, gui
import braille.input
from braille.regions.base import Region, TextRegion
from braille.regions.textInfo import TextInfoRegion, CursorManagerRegion, ReviewTextInfoRegion
from speechDictHandler.types import SpeechDictEntry as E, EntryType as T, SpeechDict
louisHelper.initialize()
globalVars.speechDictionaryProcessing = True
config.conf["braille"]["translationTable"] = "en-us-g2.ctb"
config.conf["braille"]["expandAtCursor"] = False
braille.handler = types.SimpleNamespace(table=brailleTables.getTable("en-us-g2.ctb"))
braille.input.handler = types.SimpleNamespace(untranslatedBraille="")
frame = wx.Frame(None); frame.preferencesMenu = wx.Menu()
gui.mainFrame = types.SimpleNamespace(sysTrayIcon=frame)
G = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "addon", "globalPlugins")
sys.path.insert(0, G)
EMOJI = os.path.join(G, "..", "..", "..", "..", "nvda-braille-emoji", "addon", "globalPlugins")
plain = Region.update
import brailleDictionary as B
from brailleDictionary import engine
plug = B.GlobalPlugin(); D = B.dictionary
assert frame.preferencesMenu.GetMenuItemCount() == 1
def cells(t):
	r = TextRegion(t); plain(r); return r.brailleCells
def region(t, cur=None, sel=None):
	r = TextRegion(t); r.cursorPos = cur; r.rawTextTypeforms = [0] * len(t)
	if sel: r.selectionStart, r.selectionEnd = sel
	r.update(); return r
def dots(s): return [ord(c) - 0x2800 for c in engine.parseDots(s)]

assert engine.parseDots("1-2-4 15 0") == "\u280b\u2811\u2800" and engine.formatDots("\u280b\u2811\u2800") == "1-2-4 1-5 0"
for bad in ("", "9", "1-1", "abc", "10"):
	try: engine.parseDots(bad); raise SystemExit("accepted " + bad)
	except ValueError: pass

def check(t, want):
	for cur in [None, *range(len(t) + 1)]:
		r = region(t, cur)
		assert r.brailleCells == cells(want), (t, want, r.brailleCells, cells(want))
		n = len(r.brailleCells)
		assert r.rawText == t and r.cursorPos == cur and len(r.rawTextTypeforms) == len(t)
		assert len(r.brailleToRawPos) == n and len(r.rawToBraillePos) == len(t)
		assert all(0 <= p < len(t) for p in r.brailleToRawPos) and all(0 <= p < n for p in r.rawToBraillePos)
		assert r.brailleToRawPos == sorted(r.brailleToRawPos) and r.rawToBraillePos == sorted(r.rawToBraillePos)
		assert (r.brailleCursorPos is None) == (cur is None)
		if cur is not None and cur < len(t): assert 0 <= r.brailleCursorPos < n
	print("ok", ascii(t), "->", ascii(want))
D[:] = [E("Canadian Broadcasting Corporation", "CBC", "", False, T.WORD), E("cat", "dog", "", True, T.WORD),
	E(r"(\d+) unread", r"\1u", "", False, T.REGEXP), E("***", "", "", True), E("CBC", "seebee", "", True, T.WORD)]
check("The Canadian Broadcasting Corporation news ", "The seebee news ")
check("cat category cat", "dog category dog")
check("Inbox 12 unread now ", "Inbox 12u now ")
check("*** Sale *** ", " Sale  ")
check("***", " ")
check("Nothing here ", "Nothing here ")
check("", "")
# Routing and cursor
t = "The Canadian Broadcasting Corporation news "
r = region(t)
print(r.brailleToRawPos)
assert r.brailleToRawPos[r.rawToBraillePos[t.index("news")]] == t.index("news")
assert region(t, 20).brailleCursorPos == r.rawToBraillePos[4]
# Selection starting in the middle of nowhere special, covering just the replaced word
a, b = 4, 37
r = region(t, None, (a, b)); base = region(t)
marked = [i for i, (x, y) in enumerate(zip(r.brailleCells, base.brailleCells)) if x != y]
assert marked and marked[0] == base.rawToBraillePos[4] and marked[-1] < base.rawToBraillePos[37], marked
r = region(t, None, (4, 20)); assert r.brailleCells[base.rawToBraillePos[4]] & 0xC0
# Exact dots, alone, inside a sentence and against punctuation
D[:] = [E("Siobhan", engine.parseDots("1-2-4 0 7-8 1-2-3-4-5-6"), "", False, T.WORD)]
want = dots("1-2-4 0 7-8 1-2-3-4-5-6")
for table in ("en-us-g2.ctb", "en-ueb-g2.ctb", "en-us-comp8-ext.utb", "fr-bfu-comp6.utb"):
	braille.handler.table = brailleTables.getTable(table); config.conf["braille"]["translationTable"] = table
	for t in ("Siobhan", "Hi Siobhan. ", "Siobhan's ", "(Siobhan) ", "Siobhan, Siobhan; ok? ", "Hi Siobhan"):
		for cur in [None, *range(len(t))]:
			for expandAt in (False, True):
				config.conf["braille"]["expandAtCursor"] = expandAt
				r = region(t, cur); s = r.rawToBraillePos[t.index("S")]
				assert r.brailleCells[s:s + 4] == want, (table, t, r.brailleCells)
				# Everything after the name matches the same sentence with an ordinary name in it.
				if not expandAt:
					other = cells(t.replace("Siobhan", "Mrok")); mine = r.brailleCells
					end = t.index("S") + 7
					q = TextRegion(t.replace("Siobhan", "Mrok")); plain(q)
					if t.count("Siobhan") == 1: assert mine[s + 4:] == other[(q.rawToBraillePos + [len(other)])[t.index("S") + 4]:], (table, t, mine, other)
				assert len(r.brailleToRawPos) == len(r.brailleCells) and len(r.rawToBraillePos) == len(t)
				assert r.brailleToRawPos == sorted(r.brailleToRawPos)
				assert all(p < max(1, len(r.brailleCells)) for p in r.rawToBraillePos)
				if cur is not None and t[cur] in "Siobhan" and "S" in t[:cur + 1] and cur < t.index("S") + 7: assert r.brailleCursorPos == s
				assert all(r.brailleToRawPos[i] == t.index("S") for i in range(s, s + 4))
	print("dots ok", table)
config.conf["braille"]["expandAtCursor"] = False
braille.handler.table = brailleTables.getTable("en-us-g2.ctb"); config.conf["braille"]["translationTable"] = "en-us-g2.ctb"
r = region("Hi Siobhan now ", None, (3, 10)); assert r.brailleCells[r.brailleSelectionStart:r.brailleSelectionEnd] == [c | 0xC0 for c in want], r.brailleCells
# Inside a word, and Unicode braille already in the text
D[:] = [E("ing", engine.parseDots("3-4-6"))]
r = region("nothing here "); print(r.brailleCells); assert r.brailleCells.count(44) == 1
assert region("\u2801\u2803 thing ").brailleCells[:2] == [1, 3]
# A broken replacement must not break the display
D[:] = [E("a", r"\9", "", True, T.REGEXP)]; assert region("a cat ").brailleCells == cells("a cat ")
# Where it applies
D[:] = [E("cat", "dog")]
S, R = controlTypes.State, controlTypes.Role
def ti(cls, role, *states):
	x = cls.__new__(cls); Region.__init__(x); x.rawText = "cat "; x.obj = types.SimpleNamespace(role=role, states=set(states))
	Region.update(x); return x.brailleCells == cells("dog ")
assert not ti(TextInfoRegion, R.EDITABLETEXT) and not ti(TextInfoRegion, R.TERMINAL) and not ti(ReviewTextInfoRegion, R.EDITABLETEXT)
assert ti(TextInfoRegion, R.EDITABLETEXT, S.READONLY) and ti(CursorManagerRegion, R.DOCUMENT) and ti(ReviewTextInfoRegion, R.STATICTEXT)
config.conf["brailleDictionary"]["inEditFields"] = True
assert ti(TextInfoRegion, R.EDITABLETEXT)
braille.input.handler.untranslatedBraille = "x"; assert not ti(TextInfoRegion, R.EDITABLETEXT)
braille.input.handler.untranslatedBraille = ""
config.conf["brailleDictionary"]["inEditFields"] = False
globalVars.speechDictionaryProcessing = False; assert region("cat ").brailleCells == cells("cat ")
globalVars.speechDictionaryProcessing = True
print("places ok")
# With the emoji add-on, in this load order (optional, only if it is next to this repository)
if os.path.isdir(EMOJI):
	sys.path.insert(0, EMOJI)
	import brailleEmojiNames
	emo = brailleEmojiNames.GlobalPlugin()
	D[:] = [E("\u2615", "java"), E("cat", "dog")]
	assert region("\u2615 cat ").brailleCells == cells("java dog ")
	r = region("\U0001f6a8 cat now "); assert r.brailleCells == cells("\U0001f6a8 dog now ") != cells("dog now ")
	assert r.brailleToRawPos[r.rawToBraillePos[2]] == 2
	emo.terminate(); print("emoji add-on ok")
# Speed
D[:] = [E(f"word{i}", "x", "", False, T.WORD) for i in range(200)]
s = time.perf_counter()
for _ in range(200): region("An ordinary line of text about eighty characters long, with word7 in the middle ")
print("ms per line with 200 entries", (time.perf_counter() - s) * 5)

# Dialogs
from brailleDictionary import dialogs
D[:] = [E("cat", "\u280b\u2811", "note", True, T.WORD)]
dlg = dialogs.BrailleDictionaryDialog(frame, D, "brailleDictionary")
lst = dlg.dictList
row = lambda i: [lst.GetItemText(i, c) for c in range(5)]
print(row(0)); assert row(0)[2] == "dots 1-2-4 1-5"
assert not globalVars.speechDictionaryProcessing
seen = []
def run(fill):
	def show(self):
		order = [c for c in self.GetChildren() if isinstance(c, (wx.TextCtrl, wx.CheckBox, wx.RadioBox))]
		seen.append([type(c).__name__ + ":" + c.GetName() + ":" + c.GetLabel() for c in order])
		fill(self); self.dictEntry = None
		self.onOk(wx.CommandEvent()); return wx.ID_OK if self.dictEntry else wx.ID_CANCEL
	dialogs.BrailleEntryDialog.ShowModal = show
def add(self): self.patternTextCtrl.SetValue("Bob"); self.replacementTextCtrl.SetValue("12 135 12"); self.dotsCheckBox.SetValue(True); self.setType(T.WORD)
run(add); dlg.onAddClick(None)
print(seen[0]); assert "dots" in seen[0][2], "tab order"
assert row(1)[1:3] == ["Bob", "dots 1-2 1-3-5 1-2"] and lst.GetFirstSelected() == 1
def edit(self):
	assert self.replacementTextCtrl.GetValue() == "1-2 1-3-5 1-2" and self.dotsCheckBox.GetValue() and self.getType() == T.WORD
	self.dotsCheckBox.SetValue(False); self.replacementTextCtrl.SetValue("Robert #1")
run(edit); dlg.onEditClick(None); assert row(1)[2] == "Robert #1"
msgs = []; gui.messageBox = lambda *a, **k: msgs.append(a[0])
def bad(self): self.patternTextCtrl.SetValue("x"); self.replacementTextCtrl.SetValue("hello"); self.dotsCheckBox.SetValue(True)
run(bad); dlg.onAddClick(None); assert msgs and lst.GetItemCount() == 2
dlg.editFieldsCheckBox.SetValue(True)
dlg.onOk(wx.CommandEvent())
assert globalVars.speechDictionaryProcessing and config.conf["brailleDictionary"]["inEditFields"]
print(open(D.fileName, encoding="utf-8-sig").read().encode("ascii", "backslashreplace").decode())
again = SpeechDict(); again.load(D.fileName)
assert [(e.pattern, e.replacement, e.comment, e.type) for e in again] == [("cat", "\u280b\u2811", "note", T.WORD), ("Bob", "Robert #1", "", T.WORD)]
plug.terminate(); assert Region.update is plain and frame.preferencesMenu.GetMenuItemCount() == 0
print("ALL PASSED")
sys.stdout.flush(); os._exit(0)
