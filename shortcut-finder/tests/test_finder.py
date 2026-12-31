"""Tests the add-on with the installed NVDA's own dialog and commands, without starting NVDA.
Nothing is shown, the focus is not taken, and nothing is saved.
python tests/test_finder.py [addon folder ...]  also loads the program support of those add-ons."""
import sys
addonFolders = sys.argv[1:]
from nvda_env import *
import importlib.util
from types import SimpleNamespace as NS
wx.Window.SetFocus = lambda self: None
wx.Window.Raise = lambda self: None
wx.Dialog.Show = lambda self, show=True: True
keepAlive = wx.Frame(None)
import addonHandler, appModules, appModuleHandler, vision, globalPluginHandler, globalCommands, keyboardHandler, baseObject
from scriptHandler import script
import gui, gui.settingsDialogs
from gui.inputGestures import InputGesturesDialog

addons = {}
def getCodeAddon(obj=None, frameDist=1):
    file = (getattr(obj, "__file__", None) or "") if obj else sys._getframe(1).f_code.co_filename
    for folder, addon in addons.items():
        if os.path.normcase(file).startswith(os.path.normcase(folder)): return addon
    raise addonHandler.AddonError("not an add-on")
addonHandler.getCodeAddon = getCodeAddon
addonHandler.initTranslation = lambda: None
fake = tempfile.mkdtemp()
pathlib.Path(fake, "fakeprogram.py").write_text('''
import appModuleHandler
from scriptHandler import script
class AppModule(appModuleHandler.AppModule):
    @script(description="Fake folders", category="Fake", gesture="kb:alt+v")
    def script_folders(self, gesture): raise AssertionError("a command ran")
    @script(gesture="kb:alt+j")
    def script_hidden(self, gesture): raise AssertionError("a command ran")
    @script(description="Fake title", gesture="kb:NVDA+t")
    def script_title(self, gesture): raise AssertionError("a command ran")
''')
addons[fake] = NS(path=fake, manifest={"summary": "Fake Add-on"})
appModules.__path__.insert(0, fake)
for folder in addonFolders:
    addons[folder] = NS(path=folder, manifest={"summary": os.path.basename(folder)})
    appModules.__path__.insert(0, os.path.join(folder, "appModules"))

import languageHandler; languageHandler.getLanguage = lambda: "en"
import UIAHandler; UIAHandler.handler = MagicMock()
inputCore.initialize()
speech.speech._speechState = speech.speech.SpeechState()
manager = inputCore.manager
saves = []
manager.userGestureMap = inputCore.GlobalGestureMap(); manager.userGestureMap.save = lambda: saves.append(1)
manager.localeGestureMap = inputCore.GlobalGestureMap()
braille.handler = NS(display=None)
vision.handler = NS(getActiveProviderInstances=lambda: [])
class Focus(baseObject.ScriptableObject):
    processID = 1; treeInterceptor = None; appModule = None; sleepMode = False
focus = Focus()
api.getFocusObject = lambda: focus
api.getFocusAncestors = lambda: []
said, asked, answers = [], [], []
ui.message = lambda text, *a, **k: said.append(text)
gui.messageBox = lambda text, *a, **k: (asked.append(text), answers.pop(0))[1]
frame = NS(prevFocus=None, prevFocusAncestors=None)
def popup(cls):
    frame.prevFocus, frame.prevFocusAncestors = focus, []
    cls(None)
    frame.prevFocus = None
frame.popupSettingsDialog = popup
gui.mainFrame = frame
def failed(*a, **k): traceback.print_exc(); os._exit(1)
logHandler.log.exception = failed
def warning(text, *a, **k):
    if "Shortcut Finder" in text: print(text); traceback.print_exc(limit=-3, file=sys.stdout)
logHandler.log.debugWarning = warning

spec = importlib.util.spec_from_file_location("globalPlugins.shortcutFinder", here.parent / "addon/globalPlugins/shortcutFinder.py")
sf = importlib.util.module_from_spec(spec); sys.modules[spec.name] = sf; spec.loader.exec_module(sf)
plugin = sf.GlobalPlugin()
globalPluginHandler.runningPlugins = {plugin}
app.SetExitOnFrameDelete(False)

