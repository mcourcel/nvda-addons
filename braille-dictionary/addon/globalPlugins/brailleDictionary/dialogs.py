"""The dictionary dialogs, built on NVDA's own speech dictionary dialogs."""

import config
import gui
import wx
from gui import guiHelper
from gui.speechDict import DictionaryDialog, DictionaryEntryDialog

from . import engine


class BrailleEntryDialog(DictionaryEntryDialog):
	helpId = ""

	def __init__(self, parent, title, entry=None):
		super().__init__(parent, title=title)
		self.dotsCheckBox = wx.CheckBox(self, label="Replacement is braille &dots, such as 1-2-4 1-5")
		# Place it right after the replacement field, on screen and in the tab order.
		self.dotsCheckBox.MoveAfterInTabOrder(self.replacementTextCtrl)
		outer = self.commentTextCtrl.GetContainingSizer()
		column = self.GetSizer().GetChildren()[0].GetSizer()
		index = [item.GetSizer() for item in column.GetChildren()].index(outer)
		column.Insert(index, self.dotsCheckBox, border=guiHelper.SPACE_BETWEEN_VERTICAL_DIALOG_ITEMS, flag=wx.BOTTOM)
		if entry:
			dots = engine.formatDots(entry.replacement)
			self.patternTextCtrl.SetValue(entry.pattern)
			self.replacementTextCtrl.SetValue(dots or entry.replacement)
			self.dotsCheckBox.SetValue(dots is not None)
			self.commentTextCtrl.SetValue(entry.comment)
			self.caseSensitiveCheckBox.SetValue(entry.caseSensitive)
			self.setType(entry.type)
		self.GetSizer().Fit(self)

	def onOk(self, evt):
		cells = None
		if self.dotsCheckBox.GetValue():
			try:
				cells = engine.parseDots(self.replacementTextCtrl.GetValue())
			except ValueError:
				gui.messageBox(
					"Type the dots of each cell with a space between cells, such as 1-2-4 1-5 or 124 15. "
					"Use 0 for a blank cell.",
					"Dictionary Entry Error",
					wx.OK | wx.ICON_WARNING,
					self,
				)
				self.replacementTextCtrl.SetFocus()
				return
		self.dictEntry = None
		super().onOk(evt)
		if cells and self.dictEntry:
			self.dictEntry.replacement = cells


class BrailleDictionaryDialog(DictionaryDialog):
	helpId = ""

	def __init__(self, parent, dictionary, section):
		self._section = section
		super().__init__(parent, title="Braille dictionary", speechDict=dictionary)

	def makeSettings(self, settingsSizer):
		super().makeSettings(settingsSizer)
		for index in range(len(self.tempSpeechDict)):
			self._showRow(index)
		sHelper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)
		self.editFieldsCheckBox = sHelper.addItem(
			wx.CheckBox(self, label="&Use the dictionary where you type, such as edit fields and terminals"),
		)
		self.editFieldsCheckBox.SetValue(config.conf[self._section]["inEditFields"])

	def _showRow(self, index):
		entry = self.tempSpeechDict[index]
		dots = engine.formatDots(entry.replacement)
		values = (
			entry.comment,
			entry.pattern,
			f"dots {dots}" if dots else entry.replacement,
			self.offOn[int(entry.caseSensitive)],
			self.TYPE_LABELS[entry.type],
		)
		for column, value in enumerate(values):
			self.dictList.SetItem(index, column, value)

	def onAddClick(self, evt):
		dialog = BrailleEntryDialog(self, "Add Dictionary Entry")
		if dialog.ShowModal() == wx.ID_OK:
			self.tempSpeechDict.append(dialog.dictEntry)
			index = self.dictList.GetItemCount()
			self.dictList.InsertItem(index, "")
			self._showRow(index)
			selected = self.dictList.GetFirstSelected()
			if selected >= 0:
				self.dictList.Select(selected, on=0)
			self.dictList.Select(index)
			self.dictList.Focus(index)
			self.dictList.SetFocus()
		dialog.Destroy()

	def onEditClick(self, evt):
		index = self.dictList.GetFirstSelected()
		if index < 0:
			return
		dialog = BrailleEntryDialog(self, "Edit Dictionary Entry", self.tempSpeechDict[index])
		if dialog.ShowModal() == wx.ID_OK:
			self.tempSpeechDict[index] = dialog.dictEntry
			self._showRow(index)
			self.dictList.SetFocus()
		dialog.Destroy()

	def onOk(self, evt):
		if self.editFieldsCheckBox.GetValue() != config.conf[self._section]["inEditFields"]:
			config.conf[self._section]["inEditFields"] = self.editFieldsCheckBox.GetValue()
		super().onOk(evt)
