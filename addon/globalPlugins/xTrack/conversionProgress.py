# conversionProgress.py

import os
import threading
import collections
import wx
import ui
import tones
from logHandler import log
from . import videoResume
from .xTrackCore import get_file_duration
from .ffmpegSupport import (
	summarizeFfmpegError, setProcessSuspended, removeQuietly, runFfmpeg, announceResults,
)
import addonHandler

addonHandler.initTranslation()

# "segmented" is a videoResume.SegmentedPlan for a long video that is converted in saved parts, otherwise None.
ConversionJob = collections.namedtuple(
	"ConversionJob", ("source_path", "final_path", "part_path", "command", "duration_seconds", "segmented", "prepare"),
	defaults=(None, None),
)
# "prepare" is None, or a function (job, dialog) -> (job, failureReason) that runs on the worker
# thread just before the job, for settings that need the file to be read first.

SPOKEN_PROGRESS_STEP = 10


class JobResult(collections.namedtuple("JobResult", ("job", "final_path", "succeeded", "reason", "note", "name"), defaults=("",))):
	@property
	def sourceName(self):
		return os.path.basename(self.job.source_path) if self.job else self.name


class ConversionProgressDialog(wx.Dialog):
	"""Runs a queue of ffmpeg jobs and shows only the current file name and its percentage."""

	def __init__(self, parent, jobs, workingDir, resolveDuration=None, lowPriority=False, savedFolderName=None,
			title=None, skipped=(), onSuccess=None):
		super().__init__(parent, title=title or _("Converting"))
		self.title_text = title
		self.skipped = list(skipped)
		self.on_success = onSuccess
		# Filled when the queue ends; read by the summary window.
		self.results = []
		self.jobs = list(jobs)
		self.working_dir = workingDir
		self.resolve_duration = resolveDuration
		self.low_priority = lowPriority
		self.saved_folder_name = savedFolderName
		self.ffmpeg_process = None
		self.is_paused = False
		self.is_closed = False
		self.last_spoken_progress = -SPOKEN_PROGRESS_STEP
		self.current_name = ""
		self.current_is_resumable = False
		self.cancel_event = threading.Event()
		self.init_ui()
		self.Bind(wx.EVT_CLOSE, self.on_close)
		self.Bind(wx.EVT_CHAR_HOOK, self.on_key)
		self.progress_text.SetFocus()
		threading.Thread(target=self.run_queue, daemon=True).start()

	def init_ui(self):
		mainSizer = wx.BoxSizer(wx.VERTICAL)
		firstName = os.path.basename(self.jobs[0].source_path) if self.jobs else ""
		self.progress_text = wx.TextCtrl(
			self, value=self.format_progress(firstName, 0), style=wx.TE_READONLY, size=(420, -1)
		)
		mainSizer.Add(self.progress_text, 0, wx.EXPAND | wx.ALL, 10)

		buttonSizer = wx.BoxSizer(wx.HORIZONTAL)
		self.pause_btn = wx.Button(self, label=_("Pause"))
		self.pause_btn.Bind(wx.EVT_BUTTON, self.on_pause_or_resume)
		buttonSizer.Add(self.pause_btn, 0, wx.ALL, 5)
		self.cancel_btn = wx.Button(self, wx.ID_CANCEL, label=_("Cancel"))
		self.cancel_btn.Bind(wx.EVT_BUTTON, self.on_cancel)
		buttonSizer.Add(self.cancel_btn, 0, wx.ALL, 5)
		mainSizer.Add(buttonSizer, 0, wx.ALIGN_CENTER | wx.ALL, 5)

		self.SetSizer(mainSizer)
		self.Fit()
		self.CentreOnScreen()

	def format_progress(self, fileName, percent):
		return f"{fileName} - {percent}%"

	def post(self, handler, *args):
		wx.CallAfter(self.run_if_open, handler, *args)

	def run_if_open(self, handler, *args):
		if self.is_closed:
			return
		handler(*args)

	def on_key(self, event):
		if event.GetKeyCode() == wx.WXK_ESCAPE:
			self.on_cancel(None)
			return
		event.Skip()

	def run_queue(self):
		results = []
		for job in self.jobs:
			if self.cancel_event.is_set():
				return
			self.current_is_resumable = job.segmented is not None
			self.post(self.on_job_started, os.path.basename(job.source_path))
			# A file that fails is recorded and the queue goes on with the next one.
			done, succeeded, reason = job, False, ""
			if job.prepare:
				done, reason = job.prepare(job, self)
			if not reason:
				succeeded, reason = self.run_job(done)
			if self.cancel_event.is_set():
				return
			note = ""
			if succeeded:
				note = self.check_output(done)
				self.post(self.on_job_succeeded, done.source_path)
			results.append(JobResult(job, done.final_path, succeeded, reason, note))
		self.post(self.on_queue_finished, results)

	def check_output(self, job):
		"""A warning when the new file is unreadable or clearly shorter or longer than expected, else ""."""
		libsPath = os.path.dirname(job.command[0])
		actual = get_file_duration(libsPath, job.final_path)[0]
		if not actual:
			return _("the length of the new file could not be checked")
		expected = job.duration_seconds or get_file_duration(libsPath, job.source_path)[0]
		if not expected:
			return ""
		if abs(actual - expected) > max(2.0, expected * 0.02):
			return _("check this file: its length is {actual} seconds, expected {expected}").format(
				actual=round(actual), expected=round(expected))
		return ""

	def run_job(self, job):
		try:
			os.makedirs(os.path.dirname(job.final_path), exist_ok=True)
		except OSError as error:
			log.error("xTrack: could not create the folder for %s: %s", job.final_path, error)
			return False, _("the folder for the converted files could not be created")

		if job.segmented:
			def registerProcess(process):
				self.ffmpeg_process = process

			return videoResume.run_segmented(
				job, self.working_dir, self.cancel_event,
				lambda percent: self.post(self.update_progress, percent), registerProcess,
			)

		durationSeconds = job.duration_seconds
		if durationSeconds is None and self.resolve_duration:
			durationSeconds = self.resolve_duration(job.source_path)
		durationSeconds = durationSeconds or 0

		def registerProcess(process):
			self.ffmpeg_process = process

		try:
			exitCode, stderrLines = runFfmpeg(
				job.command, self.working_dir, durationSeconds,
				lambda progress: self.post(self.update_progress, progress), registerProcess,
				lowPriority=self.low_priority,
			)
		except OSError as error:
			log.error("xTrack: could not run ffmpeg for %s: %s", job.source_path, error)
			removeQuietly(job.part_path)
			return False, _("ffmpeg could not be started")

		if self.cancel_event.is_set():
			removeQuietly(job.part_path)
			return False, ""

		if exitCode == 0:
			try:
				os.replace(job.part_path, job.final_path)
			except OSError as error:
				log.error("xTrack: could not move %s to %s: %s", job.part_path, job.final_path, error)
				removeQuietly(job.part_path)
				return False, _("the output file could not be written")
			return True, ""

		log.error(
			"xTrack: ffmpeg failed for %s (exit code %s): %s",
			job.source_path, exitCode, " | ".join(line.strip() for line in stderrLines),
		)
		removeQuietly(job.part_path)
		return False, summarizeFfmpegError(stderrLines)

	def on_job_started(self, fileName):
		self.current_name = fileName
		self.last_spoken_progress = -SPOKEN_PROGRESS_STEP
		self.progress_text.SetValue(self.format_progress(fileName, 0))

	def update_progress(self, percent):
		self.progress_text.SetValue(self.format_progress(self.current_name, percent))
		isSpokenStep = percent > 0 and percent % SPOKEN_PROGRESS_STEP == 0
		if isSpokenStep and percent != self.last_spoken_progress:
			self.last_spoken_progress = percent
			tones.beep(800, 50)
			ui.message(_("Progress: {}%").format(percent))

	def on_job_succeeded(self, sourcePath):
		self.progress_text.SetValue(self.format_progress(self.current_name, 100))
		tones.beep(1000, 200)

	def on_queue_finished(self, results):
		self.results = results + [JobResult(None, "", False, reason, "", name) for name, reason in self.skipped]
		for result in self.results:
			if not result.succeeded:
				log.error("xTrack: %s failed: %s", result.sourceName, result.reason)
		succeeded = any(result.succeeded for result in self.results)
		if succeeded and self.on_success:
			self.on_success()
		tones.beep(1000 if succeeded else 300, 300)
		self.finish(wx.ID_OK)

	def retry_factory(self):
		"""A function that opens a new progress dialog for the files that failed, or None."""
		jobs = [result.job for result in self.results if result.job and not result.succeeded]
		if not jobs:
			return None
		args = (jobs, self.working_dir, self.resolve_duration, self.low_priority, self.saved_folder_name)
		title, onSuccess = self.title_text, self.on_success
		return lambda parent: ConversionProgressDialog(parent, *args, title=title, onSuccess=onSuccess)

	def on_pause_or_resume(self, event):
		process = self.ffmpeg_process
		if not process or process.poll() is not None:
			ui.message(_("Pause is not available right now"))
			return
		suspend = not self.is_paused
		try:
			changed = setProcessSuspended(process, suspend)
		except (OSError, AttributeError) as error:
			log.error("xTrack: pause/resume failed: %s", error)
			changed = False
		if not changed:
			ui.message(_("Pause is not available for this conversion"))
			return
		self.is_paused = suspend
		self.pause_btn.SetLabel(_("Resume") if suspend else _("Pause"))
		ui.message(_("Paused") if suspend else _("Resumed"))

	def stop_conversion(self):
		self.is_closed = True
		self.cancel_event.set()
		process = self.ffmpeg_process
		if not process or process.poll() is not None:
			return
		try:
			if self.is_paused:
				setProcessSuspended(process, False)
			process.terminate()
		except (OSError, AttributeError) as error:
			log.debugWarning("xTrack: could not stop ffmpeg: %s", error)

	def finish(self, resultCode):
		self.is_closed = True
		self.EndModal(resultCode)

	def announce_stopped(self):
		if self.current_is_resumable:
			announceResults([_("Conversion stopped. The finished parts were kept. Convert this file again to continue.")])
			return
		announceResults([_("Conversion canceled")])

	def on_cancel(self, event):
		self.stop_conversion()
		self.announce_stopped()
		self.EndModal(wx.ID_CANCEL)

	def on_close(self, event):
		self.stop_conversion()
		self.announce_stopped()
		self.EndModal(wx.ID_CANCEL)