def press(keys, func=None, wait=900):
    said.clear(); asked.clear()
    plugin.script_findShortcut(None)
    ids = [inputCore.normalizeGestureIdentifier(p + keys) for p in ("kb(desktop):", "kb:")]
    assert manager._captureFunc(NS(isModifier=True)) is False
    assert manager._captureFunc(NS(isModifier=False, script=plugin.script_findShortcut)) is False and manager._captureFunc
    assert manager._captureFunc(NS(isModifier=False, script=func, normalizedIdentifiers=ids, displayName=keys)) is False
    wx.CallLater(wait, app.ExitMainLoop); app.MainLoop()
    assert manager._captureFunc is None
    dialog = sf.findOpenDialog()
    print(f"{keys}: {asked + said[1:]}")
    return dialog, " ".join(asked + said[1:])
def close(dialog, ok=False):
    (dialog.onOk if ok else dialog.onCancel)(None); dialog.Destroy()
    del dialog
    for d in list(gui.settingsDialogs.SettingsDialog._instances): gui.settingsDialogs.SettingsDialog._instances.pop(d, None)
def leaf(d): return d.tree.GetItemText(d.tree.GetSelection())
def row(d): return d.tree.getSelectedItemData()

# A program that isn't running, found from another one.
# The first search loads everything.
d, text = press("alt+v", wait=4000)
assert "Not used here" in text and "in " in row(d)[0].displayName and "alt+v" in leaf(d) and d.removeButton.Enabled
import appModules.fakeprogram as fp
names = [(c.displayName, s.displayName) for c in d.gesturesVM.filteredGestures for s in c.scripts]
print("   ", names)
assert ("Fake, in fakeprogram", "Fake folders") in names
if any("thunderbirdPlusG5" in f for f in addonFolders):
    assert any("thunderbird" in c and "unread inbox" in n for c, n in names), "the real Thunderbird add-on"
i = [c.displayName for c in d.gesturesVM.filteredGestures].index("Fake, in fakeprogram")
d.tree.SelectItem(d.tree.GetItemByIndex((i, 0, 0)))
d.onRemove(None)
# Search again before OK: the removed one must not come back.
said.clear(); d2, text = press("alt+v"); assert "Fake folders" not in text and sf.findOpenDialog() is d
close(d, ok=True)
expected = [("appModules.fakeprogram", "AppModule", None)]
assert manager.userGestureMap._map["kb:alt+v"] == expected and saves
program = object.__new__(fp.AppModule); baseObject.ScriptableObject.__init__(program)
program.appName = "fakeprogram"

# Back in that program, the removed shortcut can be restored.
focus.appModule = program
if hasattr(fp.AppModule, "terminate"): fp.AppModule.terminate = lambda self: None
answers[:] = [wx.YES]
d, text = press("alt+v"); assert "removed from: Fake Add-on" in text and not manager.userGestureMap._map["kb:alt+v"]
# The command that runs comes first, with the others after it.
d, text = press("NVDA+t", program.script_title)
assert text.startswith("NVDA+t: Fake title") and "1 other command uses it here" in text; close(d)
focus.appModule = None
d, text = press("NVDA+t", globalCommands.commands.script_title)
assert "Reports the title" in text and "elsewhere" in text; close(d)
# A command with no description, in an add-on.
d, text = press("alt+j"); assert "hidden (the add-on gives no description)" in text
d.onRemove(None); close(d, ok=True)
assert manager.userGestureMap._map["kb:alt+j"] == expected
answers[:] = [wx.YES]
d, text = press("alt+j"); assert "in any program, because it was removed" in text and not manager.userGestureMap._map["kb:alt+j"]
# Browse mode, from outside it.
d, text = press("h"); assert "moves to the next heading" in text; close(d)
# NVDA's own unnamed commands, and nothing at all.
from editableText import EditableText
d, text = press("downArrow", EditableText().script_caret_moveByLine); assert "built into NVDA" in text and not d
d, text = press("control+alt+shift+f11"); assert "in any program" in text and not d
d, text = press("escape"); assert text == "Cancelled"
# Every shortcut NVDA has must give a list without an error.
keys = {inputCore.normalizeGestureIdentifier(g) for c in sf.allClasses() for g in (c.__dict__.get(f"_{c.__name__}__gestures") or {})}
d = InputGesturesDialog(None); t = time.time(); shown = 0
for key in keys: shown += bool(sf.showMatches(d, [key], sf.findEverywhere([key])))
print(f"{len(keys)} shortcuts searched, {shown} with commands to show, {(time.time() - t) / len(keys) * 1000:.0f} ms each")
print("ALL PASSED"); sys.stdout.flush(); os._exit(0)
