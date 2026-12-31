"""Shortcut Finder: press a shortcut and go to it in NVDA's Input Gestures dialog.

NVDA fills that dialog with the commands of the current program only. The dialog can change any command
that it is given, so commands found elsewhere are added to it as extra categories."""

import importlib
import pkgutil
import sys

import addonHandler
import api
import appModuleHandler
import baseObject
import globalCommands
import globalPluginHandler
import gui
import inputCore
import ui
import wx
from gui import blockAction
from gui.inputGestures import InputGesturesDialog, _CategoryVM, _ScriptVM
from gui.settingsDialogs import SettingsDialog
from logHandler import log
from scriptHandler import script

TITLE = "Shortcut Finder"
TIMEOUT_MS = 15000
#: Modules that would not load, so that they are not tried at every search.
_failedModules = set()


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


def loadEverything():
	"""Load the support for every program, as NVDA does when each one starts, so its commands can be seen."""
	for packageName in ("appModules", "NVDAObjects", "NVDAObjects.IAccessible", "NVDAObjects.UIA",
		"NVDAObjects.window", "virtualBuffers"):
		try:
			package = importlib.import_module(packageName)
			# Folders last: in an add-on they can be parts that only work once its main module has loaded them.
			names = [m.name for m in sorted(pkgutil.iter_modules(package.__path__), key=lambda m: m.ispkg)]
		except Exception:
			log.debugWarning(f"Shortcut Finder could not look in {packageName}", exc_info=True)
			continue
		for name in names:
			fullName = f"{packageName}.{name}"
			if fullName in sys.modules or fullName in _failedModules:
				continue
			try:
				importlib.import_module(fullName)
			except Exception:
				_failedModules.add(fullName)
				log.debugWarning(f"Shortcut Finder could not load {fullName}", exc_info=True)


def allClasses():
	"""Every loaded class that can have commands."""
	seen = set()
	waiting = [baseObject.ScriptableObject]
	while waiting:
		for cls in waiting.pop().__subclasses__():
			if cls not in seen:
				seen.add(cls)
				waiting.append(cls)
	# Leave out classes from before a plugin reload, and the ones NVDA makes up as it runs.
	# Gestures are saved by module and class name, so these could not be changed anyway.
	return [cls for cls in seen if getattr(sys.modules.get(cls.__module__), cls.__name__, None) is cls]


def ownerInClass(cls, scriptName):
	"""The class that defines a command, which can be a parent of the class with the shortcut."""
	attribute = "script_" + scriptName
	return next((c for c in cls.__mro__ if attribute in c.__dict__), None)


def findEverywhere(gids, active=None):
	"""Every command that uses one of these gestures, in any program: a dict of (class, name) to gestures.
	active is the command that the shortcut runs now, if known."""
	loadEverything()
	normalize = inputCore.normalizeGestureIdentifier
	found = {}
	# The user's own changes come before the gestures that are built in.
	decided = set()

	def add(cls, scriptName, gid):
		owner = ownerInClass(cls, scriptName)
		if owner and (owner, gid) not in decided and (cls, gid) not in decided:
			gestures = found.setdefault((owner, scriptName), [])
			if gid not in gestures:
				gestures.append(gid)

	for gestureMap in (inputCore.manager.userGestureMap, inputCore.manager.localeGestureMap):
		entries = [(cls, gid, name) for gid in gids for cls, name in gestureMap.getScriptsForGesture(gid)]
		for cls, gid, scriptName in entries:
			if scriptName and not scriptName.startswith("kb:"):
				add(cls, scriptName, gid)
		decided.update((cls, gid) for cls, gid, scriptName in entries)

	for cls in allClasses():
		for attribute in (f"_{cls.__name__}__gestures", "_scriptDecoratorGestures"):
			for gesture, scriptName in (cls.__dict__.get(attribute) or {}).items():
				if scriptName and normalize(gesture) in gids:
					add(cls, scriptName, normalize(gesture))
	# Shortcuts that running programs and add-ons have set up as they go.
	for instance in (*globalPluginHandler.runningPlugins, *list(appModuleHandler.runningTable.values())):
		for gid in gids:
			func = instance._gestureMap.get(gid)
			if func:
				add(type(instance), func.__name__[7:], gid)
	if active and active[0] and active not in found:
		found[active] = [gids[-1]]
	return found


def describe(cls, scriptName):
	"""The name and category to show for a command, or None for NVDA's own unnamed ones, such as the arrows."""
	func = getattr(cls, "script_" + scriptName)
	addon = addonName(cls)
	name = func.__doc__
	if not name:
		if not addon:
			return None
		name = f"{scriptName} (the add-on gives no description)"
	category = inputCore._AllGestureMappingsRetriever.getScriptCategory(cls, func)
	module = cls.__module__.removeprefix("nvdaBuiltin.").split(".")
	if module[0] == "appModules":
		place = module[1]
	elif addon:
		place = f"add-on {addon}"
	elif module[0] == "NVDAObjects" and len(module) > 1:
		place = module[-1].strip("_")
	else:
		place = None
	return name, f"{category}, in {place}" if place else category


