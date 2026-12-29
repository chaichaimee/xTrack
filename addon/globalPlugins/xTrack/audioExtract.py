# audioExtract.py

import collections
import functools
import json
import os
import re
import subprocess
import threading
import wx
import ui
import addonHandler
from logHandler import log
from .ffmpegSupport import partPathFor
from .mp3Quality import uniqueOutputPath
from .conversionProgress import ConversionJob, ConversionProgressDialog
from .xTrackCore import get_file_duration

addonHandler.initTranslation()

# Container that holds each audio codec unchanged; anything else goes into Matroska audio.
CODEC_EXTENSIONS = {
	"aac": ".m4a", "alac": ".m4a", "mp3": ".mp3", "mp2": ".mp2", "opus": ".opus", "vorbis": ".ogg",
	"flac": ".flac", "ac3": ".ac3", "eac3": ".eac3", "wmav1": ".wma", "wmav2": ".wma", "wmapro": ".wma",
	"amr_nb": ".amr", "amr_wb": ".amr", "pcm_s16le": ".wav", "pcm_s24le": ".wav", "pcm_s32le": ".wav",
	"pcm_f32le": ".wav", "pcm_u8": ".wav", "pcm_alaw": ".wav", "pcm_mulaw": ".wav",
}
# Disc PCM layouts that no audio file can hold as they are; they are rewritten as WAV samples without loss.
DISC_PCM_CODECS = ("pcm_dvd", "pcm_bluray")
# Choice value meaning every audio track of a file.
ALL_TRACKS = -1

AudioTrack = collections.namedtuple(
	"AudioTrack", ("codec", "channels", "sample_rate", "sample_format", "language", "title", "is_default"))


def probeAudioTracks(ffprobePath, sourcePath):
	"""Every audio stream of the file, in ffmpeg's 0:a:N order. Raises OSError, ValueError or SubprocessError."""
	result = subprocess.run(
		[ffprobePath, "-v", "error", "-select_streams", "a", "-show_entries",
			"stream=codec_name,channels,sample_rate,sample_fmt:stream_tags=language,title:stream_disposition=default",
			"-of", "json", sourcePath],
		stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
		encoding="utf-8", errors="replace", timeout=60, creationflags=subprocess.CREATE_NO_WINDOW,
	)
	if result.returncode != 0:
		raise OSError(result.stderr.strip())
	tracks = []
	for stream in json.loads(result.stdout).get("streams", []):
		tags = stream.get("tags", {})
		tracks.append(AudioTrack(
			stream.get("codec_name", ""), stream.get("channels", 0), stream.get("sample_rate", ""),
			stream.get("sample_fmt", ""), tags.get("language", ""), tags.get("title", ""),
			bool(stream.get("disposition", {}).get("default"))))
	return tracks


def preferredTrack(tracks):
	"""Index of the track a player would pick: the one marked default, else the first."""
	return next((index for index, track in enumerate(tracks) if track.is_default), 0)


def describeTrack(number, track):
	parts = [str(number)]
	if track.language and track.language != "und":
		parts.append(track.language)
	if track.title:
		parts.append(track.title)
	parts.append(track.codec)
	parts.append(_("{count} channels").format(count=track.channels))
	parts.append(_("{rate} Hz").format(rate=track.sample_rate))
	if track.is_default:
		parts.append(_("default"))
	return ", ".join(parts)


def trackSuffix(index, track):
	language = re.sub(r"[^A-Za-z-]", "", track.language)
	if language and language != "und":
		return f"_track{index + 1}_{language}"
	return f"_track{index + 1}"


