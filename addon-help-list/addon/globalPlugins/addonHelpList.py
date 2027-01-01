"""Add-on Help List: pick an installed add-on from a list and read its help file."""

import html
import os
import tempfile

import addonHandler
import globalPluginHandler
import gui
import languageHandler
import ui
import wx
from gui import blockAction
from logHandler import log
from scriptHandler import script

TITLE = "Add-on Help List"
EXTENSIONS = (".html", ".htm", ".md", ".txt")


def helpFileIn(folder, docFileName=None, anyPage=False):
	"""The help file directly inside a folder, or None.
	anyPage also accepts a web page with another name than readme."""
	try:
		files = sorted(e.name for e in os.scandir(folder) if e.is_file())
	except OSError:
		return None
	byName = {name.lower(): name for name in files}
	wanted = [docFileName.lower()] if docFileName else []
	wanted += [stem + ext for stem in ("readme", "help", "index") for ext in EXTENSIONS]
	for name in wanted:
		if name in byName:
			return os.path.join(folder, byName[name])
	if anyPage:
		for name in files:
			if name.lower().endswith((".html", ".htm")):
				return os.path.join(folder, name)
	return None


def findHelp(path, docFileName=None):
	"""Find an add-on's help file: (file, language code if it is a foreign one), or None.
	NVDA itself only looks in the folders for its own language and English."""
	docs = os.path.join(path, "doc")
	language = languageHandler.getLanguage()
	languages = list(dict.fromkeys((language, language.split("_")[0], "en")))
	for code in languages:
		found = helpFileIn(os.path.join(docs, code), docFileName, anyPage=True)
		if found:
			return found, None
	found = helpFileIn(docs, docFileName, anyPage=True) or helpFileIn(path, docFileName)
	if found:
		return found, None
	try:
		others = sorted(e.name for e in os.scandir(docs) if e.is_dir())
	except OSError:
		return None
	for code in others:
		# Folders can also hold licences or pictures; only a language has a description.
		description = languageHandler.getLanguageDescription(code)
		found = description and helpFileIn(os.path.join(docs, code), docFileName, anyPage=True)
		if found:
			return found, description
	return None


def collect():
	"""Every installed add-on: a sorted list of (label, file), and the names of those without help."""
	withHelp, without = [], []
	for addon in addonHandler.getAvailableAddons():
		try:
			name = addon.manifest["summary"] or addon.name
			found = findHelp(addon.path, addon.manifest.get("docFileName"))
			if not found:
				without.append(name)
				continue
			file, language = found
			notes = [language] if language else []
			if addon.isDisabled:
				notes.append("disabled")
			withHelp.append((f"{name} ({', '.join(notes)})" if notes else name, file))
		except Exception:
			log.exception(f"Add-on Help List could not look at {addon!r}")
	withHelp.sort(key=lambda item: item[0].lower())
	without.sort(key=str.lower)
	return withHelp, without


def markdownToPage(file, title):
	"""Turn a Markdown help file into a web page in the temporary folder, and return its path."""
	with open(file, encoding="utf-8-sig", errors="replace") as f:
		text = f.read()
	try:
		import markdown
		body = markdown.markdown(text, extensions=["extra", "sane_lists"])
	except Exception:
		log.debugWarning("Add-on Help List shows Markdown as plain text", exc_info=True)
		body = f'<pre style="white-space: pre-wrap">{html.escape(text)}</pre>'
	page = os.path.join(tempfile.gettempdir(), "nvdaAddonHelp.html")
	with open(page, "w", encoding="utf-8") as f:
		f.write(
			f'<!DOCTYPE html>\n<html><head><meta charset="utf-8"><title>{html.escape(title)}</title></head>'
			f"<body>\n{body}\n</body></html>",
		)
	return page


def openHelp(file, title):
	try:
		if file.lower().endswith(".md"):
			file = markdownToPage(file, title)
		os.startfile(file)
	except Exception:
		log.exception(f"Add-on Help List could not open {file}")
		ui.message("Could not open this help file")


