"""Real Chrome, real NVDA objects, pretend keys. Run it on an invisible desktop so it can't take the focus:
python run_hidden.py test_web.py output.txt 1"""
import sys, os, subprocess, tempfile, threading, functools, http.server, time, ctypes, types
from ctypes import wintypes
here = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, here)
class H(http.server.SimpleHTTPRequestHandler):
	protocol_version = "HTTP/1.1"
	def log_message(self, *a): pass
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=here + "/web"))
threading.Thread(target=srv.serve_forever, daemon=True).start()
from nvda_env import *
sys.path.insert(0, os.path.join(os.path.dirname(here), "addon", "globalPlugins"))
import screenBitmap, imageDescriber
from imageDescriber import claude, web
R = controlTypes.Role
p = subprocess.Popen([r"C:\Program Files\Google\Chrome\Application\chrome.exe", "--force-renderer-accessibility", "--no-first-run", "--user-data-dir=" + tempfile.mkdtemp(), f"http://127.0.0.1:{srv.server_port}/"])
fails = 0
def check(name, ok, info=""):
	global fails; fails += not ok; print("ok  " if ok else "FAIL", name, info)
try:
	time.sleep(6)
	u = ctypes.windll.user32; wins = []
	CB = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
	def child(h, l):
		if winUser.getClassName(h) == "Chrome_RenderWidgetHostHWND": wins.append(h)
		return True
	kid = CB(child)
	u.EnumWindows(CB(lambda h, l: u.EnumChildWindows(h, kid, 0) or True), 0)
	root = NVDAObjects.IAccessible.getNVDAObjectFromEvent(wins[0], -4, 0)
	found = {}
	def walk(o):
		for c in o.children:
			found[(c.role, c.name)] = c; walk(c)
	walk(root)
	url = root.IAccessibleObject.accValue(0)
	top = types.SimpleNamespace(windowHandle=winUser.getAncestor(wins[0], 2))
	api.getForegroundObject = lambda: top
	said, shown, sent = [], [], []
	ui.message = said.append; ui.browseableMessage = lambda t, title: shown.append((title, t))
	repeat = [0]; imageDescriber.getLastScriptRepeatCount = lambda: repeat[0]
	def fakeClaude(kind, data, onStart):
		sent.append((kind, data)); return "description %d" % len(sent)
	realDescribe, claude.describe = claude.describe, fakeClaude
	realDownload = web.WebPicture.download
	def download(self):
		try: return realDownload(self)
		except Exception as e: print("    no download:", repr(e)[:200], self.address[-40:]); raise
	web.WebPicture.download = download
	captures = []
	def fakeScreen(l, t, w, h):
		captures.append((l, t, w, h)); i = wx.Image(w, h); i.Replace(0, 0, 0, 1, 2, 3); return i
	web._screenImage = fakeScreen
	plugin = imageDescriber.GlobalPlugin.__new__(imageDescriber.GlobalPlugin)
	plugin._descriptions = {}; plugin._working = plugin._process = None; plugin._openWindow = plugin._closed = False
	loop = wx.GUIEventLoop(); wx.EventLoopBase.SetActive(loop)
	def press(obj, rep=0):
		ti = types.SimpleNamespace(passThrough=False, documentConstantIdentifier=url,
			makeTextInfo=lambda pos: types.SimpleNamespace(NVDAObjectAtStart=obj))
		focus = types.SimpleNamespace(windowHandle=wins[0], treeInterceptor=ti)
		api.getFocusObject = lambda: focus
		repeat[0] = rep; plugin.script_describePicture(None)
	def settle():
		end = time.time() + 8
		while plugin._working and time.time() < end:
			while loop.Pending(): loop.Dispatch()
			loop.ProcessIdle(); app.ProcessPendingEvents(); time.sleep(.01)
	def run(label, key, captured):
		n, c = len(sent), len(captures); said.clear(); press(found[key]); settle()
		check(label, len(sent) == n + 1 and (len(captures) > c) == captured and said[-1].startswith("description"), (said, captures[c:], sent[-1][0] if sent else None))
	run("plain img downloads", (R.GRAPHIC, "rel"), False)
	n = len(sent); press(found[(R.GRAPHIC, "rel")]); check("remembered", len(sent) == n and said[-1] == "description 1")
	press(found[(R.GRAPHIC, "rel")], 1); check("window", shown == [("rel", "description 1")], shown)
	run("graphic in link", (R.LINK, "linked"), False)
	run("srcset", (R.GRAPHIC, "pict"), False)
	run("data address", (R.GRAPHIC, "data"), False)
	run("svg is captured", (R.GRAPHIC, "vector"), True)
	run("css is captured", (R.GRAPHIC, "div"), True)
	if (R.GRAPHIC, "locked") in found:
		run("refused download is captured", (R.GRAPHIC, "locked"), True)
		run("far down is scrolled to", (R.GRAPHIC, "far"), True)
	said.clear(); press(found[(R.STATICTEXT, "Intro")]); check("text is not a picture", said == ["Not a picture"], said)
	top.windowHandle = 1; plugin._descriptions.clear(); said.clear()
	pic = found[(R.GRAPHIC, "vector")]; real = web.WebPicture
	class Left(real):
		def __init__(s, *a): super().__init__(*a); s.window = 2
	web.WebPicture = Left; press(pic); settle(); check("left the page", said[-1].startswith("You left"), said)
	web.WebPicture = real
	if "--claude" in sys.argv:
		text = realDescribe(*real(found[(R.GRAPHIC, "rel")], url).download()); print("Claude:", text); check("real description", "HELLO" in text.upper())
except Exception:
	traceback.print_exc(); fails += 1
finally:
	subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True)
print("failures:", fails)