def prepareExtraction(job, dialog, trackIndex=None):
	"""Job preparation: the output file type depends on the codec found in the source."""
	ffmpegPath = job.command[0]
	try:
		tracks = probeAudioTracks(os.path.join(os.path.dirname(ffmpegPath), "ffprobe.exe"), job.source_path)
	except (OSError, ValueError, subprocess.SubprocessError) as error:
		log.error("xTrack: could not read the audio tracks of %s: %s", job.source_path, error)
		return job, _("the audio in this file could not be read")
	if not tracks:
		return job, _("this file has no audio")
	index = preferredTrack(tracks) if trackIndex is None else trackIndex
	if index >= len(tracks):
		return job, _("the chosen audio track was not found")
	track = tracks[index]
	codecArgs = ["-c:a", "copy"]
	extension = CODEC_EXTENSIONS.get(track.codec, ".mka")
	if track.codec in DISC_PCM_CODECS:
		extension = ".wav"
		codecArgs = ["-c:a", "pcm_s16le" if track.sample_format.startswith("s16") else "pcm_s24le"]
	# For extraction job.final_path carries the output folder and name without an extension.
	folder, baseName = os.path.split(job.final_path)
	if trackIndex is not None and len(tracks) > 1:
		baseName += trackSuffix(index, track)
	elif os.path.normcase(folder) == os.path.normcase(os.path.dirname(job.source_path)):
		if os.path.splitext(job.source_path)[1].lower() == extension:
			baseName += "_audio"
	finalPath = uniqueOutputPath(folder, baseName, extension=extension)
	partPath = partPathFor(finalPath)
	command = [
		ffmpegPath, "-hide_banner", "-y", "-i", job.source_path, "-map", f"0:a:{index}", *codecArgs,
		"-map_metadata", "0", "-progress", "pipe:1", "-nostats", partPath,
	]
	return job._replace(final_path=finalPath, part_path=partPath, command=command), ""