def addElsewhere(vm, found):
	"""Add the commands that the dialog doesn't have, in categories marked as being from elsewhere."""
	listed = [command for cat in vm.allGestures for command in cat.scripts if isinstance(command, _ScriptVM)]
	for (cls, scriptName), gids in found.items():
		same = [c for c in listed if c.scriptInfo.cls is cls and c.scriptInfo.scriptName == scriptName]
		if any(
			g.normalizedGestureIdentifier in gids
			for c in same
			# A removed gesture was there until the user took it out, and OK has not been pressed yet.
			for g in (*c.gestures, *c.removedGestures.values())
			if hasattr(g, "normalizedGestureIdentifier")
		):
			continue
		description = describe(cls, scriptName)
		if not description:
			continue
		info = inputCore.AllGesturesScriptInfo(cls, scriptName)
		info.displayName, info.category = description
		info.gestures = list(gids)
		for cat in vm.allGestures:
			if getattr(cat, "isElsewhere", False) and cat.displayName == info.category:
				break
		else:
			cat = _CategoryVM(info.category, {})
			cat.isElsewhere = True
			vm.allGestures.append(cat)
		cat.scripts.append(_ScriptVM(info.displayName, info))


def showMatches(dialog, gids, found):
	"""Limit the dialog to the commands that use one of these gestures.
	Returns a list of (category, command, gesture) as they are now in the tree, this program's first."""
	vm = dialog.gesturesVM
	addElsewhere(vm, found)
	categories = []
	matches = []
	for cat in sorted(vm.allGestures, key=lambda cat: getattr(cat, "isElsewhere", False)):
		inCategory = []
		for command in cat.scripts:
			for gesture in getattr(command, "gestures", ()):
				if getattr(gesture, "normalizedGestureIdentifier", None) in gids:
					inCategory.append((command, gesture))
					break
		if inCategory:
			# The same kind of copy that the dialog's own filter makes.
			copy = type(cat)(cat.displayName, {})
			copy.isElsewhere = getattr(cat, "isElsewhere", False)
			copy.scripts = [command for command, gesture in inCategory]
			categories.append(copy)
			matches.extend((copy, command, gesture) for command, gesture in inCategory)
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
		description="Finds a shortcut from any program in the Input Gestures dialog: press this, then the shortcut to find",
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
				ui.message(f"No command in Input Gestures uses {name}, in any program")
			return

		active = scriptOwner(func) if func else None
		if not active:
			removed = self._removedFrom(gids, self._objectsHere())
			if removed:
				if not self._offerRestore(name, removed, "here"):
					# Let the focus go back to the program first, as the list depends on it.
					wx.CallLater(500, self._openDialog, gids, name, None, True)
				return
		self._openDialog(gids, name, active)

	def _openDialog(self, gids, name, active, quiet=False):
		found = findEverywhere(gids, active)
		usedHere = any(
			gid in gids
			for commands in inputCore.manager.getAllGestureMappings().values()
			for info in commands.values()
			for gid in info.gestures
		)
		if usedHere or any(describe(*owner) for owner in found):
			gui.mainFrame.popupSettingsDialog(InputGesturesDialog)
			dialog = findOpenDialog()
			if not dialog or not self._goTo(dialog, gids, name, active):
				ui.message(f"Could not find {name} in Input Gestures")
			return
		if quiet:
			return
		if active and active[0]:
			ui.message(
				f"{name} is built into NVDA here, as {active[1]}. "
				"It is not in Input Gestures, so it can't be changed there",
			)
			return
		removed = self._removedFrom(gids)
		if removed:
			self._offerRestore(name, removed, "in any program")
			return
		ui.message(f"No command in Input Gestures uses {name}, in any program")

	def _goTo(self, dialog, gids, name, active):
		matches = showMatches(dialog, gids, findEverywhere(gids, active))
		if not matches:
			return False
		running = next((m for m in matches if active and isSameScript(m[1].scriptInfo, active)), None)
		target = running or matches[0]
		tree = dialog.tree
		tree.doRefresh(postFilter=True, focus=target)
		# Open everything, so that the arrow keys reach each shortcut.
		for match in matches:
			tree.Expand(tree.GetItemByIndex(dialog.gesturesVM.getIndexInTree((match[0], None, None))))
			tree.Expand(tree.GetItemByIndex(dialog.gesturesVM.getIndexInTree(match[:2] + (None,))))
		tree.SetFocus()

		text = f"{name}: {target[1].displayName}. Category: {target[0].displayName}."
		if active and active[0] and not running:
			text = f"Here, NVDA itself uses {name}, as {active[1]}, and that can't be changed. Also, {text}"
		elif target[0].isElsewhere and not running:
			text = f"Not used here. {text}"
		others = [m for m in matches if m is not target]
		elsewhere = sum(m[0].isElsewhere for m in others)
		here = len(others) - elsewhere
		if here:
			text += f" {here} other {'command uses' if here == 1 else 'commands use'} it here."
		if elsewhere:
			text += f" {elsewhere} {'command uses' if elsewhere == 1 else 'commands use'} it elsewhere."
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

	def _objectsHere(self):
		focus = api.getFocusObject()
		objects = [focus.appModule, focus.treeInterceptor, focus, *api.getFocusAncestors()]
		objects.extend(globalPluginHandler.runningPlugins)
		objects.append(globalCommands.commands)
		return [obj for obj in objects if obj]

	def _removedFrom(self, gids, objects=None):
		"""Where the user has removed these gestures: from these objects, or from anything."""
		return [
			(gid, cls)
			for gid in gids
			for cls, scriptName in inputCore.manager.userGestureMap.getScriptsForGesture(gid)
			if scriptName is None and (objects is None or any(isinstance(obj, cls) for obj in objects))
		]

	def _offerRestore(self, name, removed, where):
		owners = ", ".join(sorted({addonName(cls) or "NVDA" for gid, cls in removed}))
		if not self._ask(
			f"No NVDA command uses {name} {where}, because it was removed from: {owners}.\n\n"
			"Put it back the way it was?",
		):
			return False
		for gid, cls in removed:
			inputCore.manager.userGestureMap.remove(gid, cls.__module__, cls.__name__, None)
		self._saveMap()
		return True
