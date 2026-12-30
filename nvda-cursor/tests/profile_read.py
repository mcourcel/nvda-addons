import sys, pathlib, runpy, time
sys.argv = ["live_read.py", "zzzz"]
g = runpy.run_path(str(pathlib.Path(__file__).parent / "live_read.py"))
import threading, comtypes.client
C = g["Collector"]; 
orig_rows, orig_kids = C._visibleRows, C._children
def rows(self, e, clip, d):
    t = time.perf_counter(); r = orig_rows(self, e, clip, d); print("visibleRows", e.CachedClassName, clip, r, round(time.perf_counter()-t, 3)); return r
def kids(self, e, clip, d, cn=""):
    t = time.perf_counter(); n = self.count; orig_kids(self, e, clip, d, cn); dt = time.perf_counter()-t
    if dt > .02: print(" "*d, "children", e.CachedControlType, e.CachedClassName, self.count-n, round(dt, 3))
C._visibleRows, C._children = rows, kids
def run():
    col = C(g["UIA"], comtypes.client.CreateObject)
    for h, title, cls, rect in g["wins"]:
        if "cursor test" in title.lower(): 
            col.collect(h, rect, 6); print(len(col.out), col.complete)
            hit = col.client.ElementFromPointBuildCache(col._point(__import__("ctypes").wintypes.POINT, rect[0]+31, 282), col.cache)
            print("hit", hit.CachedControlType, hit.CachedClassName, hit.CachedName[:30])
t = threading.Thread(target=run); t.start(); t.join()
