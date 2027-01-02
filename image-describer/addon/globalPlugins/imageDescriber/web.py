"""Finds the picture you're on in a web page, and gets hold of it."""

import base64
import ctypes
import http.client
import os
import shutil
import tempfile
import time
import urllib.parse
import urllib.request
from ctypes import wintypes

import api
import controlTypes
import screenBitmap
import wx
from logHandler import log

from . import claude

MAX_BYTES = 30_000_000
DOWNLOAD_TIME = 20  # seconds in all
TRIES = 5
MIN_SIDE = 8  # smaller ones are spacers and placeholders
# Roles that can hide a picture inside them, when they have a label of their own.
HOLDERS = (controlTypes.Role.LINK, controlTypes.Role.BUTTON, controlTypes.Role.FIGURE)


def _graphicsIn(obj, budget):
	for child in obj.children:
		budget[0] -= 1
		if budget[0] < 0:
			return
		if child.role == controlTypes.Role.GRAPHIC:
			yield child
		else:
			yield from _graphicsIn(child, budget)


def _area(obj):
	location = obj.location
	return location.width * location.height if location else 0


def currentGraphic(focus):
	"""The graphic at the browse mode cursor, or None."""
	document = focus.treeInterceptor
	if document.passThrough:
		obj = focus
	else:
		obj = document.makeTextInfo("caret").NVDAObjectAtStart
	if obj is None or obj.role == controlTypes.Role.GRAPHIC:
		return obj
	if obj.role in HOLDERS:
		return max(_graphicsIn(obj, [60]), key=_area, default=None)
	return None


class WebPicture:
	def __init__(self, obj, page):
		self.obj = obj
		self.page = page if isinstance(page, str) else ""
		self.window = api.getForegroundObject().windowHandle
		self.title = obj.name or "Picture on a web page"
		attributes = getattr(obj, "IA2Attributes", None) or {}
		self.address = attributes.get("src", "")
		if self.address.startswith(("http:", "https:")):
			self.key = self.address
		else:
			self.key = (self.page, obj.windowHandle, getattr(obj, "IA2UniqueID", None), self.address)

	def download(self):
		"""(media type, bytes) from the picture's address. Raises if that can't be had."""
		if self.address.startswith("data:"):
			data = _dataAddress(self.address)
		elif self.address.startswith(("http:", "https:")):
			data = _fetch(self.address, self.page)
		else:
			raise claude.DescribeError("The picture has no address.")
		if data.lstrip()[:1] == b"<":
			raise claude.DescribeError("Got a page or a drawing, not a picture.")
		folder = tempfile.mkdtemp(prefix="imageDescriber")
		try:
			path = os.path.join(folder, "picture")
			with open(path, "wb") as f:
				f.write(data)
			return claude.preparePicture(path, MIN_SIDE)
		finally:
			shutil.rmtree(folder, ignore_errors=True)

	def scrollIntoView(self):
		self.obj.scrollIntoView()

	def capture(self):
		"""A wx.Image of the picture as it is on the screen. Main thread only."""
		obj = self.obj
		if api.getForegroundObject().windowHandle != self.window:
			raise claude.DescribeError("You left the page before I could look at the picture")
		obj.invalidateCache()
		location = obj.location
		if not location:
			raise claude.DescribeError("The picture is not on the screen")
		# Only the part that is inside the browser window and on a screen.
		area = wx.Rect(*location).Intersect(wx.Rect(*_windowRect(obj.windowHandle)))
		area = area.Intersect(wx.Rect(*_allScreens()))
		if min(area.width, area.height) < MIN_SIDE:
			if min(location.width, location.height) < MIN_SIDE:
				raise claude.DescribeError("The picture is too small to describe")
			raise claude.DescribeError("The picture is not on the screen")
		image = _screenImage(area.x, area.y, area.width, area.height)
		if not any(image.GetData()):
			raise claude.DescribeError(
				"The picture came out all black. If the screen curtain is on, turn it off and try again")
		return image


def _windowRect(hwnd):
	rect = wintypes.RECT()
	ctypes.windll.user32.GetWindowRect(wintypes.HWND(hwnd), ctypes.byref(rect))
	return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top


def _allScreens():
	metrics = ctypes.windll.user32.GetSystemMetrics
	return tuple(metrics(n) for n in (76, 77, 78, 79))  # the virtual screen


def _screenImage(left, top, width, height):
	try:
		# NVDA 2026.3's own way, which can see past the screen curtain.
		from contentRecog import RecogImageInfo
		from contentRecog.recogUi import _captureImage

		pixels = _captureImage(RecogImageInfo(left, top, width, height, 1))
	except Exception:
		log.debugWarning("Image describer: using the plain screen capture", exc_info=True)
		pixels = screenBitmap.ScreenBitmap(width, height).captureImage(left, top, width, height)
	raw = bytes(pixels)  # blue, green, red, unused
	rgb = bytearray(width * height * 3)
	rgb[0::3], rgb[1::3], rgb[2::3] = raw[2::4], raw[1::4], raw[0::4]
	return wx.Image(width, height, bytes(rgb))


def _dataAddress(address):
	kind, _comma, data = address.partition(",")
	data = urllib.parse.unquote_to_bytes(data)
	return base64.b64decode(data) if kind.endswith(";base64") else data


class _StayOpen:
	"""urllib asks the server to hang up after each answer, and ESET often
	breaks such connections before the answer has been read."""

	def putheader(self, header, *values):
		if header.lower() == "connection":
			values = ("keep-alive",)
		super().putheader(header, *values)


class _Http(_StayOpen, http.client.HTTPConnection):
	pass


class _Https(_StayOpen, http.client.HTTPSConnection):
	pass


class _HttpHandler(urllib.request.HTTPHandler):
	def http_open(self, request):
		return self.do_open(_Http, request)


class _HttpsHandler(urllib.request.HTTPSHandler):
	def https_open(self, request):
		return self.do_open(_Https, request)


_opener = urllib.request.build_opener(_HttpHandler, _HttpsHandler)


def _fetch(address, page):
	# Some sites only hand pictures to a browser that came from their own page.
	headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept": "image/*,*/*;q=0.5"}
	origin = urllib.parse.urlsplit(page)
	if origin.scheme in ("http", "https"):
		headers["Referer"] = f"{origin.scheme}://{origin.netloc.rpartition('@')[2]}/"
	address = urllib.parse.quote(address, safe="%/:=&?~#+!$,;'@()*[]")
	request = urllib.request.Request(address, headers=headers)
	deadline = time.monotonic() + DOWNLOAD_TIME
	for tries in range(TRIES, 0, -1):
		try:
			return _read(request, deadline)
		except OSError as e:
			# Security programs such as ESET drop some connections for no reason.
			dropped = isinstance(getattr(e, "reason", e), ConnectionError)
			if not dropped or tries == 1 or time.monotonic() > deadline:
				raise


def _read(request, deadline):
	data = bytearray()
	with _opener.open(request, timeout=10) as reply:
		size = reply.headers.get("Content-Length", "")
		while chunk := reply.read1(65536):
			data += chunk
			if len(data) > MAX_BYTES or time.monotonic() > deadline:
				raise claude.DescribeError("The picture is too big or too slow to download.")
	if size.isdigit() and len(data) < int(size):
		raise ConnectionResetError("The download stopped part way.")
	return bytes(data)
