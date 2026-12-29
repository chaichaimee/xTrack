# mp3Quality.py

import os
import threading
import wx
import ui
import addonHandler
from gui import guiHelper
from logHandler import log
from .xTrackCore import get_config_path, load_config, save_config, get_file_duration
from .ffmpegSupport import partPathFor
from .profiles import ProfileBar
from .conversionProgress import ConversionJob, ConversionProgressDialog

addonHandler.initTranslation()

OUTPUT_FOLDER_NAME = "Modified"
NAME_SUFFIX = "_modified"
MODE_AVERAGE, MODE_CONSTANT, MODE_VARIABLE = 0, 1, 2
AVERAGE_RATES = (32, 40, 48, 56, 64, 80, 96, 112, 128, 130, 140, 160, 175, 192, 224, 256, 320)
CONSTANT_RATES = (32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)
# Typical bitrate range of each LAME quality level, from -q:a 0 to -q:a 9.
VARIABLE_RANGES = (
	"220-260", "190-250", "170-210", "150-195", "140-185",
	"120-150", "100-130", "80-120", "70-105", "45-85",
)
CHANNEL_ARGS = (
	["-ac", "2", "-joint_stereo", "1"],
	["-ac", "2", "-joint_stereo", "0"],
	["-ac", "1"],
)
SAMPLE_RATES = (8000, 11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000)
DEFAULT_RATES = {MODE_AVERAGE: "130", MODE_CONSTANT: "128", MODE_VARIABLE: VARIABLE_RANGES[4]}


def findFiles(paths, extensions, outputFolderName):
	"""Matching files among paths; folders are searched with their subfolders, except earlier output folders."""
	found = []

	def reportScanError(error):
		log.error("xTrack: could not scan %s: %s", error.filename, error)

	def matches(name):
		stem, extension = os.path.splitext(name.lower())
		return extension in extensions and not stem.endswith(".xtrack_part")

	for path in paths:
		if os.path.isdir(path):
			for root, folders, names in os.walk(path, onerror=reportScanError):
				folders[:] = sorted(name for name in folders if name.lower() != outputFolderName.lower())
				found.extend(os.path.join(root, name) for name in sorted(names) if matches(name))
		elif os.path.isfile(path) and matches(path):
			found.append(path)
	return found


def uniqueOutputPath(folder, baseName, reservedPaths=(), extension=".mp3"):
	candidate = os.path.join(folder, baseName + extension)
	counter = 1
	while os.path.exists(candidate) or os.path.normcase(candidate) in reservedPaths:
		candidate = os.path.join(folder, f"{baseName}_{counter}{extension}")
		counter += 1
	return candidate


