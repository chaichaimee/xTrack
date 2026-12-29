# profiles.py

import wx
import ui
import addonHandler
from .xTrackCore import load_config, save_config, get_config_path

addonHandler.initTranslation()


class ProfileBar:
	"""A row that fills a dialog's settings from a named profile.

	controls is an ordered dict of name to control. afterSet(name) is called after each value is
	applied, so that a control whose choices depend on it can be refilled first.
	"""

	def __init__(self, dialog, key, controls, builtIns, afterSet):
		self.dialog = dialog
		self.config_key = "Profiles" + key
		self.controls = controls
		self.built_ins = builtIns
		self.after_set = afterSet
		self.sizer = wx.BoxSizer(wx.HORIZONTAL)
		self.sizer.Add(wx.StaticText(dialog, label=_("Profile:")), 0, wx.ALIGN_CENTER_VERTICAL | wx.ALL, 5)
		self.choice = wx.Choice(dialog, choices=[])
		self.choice.Bind(wx.EVT_CHOICE, self.on_choose)
		self.sizer.Add(self.choice, 1, wx.ALL, 5)
		saveButton = wx.Button(dialog, label=_("Save profile..."))
		saveButton.Bind(wx.EVT_BUTTON, self.on_save)
		self.sizer.Add(saveButton, 0, wx.ALL, 5)
		deleteButton = wx.Button(dialog, label=_("Delete profile"))
		deleteButton.Bind(wx.EVT_BUTTON, self.on_delete)
		self.sizer.Add(deleteButton, 0, wx.ALL, 5)
		self.refill()

	def user_profiles(self):
		profiles = load_config(get_config_path()).get(self.config_key, {})
		return profiles if isinstance(profiles, dict) else {}

	def store(self, profiles):
		path = get_config_path()
		config = load_config(path)
		config[self.config_key] = profiles
		return save_config(path, config)

	def refill(self, selected=""):
		# The first entry means "no profile": the settings stay as they are.
		names = [_("Custom")] + list(self.built_ins)
		names += sorted(name for name in self.user_profiles() if name not in names)
		self.choice.Set(names)
		if not self.choice.SetStringSelection(selected):
			self.choice.SetSelection(0)

	def on_choose(self, event):
		name = self.choice.GetStringSelection()
		values = self.built_ins.get(name) or self.user_profiles().get(name)
		if not values:
			return
		for controlName, control in self.controls.items():
			if controlName not in values:
				continue
			if isinstance(control, wx.CheckBox):
				control.SetValue(bool(values[controlName]))
			else:
				control.SetStringSelection(values[controlName])
			self.after_set(controlName)

	def on_save(self, event):
		with wx.TextEntryDialog(self.dialog, _("Profile name:"), _("Save profile")) as entry:
			if entry.ShowModal() != wx.ID_OK:
				return
			name = entry.GetValue().strip()
		if not name or name in self.built_ins or name == _("Custom"):
			ui.message(_("Choose another name"))
			return
		profiles = self.user_profiles()
		profiles[name] = {
			controlName: control.GetValue() if isinstance(control, wx.CheckBox) else control.GetStringSelection()
			for controlName, control in self.controls.items()
		}
		if self.store(profiles):
			self.refill(name)
			ui.message(_("Profile saved"))
		else:
			ui.message(_("The profile could not be saved"))

	def on_delete(self, event):
		name = self.choice.GetStringSelection()
		profiles = self.user_profiles()
		if name not in profiles:
			ui.message(_("Only your own profiles can be deleted"))
			return
		del profiles[name]
		if self.store(profiles):
			self.refill()
			ui.message(_("Profile deleted"))
