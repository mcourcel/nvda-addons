"""Finds the file that has the focus in File Explorer or on the desktop."""

import ctypes
from ctypes import wintypes

import comtypes
import comtypes.client

user32 = ctypes.windll.user32
user32.FindWindowExW.argtypes = [wintypes.HWND, wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR]
user32.FindWindowExW.restype = wintypes.HWND

SID_TOP_LEVEL_BROWSER = comtypes.GUID("{4C96BE40-915C-11CF-99D3-00AA004AE837}")
SWC_DESKTOP = 8
SWFO_NEEDDISPATCH = 1


class IShellBrowser(comtypes.IUnknown):
	_iid_ = comtypes.GUID("{000214E2-0000-0000-C000-000000000046}")
	_methods_ = [
		comtypes.COMMETHOD([], comtypes.HRESULT, "GetWindow", (["out"], ctypes.POINTER(wintypes.HWND), "hwnd")),
	]


def _tabWindow(window):
	"""The handle of the tab a shell window object stands for."""
	provider = window._comobj.QueryInterface(comtypes.IServiceProvider)
	return provider.QueryService(SID_TOP_LEVEL_BROWSER, IShellBrowser).GetWindow()


def _shellWindow(hwnd, isDesktop):
	windows = comtypes.client.CreateObject("Shell.Application", dynamic=True).Windows()
	if isDesktop:
		found = ctypes.c_long()
		return windows.FindWindowSW(0, 0, SWC_DESKTOP, ctypes.byref(found), SWFO_NEEDDISPATCH)
	# Every tab of an Explorer window has the same HWND. The tab on show is
	# the first ShellTabWindowClass child.
	activeTab = user32.FindWindowExW(hwnd, None, "ShellTabWindowClass", None)
	matches = []
	for i in range(windows.Count):
		try:
			window = windows.Item(i)
			if window.HWND == hwnd:
				matches.append(window)
		except Exception:
			continue  # closing, or not a folder window
	if len(matches) > 1 and activeTab:
		for window in matches:
			if _tabWindow(window) == activeTab:
				return window
		return None  # better nothing than a picture from another tab
	return matches[0] if matches else None


def focusedFile(hwnd, isDesktop=False):
	"""Path of the item with the focus in this Explorer window, or None."""
	window = _shellWindow(hwnd, isDesktop)
	if window is None:
		return None
	item = window.Document.FocusedItem
	return item.Path if item else None