class Mp3QualityDialog(wx.Dialog):
	dialog_title = _("MP3 Quality Modifier")
	extensions = (".mp3",)
	wildcard = "MP3 (*.mp3)|*.mp3"
	output_folder_name = OUTPUT_FOLDER_NAME

	def __init__(self, parent, selectedPaths, libsPath):
		super().__init__(parent, title=self.dialog_title)
		self.libs_path = libsPath
		self.config_path = get_config_path()
		self.files = []
		self.progress_factory = None
		self.is_closed = False
		self.init_ui()
		self.load_settings()
		self.addPaths(selectedPaths)

	def init_ui(self):
		mainSizer = wx.BoxSizer(wx.VERTICAL)

		self.browse_btn = wx.Button(self, label=_("Browse..."))
		self.browse_btn.Bind(wx.EVT_BUTTON, self.on_browse)
		mainSizer.Add(self.browse_btn, 0, wx.ALL, 5)

		mainSizer.Add(wx.StaticText(self, label=_("Files:")), 0, wx.ALL, 5)
		self.file_listbox = wx.ListBox(self, size=(450, 160), style=wx.LB_SINGLE | wx.LB_HSCROLL)
		mainSizer.Add(self.file_listbox, 1, wx.EXPAND | wx.ALL, 5)

		self.add_options(mainSizer)
		self.add_footer(mainSizer)

	def add_options(self, mainSizer):
		bitrateBox, bitrateHelper = self.addGroup(mainSizer, _("Bitrate"))
		self.mode_ctrl = bitrateHelper.addLabeledControl(
			_("Mode:"), wx.Choice, choices=[_("Average"), _("Constant"), _("Variable")]
		)
		self.mode_ctrl.Bind(wx.EVT_CHOICE, self.on_mode_changed)
		self.rate_ctrl = bitrateHelper.addLabeledControl(_("Rate (kbps):"), wx.Choice, choices=[])

		modusBox, modusHelper = self.addGroup(mainSizer, _("Modus"))
		self.modus_checkbox = modusHelper.addItem(wx.CheckBox(modusBox, label=_("Change channel mode")))
		self.modus_ctrl = modusHelper.addLabeledControl(
			_("Channel mode:"), wx.Choice, choices=[_("Joint Stereo"), _("Stereo"), _("Mono")]
		)
		self.modus_checkbox.Bind(wx.EVT_CHECKBOX, self.on_option_toggled)

		sampleBox, sampleHelper = self.addGroup(mainSizer, _("Sample frequency"))
		self.sample_checkbox = sampleHelper.addItem(wx.CheckBox(sampleBox, label=_("Change sample frequency")))
		self.sample_ctrl = sampleHelper.addLabeledControl(
			_("Frequency:"), wx.Choice, choices=[f"{rate} Hz" for rate in SAMPLE_RATES]
		)
		self.sample_checkbox.Bind(wx.EVT_CHECKBOX, self.on_option_toggled)

		controls = {
			"mode": self.mode_ctrl, "rate": self.rate_ctrl,
			"changeModus": self.modus_checkbox, "modus": self.modus_ctrl,
			"changeSample": self.sample_checkbox, "sample": self.sample_ctrl,
		}
		average = {"mode": _("Average"), "changeModus": False, "changeSample": False}
		builtIns = {
			_("Speech"): dict(average, rate="64", changeModus=True, modus=_("Mono")),
			_("Music"): dict(average, rate="192"),
			_("Small for mobile"): dict(average, rate="96"),
		}
		self.profile_bar = ProfileBar(self, "Mp3Quality", controls, builtIns, self.on_profile_value)
		mainSizer.Add(self.profile_bar.sizer, 0, wx.EXPAND)

	def on_profile_value(self, name):
		if name == "mode":
			self.fill_rates(self.mode_ctrl.GetSelection(), "")
		self.on_option_toggled(None)

	def add_footer(self, mainSizer):
		self.subfolder_checkbox = wx.CheckBox(self, label=_("Save converted files in a separate subfolder"))
		mainSizer.Add(self.subfolder_checkbox, 0, wx.ALL, 5)

		buttonSizer = wx.StdDialogButtonSizer()
		self.convert_btn = wx.Button(self, wx.ID_OK, label=_("Convert"))
		self.convert_btn.Bind(wx.EVT_BUTTON, self.on_convert)
		buttonSizer.AddButton(self.convert_btn)
		cancelButton = wx.Button(self, wx.ID_CANCEL, label=_("Cancel"))
		buttonSizer.AddButton(cancelButton)
		buttonSizer.Realize()
		mainSizer.Add(buttonSizer, 0, wx.ALIGN_CENTER | wx.ALL, 5)

		self.SetSizer(mainSizer)
		self.Fit()
		self.CentreOnScreen()
		self.browse_btn.SetFocus()

	def addGroup(self, mainSizer, label):
		groupSizer = wx.StaticBoxSizer(wx.VERTICAL, self, label)
		groupBox = groupSizer.GetStaticBox()
		helper = guiHelper.BoxSizerHelper(groupBox, sizer=groupSizer)
		mainSizer.Add(groupSizer, 0, wx.EXPAND | wx.ALL, 5)
		return groupBox, helper

	def load_settings(self):
		config = load_config(self.config_path)
		mode = config.get("Mp3QualityMode", MODE_AVERAGE)
		if mode not in DEFAULT_RATES:
			mode = MODE_AVERAGE
		self.mode_ctrl.SetSelection(mode)
		self.fill_rates(mode, config.get("Mp3QualityRate", DEFAULT_RATES[mode]))
		self.modus_checkbox.SetValue(bool(config.get("Mp3QualityChangeModus", False)))
		if not self.modus_ctrl.SetStringSelection(config.get("Mp3QualityModus", "")):
			self.modus_ctrl.SetSelection(0)
		self.sample_checkbox.SetValue(bool(config.get("Mp3QualityChangeSample", False)))
		if not self.sample_ctrl.SetStringSelection(config.get("Mp3QualitySample", "")):
			self.sample_ctrl.SetSelection(SAMPLE_RATES.index(44100))
		self.subfolder_checkbox.SetValue(bool(config.get("Mp3QualitySubfolder", False)))
		self.on_option_toggled(None)

	def save_settings(self):
		config = load_config(self.config_path)
		config.update({
			"Mp3QualityMode": self.mode_ctrl.GetSelection(),
			"Mp3QualityRate": self.rate_ctrl.GetStringSelection(),
			"Mp3QualityChangeModus": self.modus_checkbox.GetValue(),
			"Mp3QualityModus": self.modus_ctrl.GetStringSelection(),
			"Mp3QualityChangeSample": self.sample_checkbox.GetValue(),
			"Mp3QualitySample": self.sample_ctrl.GetStringSelection(),
			"Mp3QualitySubfolder": self.subfolder_checkbox.GetValue(),
		})
		save_config(self.config_path, config)

	def fill_rates(self, mode, wanted):
		if mode == MODE_VARIABLE:
			choices = list(VARIABLE_RANGES)
		else:
			choices = [str(rate) for rate in (AVERAGE_RATES if mode == MODE_AVERAGE else CONSTANT_RATES)]
		self.rate_ctrl.Set(choices)
		self.rate_ctrl.SetStringSelection(wanted if wanted in choices else DEFAULT_RATES[mode])

	def on_mode_changed(self, event):
		mode = self.mode_ctrl.GetSelection()
		self.fill_rates(mode, DEFAULT_RATES[mode])

	def on_option_toggled(self, event):
		self.modus_ctrl.Enable(self.modus_checkbox.GetValue())
		self.sample_ctrl.Enable(self.sample_checkbox.GetValue())

	def on_browse(self, event):
		menu = wx.Menu()
		filesItem = menu.Append(wx.ID_ANY, _("Add files..."))
		folderItem = menu.Append(wx.ID_ANY, _("Add folder..."))
		menu.Bind(wx.EVT_MENU, self.on_add_files, filesItem)
		menu.Bind(wx.EVT_MENU, self.on_add_folder, folderItem)
		self.PopupMenu(menu, self.browse_btn.GetPosition())
		menu.Destroy()

	def on_add_files(self, event):
		with wx.FileDialog(
			self, _("Add files"), wildcard=self.wildcard,
			style=wx.FD_OPEN | wx.FD_MULTIPLE | wx.FD_FILE_MUST_EXIST,
		) as fileDialog:
			if fileDialog.ShowModal() == wx.ID_OK:
				self.addPaths(fileDialog.GetPaths())

	def on_add_folder(self, event):
		with wx.DirDialog(self, _("Add folder"), style=wx.DD_DIR_MUST_EXIST) as folderDialog:
			if folderDialog.ShowModal() == wx.ID_OK:
				self.addPaths([folderDialog.GetPath()])

	def addPaths(self, paths):
		if not paths:
			return
		# A large folder takes a while to walk, so it is read off the main thread.
		threading.Thread(target=self.scanPaths, args=(list(paths),), daemon=True).start()

	def scanPaths(self, paths):
		wx.CallAfter(self.showFoundFiles, findFiles(paths, self.extensions, self.output_folder_name))

	def showFoundFiles(self, found):
		# The dialog may have been closed and destroyed while the folders were being read.
		if not self or self.is_closed:
			return
		known = {os.path.normcase(path) for path in self.files}
		added = []
		for path in found:
			if os.path.normcase(path) not in known:
				known.add(os.path.normcase(path))
				added.append(path)
		if not added:
			ui.message(_("No new files found"))
			return
		self.files.extend(added)
		self.file_listbox.Append([os.path.basename(path) for path in added])
		if self.file_listbox.GetSelection() == wx.NOT_FOUND:
			self.file_listbox.SetSelection(0)
		self.SetTitle(_("{title}: {count} files").format(title=self.dialog_title, count=len(self.files)))
		ui.message(_("{count} files in the list").format(count=len(self.files)))

	def bitrate_args(self):
		mode = self.mode_ctrl.GetSelection()
		rate = self.rate_ctrl.GetStringSelection()
		if mode == MODE_VARIABLE:
			return ["-q:a", str(VARIABLE_RANGES.index(rate))]
		if mode == MODE_AVERAGE:
			return ["-b:a", f"{rate}k", "-abr", "1"]
		return ["-b:a", f"{rate}k"]

	def build_jobs(self, ffmpegPath):
		encoderArgs = ["-c:a", "libmp3lame"] + self.bitrate_args()
		if self.modus_checkbox.GetValue():
			encoderArgs += CHANNEL_ARGS[self.modus_ctrl.GetSelection()]
		if self.sample_checkbox.GetValue():
			encoderArgs += ["-ar", str(SAMPLE_RATES[self.sample_ctrl.GetSelection()])]
		useSubfolder = self.subfolder_checkbox.GetValue()
		jobs = []
		reservedPaths = set()
		for path in self.files:
			folder = os.path.dirname(path)
			baseName = os.path.splitext(os.path.basename(path))[0]
			if useSubfolder:
				folder = os.path.join(folder, OUTPUT_FOLDER_NAME)
			else:
				baseName += NAME_SUFFIX
			finalPath = uniqueOutputPath(folder, baseName, reservedPaths)
			reservedPaths.add(os.path.normcase(finalPath))
			partPath = partPathFor(finalPath)
			# The optional video stream is the cover picture, which is copied unchanged.
			command = [
				ffmpegPath, "-hide_banner", "-y", "-i", path,
				"-map", "0:a:0", "-map", "0:v?", "-c:v", "copy",
				"-map_metadata", "0", "-id3v2_version", "3",
			] + encoderArgs + ["-progress", "pipe:1", "-nostats", partPath]
			jobs.append(ConversionJob(path, finalPath, partPath, command, None))
		return jobs

	def on_convert(self, event):
		if not self.files:
			ui.message(_("Add files first"))
			return
		ffmpegPath = os.path.join(self.libs_path, "ffmpeg.exe")
		if not os.path.exists(ffmpegPath):
			ui.message(_("ffmpeg.exe not found"))
			return
		self.save_settings()
		jobs = self.build_jobs(ffmpegPath)
		savedFolderName = OUTPUT_FOLDER_NAME if self.subfolder_checkbox.GetValue() else None
		self.open_progress(jobs, savedFolderName)

	def open_progress(self, jobs, savedFolderName):
		libsPath = self.libs_path
		workingDir = os.path.dirname(jobs[0].source_path)
		self.progress_factory = lambda parent: ConversionProgressDialog(
			parent, jobs, workingDir, resolveDuration=lambda path: get_file_duration(libsPath, path)[0],
			savedFolderName=savedFolderName,
		)
		self.is_closed = True
		self.EndModal(wx.ID_OK)
