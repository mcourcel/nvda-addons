"""Runs the add-on on your real installed add-ons (only reading them), without starting NVDA.
Nothing is shown or opened and the focus is not taken."""
from nvda_env import *
import importlib.util
from types import SimpleNamespace as NS
wx.Window.SetFocus = lambda self: None
wx.Window.Raise = lambda self: None
shown = []
wx.Dialog.Show = lambda self, show=True: shown.append(self) or True
import addonHandler, languageHandler, gui
languageHandler.getLanguage = lambda: "en"
errors = []
logHandler.log.exception = lambda text, *a, **k: (errors.append(text), traceback.print_exc())
spec = importlib.util.spec_from_file_location("globalPlugins.addonHelpList", here.parent / "addon/globalPlugins/addonHelpList.py")
hl = importlib.util.module_from_spec(spec); sys.modules[spec.name] = hl; spec.loader.exec_module(hl)
root = pathlib.Path(os.environ["APPDATA"], "nvda", "addons")
folders = [p for p in root.iterdir() if (p / "manifest.ini").is_file()]
real = [addonHandler.Addon(str(p)) for p in folders + [here.parent / "addon"]]
addonHandler.getAvailableAddons = lambda *a, **k: iter(real)
items, without = hl.collect()
for label, file in items: print(f"{label}  ->  {os.path.relpath(file, root) if str(root) in file else file}")
print("WITHOUT:", "; ".join(without))
assert len(items) + len(without) == len(real) and not errors
for a in real:  # never worse than NVDA's own search
    own = a.getDocFilePath()
    if own: assert any(os.path.normcase(f) == os.path.normcase(own) for l, f in items), (a.name, own)
# Language choice
t = pathlib.Path(tempfile.mkdtemp())
for code in ("es", "fr", "licenses"): (t / "doc" / code).mkdir(parents=True); (t / "doc" / code / "readme.html").write_text("x")
assert hl.findHelp(str(t))[1] == languageHandler.getLanguageDescription("es")
languageHandler.getLanguage = lambda: "fr_CA"
assert hl.findHelp(str(t)) == (str(t / "doc/fr/readme.html"), None)
assert hl.findHelp(str(t / "nothing")) is None
# Menu, command, dialog, Open
class Frame(wx.Frame):
    def prePopup(self): pass
    def postPopup(self): pass
frame = Frame(None); frame.sysTrayIcon = wx.Frame(frame); frame.sysTrayIcon.toolsMenu = wx.Menu()
gui.mainFrame = frame
opened = []; os.startfile = opened.append
def spin(ms=400): wx.CallLater(ms, app.ExitMainLoop); app.MainLoop()
app.SetExitOnFrameDelete(False)
plugin = hl.GlobalPlugin()
assert plugin.menuItem and plugin.menu.GetMenuItemCount() == 1
assert plugin.getScript(NS(normalizedIdentifiers=[inputCore.normalizeGestureIdentifier("kb:NVDA+alt+h")]))
def run(pick):
    plugin.script_showList(None); spin()
    d = shown[-1]; start = d.list.GetSelection()
    plugin.script_showList(None); spin(100); assert shown[-1] is d  # no second copy
    d.list.SetSelection(pick)
    assert d.GetDefaultItem().GetId() == wx.ID_OPEN
    d.ProcessEvent(wx.CommandEvent(wx.wxEVT_BUTTON, wx.ID_OPEN)); spin()
    assert hl.HelpListDialog.instance is None
    return start
html_ = next(i for i, x in enumerate(items) if x[1].endswith(".html"))
md = next(i for i, x in enumerate(items) if x[1].endswith(".md"))
run(html_); assert opened[-1] == items[html_][1]
assert run(md) == html_
page = open(opened[-1], encoding="utf-8").read(); print("MARKDOWN PAGE:", page[:400])
assert "<h1" in page, "markdown was not converted"
plugin.script_showList(None); spin(); shown[-1].ProcessEvent(wx.CommandEvent(wx.wxEVT_BUTTON, wx.ID_CANCEL)); spin(100)
assert hl.HelpListDialog.instance is None
plugin.terminate(); assert plugin.menu.GetMenuItemCount() == 0
assert not errors
print("ALL PASSED"); sys.stdout.flush(); os._exit(0)
