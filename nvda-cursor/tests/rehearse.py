"""Run the plugin with the installed NVDA's own modules, without starting NVDA.
Speech, mouse and clicks are recorded, never performed."""
import tempfile, sys, os, builtins, gettext, time, types, pathlib, ctypes, traceback
NV = r"C:\Program Files\NVDA"
here = pathlib.Path(__file__).resolve().parent
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
sys.path[:0] = [os.path.join(NV, "library.zip"), NV]
os.add_dll_directory(NV)
for n, f in (("_", lambda s: s), ("pgettext", lambda c, s: s), ("ngettext", lambda a, b, n: a if n == 1 else b), ("npgettext", lambda c, a, b, n: a if n == 1 else b)): setattr(builtins, n, f)
sys.frozen = "windows_exe"
import globalVars
globalVars.appDir = NV; globalVars.appPid = os.getpid()
globalVars.appArgs = types.SimpleNamespace(secure=False, configPath=tempfile.mkdtemp(), logLevel=0, logFileName=None, disableAddons=True, launcher=False, debugLogging=False, noLogging=True, minimal=True, language="en", copyPortableConfig=False)
import wx
app = wx.App()
import monkeyPatches
monkeyPatches.applyMonkeyPatches()
import NVDAState, config, logHandler, core
config.initialize()
# NVDA's modules import each other in circles.  Each failed try leaves more of them loaded, so keep trying.
import importlib
from unittest.mock import MagicMock
# Screen curtain and magnifier play no part here, and are what keeps the circle from closing.
import importlib.abc, importlib.machinery
class Blank(importlib.abc.MetaPathFinder, importlib.abc.Loader):
    def find_spec(self, name, path=None, target=None):
        if name.split(".")[0] in ("screenCurtain", "_magnifier", "requests", "pyphen", "bleak", "winrt"): return importlib.machinery.ModuleSpec(name, self, is_package=True)
    def create_module(self, spec): return MagicMock(__path__=[], __spec__=spec, __name__=spec.name)
    def exec_module(self, module): pass
sys.meta_path.insert(0, Blank())
os.chdir(NV)
left = ["speech", "synthDriverHandler", "gui.blockAction", "ui", "inputCore", "braille", "NVDAObjects", "gui", "api", "mouseHandler"]
for _n in range(12):
    for m in list(left):
        try: importlib.import_module(m); left.remove(m)
        except Exception as e:
            for k in [k for k in sys.modules if k == 'gui' or k.startswith('gui.')]: del sys.modules[k]
            last = (m, repr(e)[:150])
    if not left: break
else: print("still failing", left, last)
import api, winUser, speech, braille, ui, mouseHandler, inputCore, scriptHandler, queueHandler
sys.path.insert(0, str(here.parent / "addon" / "globalPlugins"))
import jawsStyleCursor as J
print("loaded with NVDA modules, python", sys.version.split()[0])
heard, mouse, clicks = [], [], []
target = ctypes.windll.user32.FindWindowW(None, "Cursor test window")
assert target, "test window not found"
fg = [target]; repeat = [0]
winUser.getForegroundWindow = lambda: fg[0]
winUser.setCursorPos = lambda x, y: mouse.append((x, y))
winUser.getCursorPos = lambda: [100, 130]
speech.speakText = lambda t, *a, **k: heard.append(t)
speech.speakSpelling = lambda t, *a, **k: heard.append("spell:" + t)
ui.message = lambda t, *a, **k: heard.append(t)
speech.speakMessage = ui.message
ui.message = lambda t, *a, **k: (heard.append(t), braille.handler.message(t))
import languageHandler; languageHandler.setLanguage("en")
config.conf["braille"]["translationTable"] = "en-us-g2.ctb"
import brailleTables; brailleTables.initialize()
from braille.extensions import filter_displayDimensions
import braille.brailleHandler as BH
handler = braille.handler = BH.handler = BH.BrailleHandler()
handler._table = brailleTables.getTable("en-us-g2.ctb")
def size(v): return type(v)(numRows=1, numCols=32)
filter_displayDimensions.register(size)
handler._writeCells = lambda cells: None
restored = []
handler.initialDisplay = lambda: (restored.append(1), handler.mainBuffer.clear(), handler.mainBuffer.update(), handler.update())
def shown():
    which = "message" if handler.buffer is handler.messageBuffer else "line"
    return f"{which} {handler.buffer.windowRawText!r} cursor cell {handler._cursorPos}"
