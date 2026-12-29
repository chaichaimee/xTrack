# conversionSummary.py

import os
import wx
import ui
import addonHandler
from logHandler import log

addonHandler.initTranslation()


def buildSummaryText(results):
	failed = [result for result in results if not result.succeeded]
	done = [result for result in results if result.succeeded]
	lines = [_("{done} succeeded, {failed} failed").format(done=len(done), failed=len(failed))]
	lines.extend(_("Failed: {name}. {reason}").format(name=result.sourceName, reason=result.reason) for result in failed)
	for result in done:
		line = _("Done: {name}, saved as {output}").format(
			name=result.sourceName, output=os.path.basename(result.final_path))
		if result.note:
			line += ". " + result.note
		lines.append(line)
	return "\n".join(lines)


class ConversionSummaryDialog(wx.Dialog):
	"""Result of a finished queue, readable line by line."""

	def __init__(self, parent, results, retryFactory):
		super().__init__(parent, title=_("Summary"))
		self.retry_factory = retryFactory
		self.folders = [os.path.dirname(result.final_path) for result in results if result.succeeded]
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		self.text = wx.TextCtrl(
			self, value=buildSummaryText(results), size=(520, 260),
			style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_DONTWRAP,
		)
		mainSizer.Add(self.text, 1, wx.EXPAND | wx.ALL, 10)
		buttonSizer = wx.BoxSizer(wx.HORIZONTAL)
		if retryFactory:
			retryButton = wx.Button(self, label=_("&Retry failed files"))
			retryButton.Bind(wx.EVT_BUTTON, lambda event: self.EndModal(wx.ID_RETRY))
			buttonSizer.Add(retryButton, 0, wx.ALL, 5)
		if self.folders:
			folderButton = wx.Button(self, label=_("&Open output folder"))
			folderButton.Bind(wx.EVT_BUTTON, self.on_open_folder)
			buttonSizer.Add(folderButton, 0, wx.ALL, 5)
		closeButton = wx.Button(self, wx.ID_CANCEL, label=_("&Close"))
		buttonSizer.Add(closeButton, 0, wx.ALL, 5)
		mainSizer.Add(buttonSizer, 0, wx.ALIGN_CENTER | wx.ALL, 5)
		self.SetSizer(mainSizer)
		self.SetEscapeId(wx.ID_CANCEL)
		self.Fit()
		self.CentreOnScreen()
		self.text.SetFocus()

	def on_open_folder(self, event):
		try:
			os.startfile(self.folders[0])
		except OSError as error:
			log.error("xTrack: could not open %s: %s", self.folders[0], error)
			ui.message(_("The folder could not be opened"))