class HelpListDialog(wx.Dialog):
	instance = None
	#: The help file read last, where the list opens next time.
	lastFile = None

	def __init__(self, parent):
		super().__init__(parent, title=TITLE)
		HelpListDialog.instance = self
		self.items, without = collect()
		sizer = wx.BoxSizer(wx.VERTICAL)
		sizer.Add(wx.StaticText(self, label=f"&Help files ({len(self.items)}):"), flag=wx.ALL, border=8)
		self.list = wx.ListBox(self, choices=[label for label, file in self.items], size=self.FromDIP(wx.Size(500, 350)))
		sizer.Add(self.list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
		if without:
			sizer.Add(wx.StaticText(self, label=f"Add-ons &without a help file ({len(without)}):"), flag=wx.ALL, border=8)
			self.without = wx.TextCtrl(
				self, value="\n".join(without), style=wx.TE_MULTILINE | wx.TE_READONLY, size=self.FromDIP(wx.Size(500, 90)),
			)
			sizer.Add(self.without, 0, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
		buttons = wx.BoxSizer(wx.HORIZONTAL)
		openButton = wx.Button(self, wx.ID_OPEN, "&Open")
		openButton.SetDefault()
		buttons.Add(openButton)
		buttons.Add(wx.Button(self, wx.ID_CANCEL, "Close"), flag=wx.LEFT, border=8)
		sizer.Add(buttons, flag=wx.ALL | wx.ALIGN_RIGHT, border=8)
		self.SetSizerAndFit(sizer)
		if self.items:
			files = [file for label, file in self.items]
			self.list.SetSelection(files.index(self.lastFile) if self.lastFile in files else 0)
		else:
			openButton.Disable()
		self.Bind(wx.EVT_BUTTON, self.onOpen, id=wx.ID_OPEN)
		self.list.Bind(wx.EVT_LISTBOX_DCLICK, self.onOpen)
		self.Bind(wx.EVT_BUTTON, lambda evt: self.Close(), id=wx.ID_CANCEL)
		self.Bind(wx.EVT_CLOSE, self.onClose)
		self.CentreOnScreen()
		self.list.SetFocus()

	def onOpen(self, evt):
		index = self.list.GetSelection()
		if index == wx.NOT_FOUND:
			return
		label, file = self.items[index]
		HelpListDialog.lastFile = file
		self.Close()
		# Once the list is gone, so that focus does not go back to the old program after the browser opens.
		wx.CallLater(100, openHelp, file, label)

	def onClose(self, evt):
		HelpListDialog.instance = None
		self.Destroy()


def showList():
	if HelpListDialog.instance:
		HelpListDialog.instance.Raise()
		return
	gui.mainFrame.prePopup()
	try:
		HelpListDialog(gui.mainFrame).Show()
	finally:
		gui.mainFrame.postPopup()


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = TITLE

	def __init__(self):
		super().__init__()
		self.menuItem = None
		try:
			self.menu = gui.mainFrame.sysTrayIcon.toolsMenu
			self.menuItem = self.menu.Append(wx.ID_ANY, "Add-on &help list...", "Read the help files of your add-ons")
			gui.mainFrame.sysTrayIcon.Bind(wx.EVT_MENU, self.onMenu, self.menuItem)
		except Exception:
			log.debugWarning("Add-on Help List has no menu item", exc_info=True)

	def terminate(self):
		if HelpListDialog.instance:
			HelpListDialog.instance.Close()
		if self.menuItem:
			try:
				self.menu.Remove(self.menuItem)
			except Exception:
				pass
		super().terminate()

	@blockAction.when(blockAction.Context.SECURE_MODE, blockAction.Context.WINDOWS_LOCKED)
	def onMenu(self, evt):
		wx.CallAfter(showList)

	@script(description="Lists the help files of all installed add-ons", gesture="kb:NVDA+alt+h")
	@blockAction.when(blockAction.Context.SECURE_MODE, blockAction.Context.WINDOWS_LOCKED)
	def script_showList(self, gesture):
		wx.CallAfter(showList)