mouseHandler.doPrimaryClick = lambda *a: clicks.append(("left", mouse[-1]))
mouseHandler.doSecondaryClick = lambda *a: clicks.append(("right", mouse[-1]))
J.getLastScriptRepeatCount = lambda: repeat[0]
queueHandler.queueFunction = lambda q, f, *a, **k: wx.CallAfter(f, *a)
p = J.GlobalPlugin()
def press(key, n=0, wait=True):
    repeat[0] = n
    g = types.SimpleNamespace(normalizedIdentifiers=[inputCore.normalizeGestureIdentifier("kb(desktop):" + key), inputCore.normalizeGestureIdentifier("kb:" + key)], identifiers=["kb:" + key])
    s = p.getScript(g)
    if not s: print(f"{key:24} not ours, goes to NVDA or the program"); return
    before = len(heard); t = time.perf_counter(); s(g)
    end = time.time() + 5
    while wait and time.time() < end and (p.pending or len(heard) == before): pump()
    print(f"{key:24} {round((time.perf_counter()-t)*1000):5} ms  {heard[before:]}  mouse {mouse[-1] if mouse else None}\n{'':25}braille {shown()}")
def pump(sec=0.01):
    loop = wx.GUIEventLoop(); act = wx.EventLoopActivator(loop); end = time.time() + sec
    while True:
        while loop.Pending(): loop.Dispatch()
        app.ProcessPendingEvents(); loop.ProcessIdle(); time.sleep(0.003)
        if time.time() >= end: break
    del act
def main():
    press("downArrow"); press("numpadMinus")
    for k in "downArrow downArrow numpad2 upArrow control+rightArrow control+rightArrow rightArrow leftArrow NVDA+numpad5 home end pageDown pageUp NVDA+upArrow alt+delete NVDA+pageUp numpad5".split(): press(k)
    pump(2); press("downArrow"); press("numpadDivide"); press("numpadMultiply"); print("clicks", clicks)
    press("a"); press("numpadMinus", 1); n = len(mouse); press("downArrow"); press("pageDown"); press("upArrow"); print("invisible moved the mouse:", len(mouse) != n)
    press("upArrow", wait=False); press("upArrow", wait=False); press("upArrow"); pump(.5)
    press("NVDA+downArrow"); press("numpadPlus"); press("downArrow")
    press("numpadMinus"); press("pageUp")
    handler.scrollForward(); print("pan right:", shown()); p._arrived(target, [], True, time.monotonic()); p._showBraille(moved=False); print("after a background refresh:", shown())
    for _ in range(3): handler.scrollForward(); pump(.4); print("pan right:", shown())
    handler.scrollBack(); pump(.4); print("pan back:", shown())
    handler.routeTo(3); pump(.4); print("routing cell 4:", shown(), "clicks", len(clicks)); handler.routeTo(handler._cursorPos); pump(.4); print("same button again: clicks", len(clicks), shown())
    handler.message("Battery low"); print("a message:", shown()); press("downArrow")
    from braille.regions.base import TextRegion
    r = TextRegion("focus moved"); r.obj = None; r.update(); handler._doNewObject([r]); p.event_gainFocus(types.SimpleNamespace(role=None), lambda: None); print("after a focus change:", shown())
    fg[0] = 1; press("downArrow"); pump(.1); print("after window change: mode", p.mode, heard[-1], shown(), "display given back", len(restored))
import addonHandler, glob, languageHandler
languageHandler.setLanguage("en")
bundle = addonHandler.AddonBundle(glob.glob(str(here.parent / "*.nvda-addon"))[0])
import addonAPIVersion
m = bundle.manifest
print("package read:", m["name"], m["version"], "errors:", m.errors, "for NVDA", m["minimumNVDAVersion"], "to", m["lastTestedNVDAVersion"], "running", addonAPIVersion.CURRENT, "oldest allowed", addonAPIVersion.BACK_COMPAT_TO)
try: main()
except Exception: traceback.print_exc()
p.terminate(); os._exit(0)
