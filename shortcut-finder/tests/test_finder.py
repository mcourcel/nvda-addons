"""Runs the add-on against NVDA's real inputGestures.py and inputCore classes, with the rest stubbed.
Usage: python test_finder.py <folder holding inputGestures.py and inputCore.py from the NVDA source>
No window is shown and the focus is never taken."""
import builtins, contextlib, enum, importlib.util, os, re, sys, types, weakref
from unittest.mock import MagicMock
import wx
src = sys.argv[1]
here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
app = wx.App(); keepAlive = wx.Frame(None)
wx.Window.SetFocus = lambda self: None
builtins._ = lambda s: s
builtins.pgettext = lambda c, s: s
builtins.ngettext = lambda a, b, n: a if n == 1 else b

def mod(name, **kw):
	m = types.ModuleType(name); m.__dict__.update(kw); sys.modules[name] = m; return m
def load(name, path, package=None):
	spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec)
	sys.modules[name] = m; spec.loader.exec_module(m); return m

# Take the real gesture classes out of inputCore.py without importing all of NVDA.
text = open(os.path.join(src, "inputCore.py"), encoding="utf8").read()
def cut(start, end): return text[text.index(start):text.index(end, text.index(start))]
ic = mod("inputCore")
braille = mod("braille", handler=types.SimpleNamespace(display=types.SimpleNamespace(gestureMap=None)))
vision = mod("vision", handler=types.SimpleNamespace(getActiveProviderInstances=lambda: []))
class ScriptableObject:
	def __init_subclass__(cls):
		for n, f in cls.__dict__.items():
			if n.startswith('script_'): f.__name__ = n
	def __init__(self): self._gestureMap = {}
	def bind(self, g, name): self._gestureMap[ic.normalizeGestureIdentifier(g)] = getattr(type(self), "script_" + name)
log = MagicMock()
def fail(*a, **k): raise
log.exception = fail
ic.__dict__.update(InputGesture=object, log=log, sys=sys, baseObject=types.SimpleNamespace(ScriptableObject=ScriptableObject), Any=object,
	SCRCAT_KBEMU="Emulated system keyboard keys", SCRCAT_MISC="Miscellaneous",
	getDisplayTextForGestureIdentifier=lambda g: ("all layouts", g.split(":")[1]))
g = cut("	def add(\n", "	def load(") + cut("	def getScriptsForGesture", "	def export")
exec("from __future__ import annotations\nclass GlobalGestureMap:\n	def __init__(self): self._map = {}; self.saved = 0\n	def save(self): self.saved += 1\n" + g, ic.__dict__)
exec("from __future__ import annotations\n" + cut("class _AllGestureMappingsRetriever", "\n#: Maps registered"), ic.__dict__)
class Manager:
	_captureFunc = None
	def __init__(self): self.userGestureMap = ic.GlobalGestureMap(); self.localeGestureMap = ic.GlobalGestureMap()
	def getAllGestureMappings(self, obj=None, ancestors=None):
		return ic._AllGestureMappingsRetriever(obj or focus, ancestors or []).results
ic.manager = Manager()

# Things that have shortcuts.
def cmd(doc, cat=None):
	def f(self, gesture): raise AssertionError("a command ran")
	f.__doc__ = doc
	if cat: f.category = cat
	return f
class AppModule(ScriptableObject):
	appName = "thunderbird"
	script_sharedAltV = cmd("Folders: displays the menu of unread inbox folders", "Thunderbird+")
	script_sharedAltC = cmd("Folders: displays the accounts menu", "Thunderbird+")
	script_hidden = cmd(None)
class Commands(ScriptableObject):
	script_other = cmd("Another alt+v command", "System")
	script_core = cmd(None)
	for i in range(30): locals()[f"script_x{i}"] = cmd(f"Filler {i}", f"Cat {i % 5}")
	del i
mod("appModules"); AppModule.__module__ = "appModules.thunderbird"; mod("appModules.thunderbird", AppModule=AppModule)
Commands.__module__ = "globalCommands"
tb, gc = AppModule(), Commands()
tb.bind("kb:alt+v", "sharedAltV"); tb.bind("kb:alt+c", "sharedAltC"); tb.bind("kb:alt+h", "hidden")
gc.bind("kb:alt+v", "other"); gc.bind("kb:downArrow", "core")
mod("globalCommands", commands=gc, configProfileActivationCommands=ScriptableObject(), Commands=Commands)
focus = types.SimpleNamespace(appModule=tb, treeInterceptor=None, _gestureMap={})
mod("api", getFocusObject=lambda: focus, getFocusAncestors=lambda: [])
class GP(ScriptableObject):
	def terminate(self): pass
gph = mod("globalPluginHandler", GlobalPlugin=GP, runningPlugins=set())

said, answers, asked = [], [], []
def ask(text, title, style):
	asked.append(text); return answers.pop(0)