class ExtractAudioDialog(wx.Dialog):
	"""Copy the original audio out of one or more videos, with a track choice per file."""

	def __init__(self, parent, selectedFiles, libsPath):
		super().__init__(parent, title=_("Extract Audio"))
		self.selected_files = list(selectedFiles)
		self.libs_path = libsPath
		self.tracks = {}
		self.choices = {}
		self.progress_factory = None
		self.is_closed = False
		self.init_ui()
		self.show_tracks()
		threading.Thread(target=self.load_tracks, name="xTrackTrackProbe", daemon=True).start()

	def init_ui(self):
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		mainSizer.Add(wx.StaticText(self, label=_("&Files:")), 0, wx.LEFT | wx.TOP, 10)
		self.file_list = wx.ListBox(self, choices=[os.path.basename(path) for path in self.selected_files], size=(460, 160))
		self.file_list.SetSelection(0)
		self.file_list.Bind(wx.EVT_LISTBOX, lambda event: self.show_tracks())
		mainSizer.Add(self.file_list, 1, wx.EXPAND | wx.ALL, 10)
		mainSizer.Add(wx.StaticText(self, label=_("Audio &track:")), 0, wx.LEFT, 10)
		self.track_choice = wx.Choice(self)
		self.track_choice.Bind(wx.EVT_CHOICE, self.on_track_chosen)
		mainSizer.Add(self.track_choice, 0, wx.EXPAND | wx.ALL, 10)

		buttonSizer = wx.BoxSizer(wx.HORIZONTAL)
		if len(self.selected_files) > 1:
			applyButton = wx.Button(self, label=_("&Use for all files"))
			applyButton.Bind(wx.EVT_BUTTON, self.on_apply_all)
			buttonSizer.Add(applyButton, 0, wx.ALL, 5)
		extractButton = wx.Button(self, wx.ID_OK, label=_("&Extract"))
		extractButton.Bind(wx.EVT_BUTTON, self.on_extract)
		extractButton.SetDefault()
		buttonSizer.Add(extractButton, 0, wx.ALL, 5)
		buttonSizer.Add(wx.Button(self, wx.ID_CANCEL, label=_("Cancel")), 0, wx.ALL, 5)
		mainSizer.Add(buttonSizer, 0, wx.ALIGN_CENTER | wx.ALL, 5)

		self.SetSizer(mainSizer)
		self.SetEscapeId(wx.ID_CANCEL)
		self.Fit()
		self.CentreOnScreen()
		self.file_list.SetFocus()

	def load_tracks(self):
		ffprobePath = os.path.join(self.libs_path, "ffprobe.exe")
		for path in self.selected_files:
			if self.is_closed:
				return
			try:
				tracks = probeAudioTracks(ffprobePath, path)
			except (OSError, ValueError, subprocess.SubprocessError) as error:
				log.error("xTrack: could not read the audio tracks of %s: %s", path, error)
				tracks = None
			wx.CallAfter(self.on_tracks_loaded, path, tracks)

	def on_tracks_loaded(self, path, tracks):
		# The dialog may already be destroyed, so only the flag is read in that case.
		if self.is_closed:
			return
		self.tracks[path] = tracks
		if path == self.current_path():
			self.show_tracks()

	def current_path(self):
		return self.selected_files[max(self.file_list.GetSelection(), 0)]

	def show_tracks(self):
		path = self.current_path()
		tracks = self.tracks.get(path)
		if not tracks:
			if path not in self.tracks:
				label = _("Reading tracks")
			elif tracks is None:
				label = _("Could not read this file")
			else:
				label = _("No audio")
			self.track_choice.Set([label])
			self.track_choice.SetSelection(0)
			return
		labels = [describeTrack(number, track) for number, track in enumerate(tracks, 1)]
		if len(tracks) > 1:
			labels.append(_("All tracks"))
		self.track_choice.Set(labels)
		choice = self.choices.get(path, preferredTrack(tracks))
		self.track_choice.SetSelection(len(tracks) if choice == ALL_TRACKS else choice)

	def on_track_chosen(self, event):
		path = self.current_path()
		tracks = self.tracks.get(path)
		if not tracks:
			return
		selection = self.track_choice.GetSelection()
		self.choices[path] = ALL_TRACKS if selection == len(tracks) else selection

	def on_apply_all(self, event):
		if len(self.tracks) < len(self.selected_files):
			ui.message(_("Still reading the files, try again"))
			return
		current = self.current_path()
		if not self.tracks[current]:
			ui.message(_("This file has no track to use"))
			return
		choice = self.choices.get(current, preferredTrack(self.tracks[current]))
		count = 0
		for path in self.selected_files:
			tracks = self.tracks[path]
			if tracks and choice < len(tracks):
				self.choices[path] = choice
				count += 1
		ui.message(_("Set for {count} of {total} files").format(count=count, total=len(self.selected_files)))

	def build_jobs(self):
		ffmpegPath = os.path.join(self.libs_path, "ffmpeg.exe")
		if not os.path.exists(ffmpegPath):
			ui.message(_("ffmpeg.exe not found"))
			return []
		jobs = []
		for path in self.selected_files:
			# The extracted audio is saved beside its own video.
			target = os.path.splitext(path)[0]
			choice = self.choices.get(path)
			indexes = range(len(self.tracks[path])) if choice == ALL_TRACKS else (choice,)
			for index in indexes:
				jobs.append(ConversionJob(
					path, target, "", [ffmpegPath], None,
					prepare=functools.partial(prepareExtraction, trackIndex=index)))
		return jobs

	def on_extract(self, event):
		jobs = self.build_jobs()
		if not jobs:
			return
		libsPath = self.libs_path
		workingDir = os.path.dirname(self.selected_files[0])
		self.progress_factory = lambda parent: ConversionProgressDialog(
			parent, jobs, workingDir,
			resolveDuration=lambda sourcePath: get_file_duration(libsPath, sourcePath)[0],
			title=_("Extracting"),
		)
		self.EndModal(wx.ID_OK)

	def ShowModal(self):
		try:
			return super().ShowModal()
		finally:
			# Covers Escape, Cancel, the close box and Extract alike.
			self.is_closed = True
