"""Runs the add-on against NVDA's installed liblouis and tables, with the NVDA modules stubbed."""
import ctypes as C, os, sys, types, time
NVDA = r"C:\Program Files\NVDA"
lib = C.CDLL(os.path.join(NVDA, "liblouis.dll"))
W = lib.lou_charSize()
enc = {2: "utf-16-le", 4: "utf-32-le"}[W]
TD = os.path.join(NVDA, "louis", "tables")
def louis_translate(tables, text, typeform=None, cursorPos=0, mode=0):
	t = ",".join(os.path.join(TD, x) for x in tables).encode("mbcs")
	raw = text.encode(enc); n = len(raw) // W; m = max(n * 20, 100)
	ib = C.create_string_buffer(raw + b"\0" * W); ob = C.create_string_buffer(m * W)
	il, ol, cp = C.c_int(n), C.c_int(m), C.c_int(cursorPos)
	ip, op = (C.c_int * m)(), (C.c_int * max(n, 1))()
	tf = None
	if typeform is not None:
		tf = (C.c_ushort * m)(*typeform)
	assert lib.lou_translate(t, ib, C.byref(il), ob, C.byref(ol), tf, None, op, ip, C.byref(cp), mode), text
	return ob.raw[: ol.value * W].decode(enc), list(ip[: ol.value]), list(op[:n]), cp.value
louis = types.SimpleNamespace(translate=louis_translate, dotsIO=4, noUndefined=128)
def orig(tableList, inbuf, typeform=None, cursorPos=None, mode=0):
	b, a, c, d = louis_translate(tableList, inbuf, typeform, cursorPos or 0, mode | 4)
	return [ord(x) & 255 for x in b], a, c, None if cursorPos is None else d
def mod(name, **k):
	m = types.ModuleType(name); m.__dict__.update(k); sys.modules[name] = m; return m
lang = {"en-us-g2.ctb": "en_US", "fr-bfu-comp6.utb": "fr"}
lh = mod("louisHelper", louis=louis, translate=orig, TranslationMode=types.SimpleNamespace(NONE=0), getTableLanguage=lang.get)
mod("globalVars", appDir=NVDA); mod("languageHandler", getLanguage=lambda: "en")
mod("logHandler", log=types.SimpleNamespace(exception=lambda m: (_ for _ in ()).throw(sys.exc_info()[1])))
class GP:
	def terminate(self): pass
mod("globalPluginHandler", GlobalPlugin=GP)
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "addon", "globalPlugins"))
import brailleEmojiNames as B
plug = B.GlobalPlugin(); tr = lh.translate
EN = ["en-us-g2.ctb", "braille-patterns.cti"]; FR = ["fr-bfu-comp6.utb", "braille-patterns.cti"]
def cells(t, T=EN): return orig(T, t)[0]
print("char size", W, "raw coffee cells", len(cells("\u2615 ")), "with selector", len(cells("\u2615\ufe0f ")))
cases = [("\u2615 Morning ", "hot beverage Morning "), ("\u2615\ufe0f Morning ", "hot beverage Morning "),
	("\U0001f6a8 Sale ends ", "police car light Sale ends "), ("Sale\U0001f6a8now ", "Sale police car light now "),
	("\U0001f44d\U0001f3fd ok ", "thumbs up medium skin tone ok "), ("\U0001f1e8\U0001f1e6 ", "flag Canada "),
	("\u2615\u2615 ", "hot beverage hot beverage ")]
for text, want in cases:
	for tf in (None, [0] * len(text)):
		for cur in [None, *range(len(text) + 1)]:
			c, b2r, r2b, cc = tr(EN, text, typeform=tf, cursorPos=cur)
			assert c == cells(want), (ascii(text), want)
			assert len(b2r) == len(c) and len(r2b) == len(text)
			assert all(0 <= p < len(text) for p in b2r) and all(0 <= p < len(c) for p in r2b)
			assert b2r == sorted(b2r) and r2b == sorted(r2b)
			assert (cc is None) == (cur is None)
	print("ok", want)
# Routing: every cell of the name leads to the emoji, and the next word to itself.
c, b2r, r2b, _ = tr(EN, "\u2615 Morning ")
assert b2r[0] == 0 and r2b[0] == 0 and b2r[r2b[2]] == 2
for plain in ("Plain text ", "caf\u00e9 \u201cquoted\u201d \u2013 \u20ac5 ", ""):
	assert tr(EN, plain) == orig(EN, plain), ascii(plain)
fr = B._namesForTable(FR[0]); frName = dict(fr["\u2615"])["\u2615"]; print("French:", ascii(frName))
assert tr(FR, "\u2615 ")[0] == cells(frName + " ", FR)
assert tr(EN, "\ufe0f")[0] is not None
t = time.perf_counter()
for _ in range(1000): tr(EN, "\U0001f6a8 Sale ends tonight, everything must go ")
print("ms per line", time.perf_counter() - t)
plug.terminate(); assert lh.translate is orig
print("ALL PASSED")
