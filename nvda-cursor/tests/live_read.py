"""Read real open windows with the collector, outside NVDA.  Reads only: no clicks, no mouse, no focus.
Usage: live_read.py [part of a title]   With a title, prints the lines; without, prints totals only."""
import sys, types, time, threading, ctypes, pathlib
from ctypes import wintypes
ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
sys.coinit_flags = 0
import comtypes, comtypes.client
comtypes.client.GetModule("UIAutomationCore.dll")
from comtypes.gen import UIAutomationClient as UIA
pkg = types.ModuleType("jsc"); pkg.__path__ = [str(pathlib.Path(__file__).parent.parent / "addon/globalPlugins/jawsStyleCursor")]
sys.modules["jsc"] = pkg
from jsc.collector import Collector
from jsc.screenModel import Screen
u = ctypes.windll.user32
wanted = sys.argv[1].lower() if len(sys.argv) > 1 else None
wins = []
@ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
def each(h, _):
    if u.IsWindowVisible(h) and not u.IsIconic(h):
        b = ctypes.create_unicode_buffer(300); u.GetWindowTextW(h, b, 300)
        c = ctypes.create_unicode_buffer(300); u.GetClassNameW(h, c, 300)
        r = wintypes.RECT(); u.GetWindowRect(h, ctypes.byref(r))
        if b.value and r.right - r.left > 50: wins.append((h, b.value, c.value, (r.left, r.top, r.right, r.bottom)))
    return True
u.EnumWindows(each, 0)
def run():
    col = Collector(UIA, comtypes.client.CreateObject)
    for h, title, cls, rect in wins:
        if wanted and wanted not in title.lower(): continue
        times = []
        for _ in range(2):
            t = time.perf_counter()
            try: segs, ok = col.collect(h, rect)
            except Exception as e: print("FAILED", cls, repr(e)[:120]); break
            times.append(round(time.perf_counter() - t, 2))
        else:
            s = Screen(h, segs, ok)
            print(f"class {cls}: {len(s.lines)} lines, {len(segs)} pieces, {col.count} controls, seconds {times}, complete {ok}, title length {len(title)}")
            if wanted:
                for l in s.lines[:70]: print(f"  y{l.y} x{l.xs[0]}: {l.spoken[:150]}")
t = threading.Thread(target=run); t.start(); t.join()
