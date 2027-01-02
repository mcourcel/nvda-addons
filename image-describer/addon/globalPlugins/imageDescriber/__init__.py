"""NVDA+Alt+I on a picture in File Explorer or on a web page: Claude describes it.

Pressed again on the same picture, the description is repeated without asking
Claude again. Pressed twice quickly, it opens in a window to read at leisure.
"""

import os
import threading
import time

import api
import globalPluginHandler
import globalVars
import ui
import winUser
import wx
from logHandler import log
from scriptHandler import getLastScriptRepeatCount, script

from . import claude, explorer, web

DESKTOP_CLASSES = ("Progman", "WorkerW")
EXPLORER_CLASSES = ("CabinetWClass", "ExploreWClass")


SCROLL_WAIT = 500  # milliseconds for the browser to draw the picture after scrolling
CAPTURE_LIFE = 60  # seconds. What's on the screen can change, so those descriptions don't last.


def pictureKey(path):
	info = os.stat(path)
	return path, info.st_mtime_ns, info.st_size


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = "Claude Image Describer"

	def __init__(self):
		super().__init__()
		self._descriptions = {}  # picture -> (description, when to forget it or None)
		self._working = None  # the picture being described
		self._openWindow = False  # show the description in a window when it comes
		self._process = None
		self._closed = False

	def terminate(self):
		self._closed = True
		if self._process and self._process.poll() is None:
			self._process.kill()
		super().terminate()

	@script(
		description="Has Claude describe the picture you're on in File Explorer or on a web page. "
		"Pressed twice, shows the description in a window",
		gesture="kb:NVDA+alt+i",
	)
	def script_describePicture(self, gesture):
		if globalVars.appArgs.secure:
			ui.message("Not available on secure screens")
			return
		again = getLastScriptRepeatCount() > 0
		focus = api.getFocusObject()
		hwnd = winUser.getAncestor(focus.windowHandle, winUser.GA_ROOT)
		windowClass = winUser.getClassName(hwnd)
		if windowClass in DESKTOP_CLASSES + EXPLORER_CLASSES:
			self._describeFile(hwnd, windowClass, again)
		elif focus.treeInterceptor:
			self._describeOnPage(focus, again)
		else:
			ui.message("Go to a picture in File Explorer or on a web page first")

	def _describeFile(self, hwnd, windowClass, again):
		try:
			path = explorer.focusedFile(hwnd, windowClass in DESKTOP_CLASSES)
		except Exception:
			log.exception("Image describer: could not get the file from Explorer")
			path = None
		if not path:
			ui.message("Could not tell which file you're on")
			return
		if os.path.splitext(path)[1].lower() not in claude.EXTENSIONS or not os.path.isfile(path):
			ui.message("Not a picture")
			return
		self._request(pictureKey(path), os.path.basename(path), again, self._work, lambda: claude.preparePicture(path))

	def _describeOnPage(self, focus, again):
		try:
			graphic = web.currentGraphic(focus)
			picture = graphic and web.WebPicture(
				graphic, getattr(focus.treeInterceptor, "documentConstantIdentifier", None))
		except Exception:
			log.exception("Image describer: could not get the picture from the page")
			ui.message("Could not tell which picture you're on")
			return
		if not picture:
			ui.message("Not a picture")
			return
		self._request(picture.key, picture.title, again, self._workOnPage, picture)

	def _request(self, key, title, again, work, source):
		description, expires = self._descriptions.get(key, (None, None))
		if description and (expires is None or time.monotonic() < expires):
			self._present(title, description, again)
		elif self._working:
			if again and key == self._working:
				self._openWindow = True
			elif key == self._working:
				ui.message("Still describing it")
			else:
				ui.message("Still describing another picture")
		else:
			self._working = key
			self._openWindow = False
			ui.message("Describing")
			self._start(work, key, title, source)

	def _start(self, work, *args):
		threading.Thread(target=work, args=args, daemon=True).start()

	def _workOnPage(self, key, title, picture):
		try:
			data = picture.download()
		except Exception as e:
			# No addresses in the log: they can be private.
			log.debug(f"Image describer: no download ({type(e).__name__}), looking at the screen")
			if not self._closed:
				wx.CallAfter(self._scrollToPicture, key, title, picture)
			return
		self._work(key, title, lambda: data)

	def _scrollToPicture(self, key, title, picture):
		try:
			picture.scrollIntoView()
		except Exception:
			log.debugWarning("Image describer: could not scroll", exc_info=True)
		wx.CallLater(SCROLL_WAIT, self._capture, key, title, picture)

	def _capture(self, key, title, picture):
		if self._closed:
			return
		try:
			image = picture.capture()
		except claude.DescribeError as e:
			self._finished(key, title, None, str(e))
		except Exception:
			log.exception("Image describer: could not capture the picture")
			self._finished(key, title, None, "Could not get the picture")
		else:
			self._start(self._work, key, title, lambda: claude.encodePicture(image), CAPTURE_LIFE)

	def _work(self, key, title, getPicture, life=None):
		description = error = None
		try:
			description = claude.describe(*getPicture(), self._started)
		except claude.DescribeError as e:
			error = str(e)
		except Exception:
			log.exception("Image describer failed")
			error = "Could not describe the picture"
		if not self._closed:
			wx.CallAfter(self._finished, key, title, description, error, life)

	def _started(self, process):
		self._process = process
		if self._closed:
			process.kill()

	def _finished(self, key, title, description, error, life=None):
		self._working = self._process = None
		if self._closed:
			return
		if error:
			ui.message(error)
			return
		self._descriptions[key] = description, life and time.monotonic() + life
		self._present(title, description, self._openWindow)

	def _present(self, title, description, inWindow):
		if inWindow:
			ui.browseableMessage(description, title)
		else:
			ui.message(description)