class SettingsDialog(wx.Dialog):
	_instances = weakref.WeakKeyDictionary()
	class DialogState(enum.IntEnum): CREATED = 0; DESTROYED = 1
	def __init__(self, parent, resizeable=False):
		super().__init__(None); SettingsDialog._instances[self] = 0
		s = wx.BoxSizer(); self.makeSettings(s); self.SetSizer(s); self.postInit()
	def onOk(self, evt): SettingsDialog._instances[self] = 1
class BH:
	def __init__(self, o): self.sizer = wx.BoxSizer(o)
	def addButton(self, parent, label): b = wx.Button(parent, label=label); self.sizer.Add(b); return b
@contextlib.contextmanager
def autoThaw(w):
	w.Freeze(); yield; w.Thaw()
class Block:
	Context = types.SimpleNamespace(MODAL_DIALOG_OPEN=1, SECURE_MODE=2)
	@staticmethod
	def when(*a): return lambda f: f
mainFrame = types.SimpleNamespace(prevFocus=None, prevFocusAncestors=None)
def popup(cls):
	mainFrame.prevFocus, mainFrame.prevFocusAncestors = focus, []; cls(None); mainFrame.prevFocus = None
mainFrame.popupSettingsDialog = popup
gui = mod("gui", mainFrame=mainFrame, messageBox=ask, blockAction=Block); gui.__path__ = []
gui.guiHelper = mod("gui.guiHelper", autoThaw=autoThaw, ButtonHelper=BH, SPACE_BETWEEN_ASSOCIATED_CONTROL_HORIZONTAL=5, SPACE_BETWEEN_ASSOCIATED_CONTROL_VERTICAL=5)
mod("gui.settingsDialogs", SettingsDialog=SettingsDialog)
mod("logHandler", log=log); mod("keyboardHandler"); mod("keyLabels"); mod("ui", message=said.append)
mod("scriptHandler", script=lambda description, gesture: lambda f: f)
addons = {"appModules.thunderbird": "ThunderbirdPlus"}
def getCodeAddon(m): return types.SimpleNamespace(manifest={"summary": addons[m.__name__]})
mod("addonHandler", getCodeAddon=getCodeAddon)
load("gui.inputGestures", os.path.join(src, "inputGestures.py"))
sf = load("shortcutFinder", os.path.join(here, "addon", "globalPlugins", "shortcutFinder.py"))

class G:
	isModifier = False
	def __init__(self, name, func=None):
		self.displayName = name; self.script = func
		n = ic.normalizeGestureIdentifier("kb:" + name); self.normalizedIdentifiers = ["kb(desktop)" + n[2:], n]
def pump(ms=700):
	wx.CallLater(ms, app.ExitMainLoop); app.MainLoop()
app.SetExitOnFrameDelete(False)
p = sf.GlobalPlugin()
def press(name, func=None):
	said.clear(); asked.clear()
	p.script_findShortcut(None)
	mg = G("alt"); mg.isModifier = True
	assert ic.manager._captureFunc(mg) is False
	own = G("NVDA+alt+g", p.script_findShortcut)
	assert ic.manager._captureFunc(own) is False and ic.manager._captureFunc, "held key ignored"
	assert ic.manager._captureFunc(G(name, func)) is False
	pump(); assert ic.manager._captureFunc is None
	return said[1:]
def leaf(d): return d.tree.GetItemText(d.tree.GetSelection())

r = press("alt+v", tb.script_sharedAltV); d = sf.findOpenDialog(); print(r)
assert "unread inbox" in r[0] and "1 other command uses" in r[0] and leaf(d) == "alt+v (all layouts)"
assert d.removeButton.Enabled
r = press("alt+c"); print("dialog open:", r); assert "accounts menu" in r[0]
r = press("alt+q"); print("dialog open:", r); assert "No command in this list" in r[0]
press("alt+v"); 
assert len(d.gesturesVM.filteredGestures) == 2
row = next(i for i, c in enumerate(d.gesturesVM.filteredGestures) if c.displayName == "Thunderbird+")
d.tree.SelectItem(d.tree.GetItemByIndex((row, 0, 0))); assert leaf(d) == "alt+v (all layouts)"
d.onRemove(None); d.onOk(None); d.Destroy(); d = None
print("map after Remove + OK:", ic.manager.userGestureMap._map)
assert ic.manager.userGestureMap._map["kb:alt+v"] == [("appModules.thunderbird", "AppModule", None)]
assert not sf.findOpenDialog()
gc._gestureMap.pop("kb:alt+v"); answers[:] = [wx.YES]
r = press("alt+v"); print("restore:", asked); assert asked and not ic.manager.userGestureMap._map["kb:alt+v"]
answers[:] = [wx.YES]
r = press("alt+h", tb.script_hidden); print("hidden:", asked); assert ("appModules.thunderbird", "AppModule", None) in ic.manager.userGestureMap._map["kb:alt+h"]
r = press("downArrow", gc.script_core); print(r); assert "built into NVDA" in r[0]
r = press("alt+q"); print(r); assert "in thunderbird" in r[0]
r = press("escape"); print(r); assert r == ["Cancelled"]
print("ALL PASSED")
sys.stdout.flush(); os._exit(0)
