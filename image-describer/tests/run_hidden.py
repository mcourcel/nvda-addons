# Run a script on a separate, invisible desktop: run_hidden.py script output desktopNumber
import ctypes,subprocess,sys
from ctypes import wintypes
u=ctypes.windll.user32; u.CreateDesktopW.restype=wintypes.HANDLE
h=u.CreateDesktopW("imgtest"+sys.argv[3],None,None,0,0x10000000,None); assert h
class S(ctypes.Structure):
    _fields_=[("cb",wintypes.DWORD),("r",wintypes.LPWSTR),("desk",wintypes.LPWSTR),("title",wintypes.LPWSTR)]+[(f"d{i}",wintypes.DWORD) for i in range(8)]+[("show",wintypes.WORD),("cb2",wintypes.WORD),("r2",ctypes.c_void_p),("i",wintypes.HANDLE),("o",wintypes.HANDLE),("e",wintypes.HANDLE)]
class P(ctypes.Structure): _fields_=[("p",wintypes.HANDLE),("t",wintypes.HANDLE),("pid",wintypes.DWORD),("tid",wintypes.DWORD)]
s=S();s.cb=ctypes.sizeof(S);s.desk="WinSta0\\imgtest"+sys.argv[3];p=P()
k=ctypes.windll.kernel32
cmd=ctypes.create_unicode_buffer(f'cmd /c ""{sys.executable}" {sys.argv[1]} > {sys.argv[2]} 2>&1"')
assert k.CreateProcessW(None,cmd,None,None,False,0x08000000,None,None,ctypes.byref(s),ctypes.byref(p)),k.GetLastError()
print("wait",k.WaitForSingleObject(wintypes.HANDLE(p.p),50000))
