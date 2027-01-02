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
heard, mouse, clicks = [], [], []
import api, speech, braille, ui, controlTypes, textInfos
import IAccessibleHandler, NVDAObjects.IAccessible
import speech.types, speech.speech
# The retry loop above can leave a submodule loaded but not attached to its package.
for _k in [k for k in sys.modules if k.startswith("speech.")]:
    if _k.count(".") == 1: setattr(sys.modules["speech"], _k.split(".")[1], sys.modules[_k])
