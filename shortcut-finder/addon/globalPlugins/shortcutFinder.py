"""Shortcut Finder: press a shortcut and go to it in NVDA's Input Gestures dialog."""

import addonHandler
import api
import globalCommands
import globalPluginHandler
import gui
import inputCore
import sys
import ui
import wx
from gui import blockAction
from gui.inputGestures import InputGesturesDialog
from gui.settingsDialogs import SettingsDialog
from logHandler import log
from scriptHandler import script

TITLE = "Shortcut Finder"
TIMEOUT_MS = 15000


def scriptOwner(func):
	"""The class that defines a script, and the script's name. The class is None for emulated keys."""
	name = func.__name__
	instance = getattr(func, "__self__", None)
	if instance is not None:
		for cls in type(instance).__mro__:
			if name in cls.__dict__:
				return cls, name[7:]
	return None, name[7:]


def isSameScript(info, owner):
	cls, name = owner
	if info.scriptName != name:
		return False
	# A gesture map can name a parent or child of the class that defines the script.
	return cls is None or issubclass(info.cls, cls) or issubclass(cls, info.cls)


def addonName(cls):
	"""The name of the add-on that defines a class, or None if it is part of NVDA."""
	try:
		return addonHandler.getCodeAddon(sys.modules[cls.__module__]).manifest["summary"]
	except Exception:
		return None


def findOpenDialog():
	for dialog, state in list(SettingsDialog._instances.items()):
		if isinstance(dialog, InputGesturesDialog) and state == SettingsDialog.DialogState.CREATED and dialog:
			return dialog
	return None


def showMatches(dialog, gids):
	"""Limit the dialog to the commands that use one of these gestures.
	Returns a list of (category, command, gesture) as they are now in the tree."""
	vm = dialog.gesturesVM
	categories = []
	matches = []
	for cat in vm.allGestures:
		found = []
		for command in cat.scripts:
			for gesture in getattr(command, "gestures", ()):
				if getattr(gesture, "normalizedGestureIdentifier", None) in gids:
					found.append((command, gesture))
					break
		if found:
			# The same kind of copy that the dialog's own filter makes.
			copy = type(cat)(cat.displayName, {})
			copy.scripts = [command for command, gesture in found]
			categories.append(copy)
			matches.extend((copy, command, gesture) for command, gesture in found)
	if matches:
		dialog.tree.Unselect()
		# Empty the filter box without filtering again. Typing in it brings all the commands back.
		dialog.filterCtrl.ChangeValue("")
		vm.filteredGestures = categories
	return matches


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	scriptCategory = TITLE

	def __init__(self):
		super().__init__()
		self._captor = None
		self._timer = None

	def terminate(self):
		self._stopCapture()
		super().terminate()

	@script(
		description="Finds a shortcut in the Input Gestures dialog: press this, then the shortcut to find",
		gesture="kb:NVDA+alt+g",
	)
	@blockAction.when(blockAction.Context.MODAL_DIALOG_OPEN, blockAction.Context.SECURE_MODE)
	def script_findShortcut(self, gesture):
		if inputCore.manager._captureFunc:
			# Input Gestures is already waiting for a shortcut to add.
			ui.message("NVDA is already waiting for a shortcut")
			return
		self._captor = self._capture
		inputCore.manager._captureFunc = self._captor
		self._timer = wx.CallLater(TIMEOUT_MS, self._timedOut)
		ui.message("Press the shortcut to find, or Escape to cancel")

	def _stopCapture(self):
		if self._captor and inputCore.manager and inputCore.manager._captureFunc is self._captor:
			inputCore.manager._captureFunc = None
		self._captor = None
		if self._timer:
			self._timer.Stop()
			self._timer = None

	def _timedOut(self):
		self._timer = None
		if self._captor:
			self._stopCapture()
			ui.message("Shortcut search cancelled")

	def _capture(self, gesture):
		"""Called by NVDA for each key press. Returning False means that nothing else happens.
		This is on NVDA's input thread, so the work is passed to the main one."""
		if gesture.isModifier:
			return False
		func = gesture.script
		if func is not None and getattr(func, "__func__", None) is GlobalPlugin.script_findShortcut:
			# Our own shortcut, still held down.
			return False
		inputCore.manager._captureFunc = None
		wx.CallAfter(self._captured, gesture, func)
		return False

	def _captured(self, gesture, func):
		self._stopCapture()
		gids = list(gesture.normalizedIdentifiers)
		if "kb:escape" in gids:
			ui.message("Cancelled")
			return
		try:
			self._find(gids, gesture.displayName, func)
		except Exception:
			log.exception("Shortcut Finder failed")
			ui.message("Shortcut Finder had an error. Details are in the NVDA log")

	def _find(self, gids, name, func):
		dialog = findOpenDialog()
		if dialog:
			# The focus is in NVDA's own window, so func says nothing about the program behind it.
			if not self._goTo(dialog, gids, name, None):
				ui.message(f"No command in this list uses {name}")
			return

		owner = scriptOwner(func) if func else None
		infos = [
			info
			for commands in inputCore.manager.getAllGestureMappings().values()
			for info in commands.values()
			if any(gid in gids for gid in info.gestures)
		]
		if owner and owner[0] and not any(isSameScript(info, owner) for info in infos):
			# What runs is a command without a description, which Input Gestures leaves out.
			addon = addonName(owner[0])
			if addon:
				if self._offerRemoval(gids, name, owner, addon):
					return
				if infos:
					# Let the focus go back to the program first, as the list depends on it.
					wx.CallLater(500, self._openDialog, gids, name, None)
				return
			if not infos:
				ui.message(
					f"{name} is built into NVDA here, as {owner[1]}. "
					"It is not in Input Gestures, so it can't be changed there",
				)
				return
		if infos:
			self._openDialog(gids, name, owner)
			return
		if not self._offerRestore(gids, name):
			app = getattr(api.getFocusObject().appModule, "appName", None) or "this program"
			ui.message(f"No NVDA command uses {name} in {app}")

	def _openDialog(self, gids, name, owner):
		gui.mainFrame.popupSettingsDialog(InputGesturesDialog)
		dialog = findOpenDialog()
		if not dialog or not self._goTo(dialog, gids, name, owner):
			ui.message(f"Could not find {name} in Input Gestures")

	def _goTo(self, dialog, gids, name, owner):
		matches = showMatches(dialog, gids)
		if not matches:
			return False
		target = next((m for m in matches if owner and isSameScript(m[1].scriptInfo, owner)), matches[0])
		tree = dialog.tree
		tree.doRefresh(postFilter=True, focus=target)
		# Open every command, so that the arrow keys reach each shortcut.
		for match in matches:
			tree.Expand(tree.GetItemByIndex(dialog.gesturesVM.getIndexInTree(match[:2] + (None,))))
		tree.SetFocus()
		text = f"{name}: {target[1].displayName}. Category: {target[0].displayName}."
		others = len(matches) - 1
		if others:
			text += f" {others} other {'command uses' if others == 1 else 'commands use'} it too."
		# After NVDA has read the dialog and the selected shortcut.
		wx.CallLater(500, ui.message, text)
		return True

	def _ask(self, text):
		return gui.messageBox(text, TITLE, wx.YES_NO | wx.NO_DEFAULT | wx.ICON_QUESTION) == wx.YES

	def _saveMap(self):
		try:
			inputCore.manager.userGestureMap.save()
		except Exception:
			log.exception("Shortcut Finder could not save the gestures")
			gui.messageBox("The change could not be saved.", TITLE, wx.OK | wx.ICON_ERROR)

	def _offerRemoval(self, gids, name, owner, addon):
		cls, scriptName = owner
		if not self._ask(
			f"{name} is used by the add-on {addon}, for a command called {scriptName}. "
			"The add-on gives it no description, so it is not in Input Gestures.\n\n"
			f"Remove {name} from this command? To get it back, search for {name} again.",
		):
			return False
		for gid in gids:
			inputCore.manager.userGestureMap.add(gid, cls.__module__, cls.__name__, None)
		self._saveMap()
		return True

	def _offerRestore(self, gids, name):
		"""If the user removed this shortcut from something in this program, offer it back."""
		focus = api.getFocusObject()
		here = [focus.appModule, focus.treeInterceptor, focus, *api.getFocusAncestors()]
		here.extend(globalPluginHandler.runningPlugins)
		here.append(globalCommands.commands)
		userMap = inputCore.manager.userGestureMap
		removed = [
			(gid, cls)
			for gid in gids
			for cls, scriptName in userMap.getScriptsForGesture(gid)
			if scriptName is None and any(isinstance(obj, cls) for obj in here if obj)
		]
		if not removed:
			return False
		owners = ", ".join(sorted({addonName(cls) or "NVDA" for gid, cls in removed}))
		if self._ask(
			f"No NVDA command uses {name} here, because it was removed from: {owners}.\n\n"
			"Put it back the way it was?",
		):
			for gid, cls in removed:
				userMap.remove(gid, cls.__module__, cls.__name__, None)
			self._saveMap()
		return True
