# videoResume.py

import os
import json
import math
import shutil
import hashlib
import subprocess
import collections
from fractions import Fraction
from logHandler import log
from .xTrackCore import get_addon_data_dir
from .ffmpegSupport import partPathFor, removeQuietly, runFfmpeg, summarizeFfmpegError
import addonHandler

addonHandler.initTranslation()

# Video is converted in parts of this length so that a long conversion can be
# stopped and continued later. The audio is converted in one piece, because
# every separately encoded audio part adds a small gap that would slowly pull
# the sound away from the picture.
SEGMENT_SECONDS = 300
MIN_SEGMENTED_SECONDS = 2 * SEGMENT_SECONDS
STATE_VERSION = 1
SEGMENT_DIR_SUFFIX = ".xtrack_resume"
AUDIO_END_PERCENT = 5
SEGMENTS_END_PERCENT = 95
REQUIRED_STATE_KEYS = (
	"version", "sourcePath", "sourceSize", "sourceMtimeNs", "finalPath", "segmentDir", "outFormat",
	"videoArgs", "audioArgs", "rateNumerator", "rateDenominator", "framesPerSegment", "segmentCount",
	"durationSeconds", "audioDone", "hasAudio", "doneSegments",
)

SegmentedPlan = collections.namedtuple(
	"SegmentedPlan",
	("videoArgs", "audioArgs", "outFormat", "rateNumerator", "rateDenominator", "framesPerSegment", "segmentCount"),
)


def probe_frame_rate(libsPath, filePath):
	"""Exact frame rate as a Fraction, or None when it is unknown or not constant."""
	ffprobePath = os.path.join(libsPath, "ffprobe.exe")
	if not os.path.exists(ffprobePath):
		return None
	command = [
		ffprobePath, "-v", "error", "-select_streams", "v:0",
		"-show_entries", "stream=r_frame_rate,avg_frame_rate", "-of", "json", filePath,
	]
	try:
		result = subprocess.run(
			command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
			creationflags=subprocess.CREATE_NO_WINDOW, text=True, encoding="utf-8", errors="ignore", timeout=15,
		)
		if result.returncode != 0:
			return None
		stream = json.loads(result.stdout)["streams"][0]
		baseRate = Fraction(stream["r_frame_rate"])
		averageRate = Fraction(stream["avg_frame_rate"])
	except (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError, ZeroDivisionError) as error:
		log.debugWarning(f"xTrack: could not read the frame rate of {filePath}: {error}")
		return None
	if baseRate <= 0 or baseRate != averageRate:
		return None
	return baseRate


def build_plan(videoArgs, audioArgs, outFormat, frameRate, durationSeconds):
	"""A SegmentedPlan for a long video with a constant frame rate, otherwise None."""
	if frameRate is None or durationSeconds < MIN_SEGMENTED_SECONDS:
		return None
	framesPerSegment = max(1, round(frameRate * SEGMENT_SECONDS))
	totalFrames = int(durationSeconds * frameRate)
	segmentCount = max(1, totalFrames // framesPerSegment)
	return SegmentedPlan(
		list(videoArgs), list(audioArgs), outFormat,
		frameRate.numerator, frameRate.denominator, framesPerSegment, segmentCount,
	)


def state_path_for(sourcePath):
	key = hashlib.sha256(os.path.normcase(os.path.abspath(sourcePath)).encode("utf-8")).hexdigest()[:16]
	return os.path.join(get_addon_data_dir(), "resume", key + ".json")


def _read_state_file(statePath):
	try:
		with open(statePath, "r", encoding="utf-8") as stateFile:
			data = json.load(stateFile)
	except (OSError, ValueError):
		return None
	return data if isinstance(data, dict) else None


def _write_state(statePath, state):
	temporaryPath = statePath + ".tmp"
	try:
		os.makedirs(os.path.dirname(statePath), exist_ok=True)
		with open(temporaryPath, "w", encoding="utf-8") as stateFile:
			json.dump(state, stateFile, indent=2, ensure_ascii=False)
			stateFile.flush()
			os.fsync(stateFile.fileno())
		os.replace(temporaryPath, statePath)
	except (OSError, TypeError, ValueError) as error:
		log.error(f"xTrack: could not save the resume state {statePath}: {error}")
		removeQuietly(temporaryPath)
		return False
	return True


def _remove_segment_dir(segmentDir):
	if not isinstance(segmentDir, str) or not segmentDir.endswith(SEGMENT_DIR_SUFFIX) or not os.path.isdir(segmentDir):
		return
	try:
		shutil.rmtree(segmentDir)
	except OSError as error:
		log.warning(f"xTrack: could not remove the resume folder {segmentDir}: {error}")


def discard_state(sourcePath):
	statePath = state_path_for(sourcePath)
	state = _read_state_file(statePath)
	if state:
		_remove_segment_dir(state.get("segmentDir"))
	removeQuietly(statePath)


def _state_is_current(state, sourcePath):
	if any(key not in state for key in REQUIRED_STATE_KEYS) or state["version"] != STATE_VERSION:
		return False
	try:
		sourceInfo = os.stat(sourcePath)
	except OSError:
		return False
	if state["sourceSize"] != sourceInfo.st_size or state["sourceMtimeNs"] != sourceInfo.st_mtime_ns:
		return False
	return os.path.isdir(state["segmentDir"]) and not os.path.exists(state["finalPath"])


def load_state(sourcePath):
	"""The saved state of an unfinished conversion of this file, or None. A state that no longer fits is discarded."""
	state = _read_state_file(state_path_for(sourcePath))
	if state is None:
		return None
	if not _state_is_current(state, sourcePath):
		discard_state(sourcePath)
		return None
	return state


def progress_percent(state):
	finished = len(state["doneSegments"]) / max(1, state["segmentCount"])
	audioPart = AUDIO_END_PERCENT if state["audioDone"] else 0
	return int(audioPart + (SEGMENTS_END_PERCENT - AUDIO_END_PERCENT) * finished)


def _create_state(job, plan):
	sourceInfo = os.stat(job.source_path)
	segmentDir = job.final_path + SEGMENT_DIR_SUFFIX
	_remove_segment_dir(segmentDir)
	state = {
		"version": STATE_VERSION,
		"sourcePath": job.source_path,
		"sourceSize": sourceInfo.st_size,
		"sourceMtimeNs": sourceInfo.st_mtime_ns,
		"finalPath": job.final_path,
		"segmentDir": segmentDir,
		"outFormat": plan.outFormat,
		"videoArgs": plan.videoArgs,
		"audioArgs": plan.audioArgs,
		"rateNumerator": plan.rateNumerator,
		"rateDenominator": plan.rateDenominator,
		"framesPerSegment": plan.framesPerSegment,
		"segmentCount": plan.segmentCount,
		"durationSeconds": job.duration_seconds,
		"audioDone": False,
		"hasAudio": True,
		"doneSegments": [],
	}
	return state


def job_from_state(state, ffmpegPath, conversionJobType):
	plan = SegmentedPlan(
		state["videoArgs"], state["audioArgs"], state["outFormat"], state["rateNumerator"],
		state["rateDenominator"], state["framesPerSegment"], state["segmentCount"],
	)
	return conversionJobType(
		state["sourcePath"], state["finalPath"], partPathFor(state["finalPath"]), [ffmpegPath],
		state["durationSeconds"], plan,
	)


def _segment_start_text(frameIndex, rateNumerator, rateDenominator):
	"""Start time of a frame, rounded down to a microsecond so the frame itself is never cut off."""
	startMicroseconds = math.floor(Fraction(frameIndex * rateDenominator, rateNumerator) * 1000000)
	return f"{startMicroseconds / 1000000:.6f}"


def _concat_list_line(path):
	return "file '" + path.replace("\\", "/").replace("'", "'\\''") + "'\n"


def run_segmented(job, workingDir, cancelEvent, onProgress, registerProcess):
	"""Convert one video in saved parts. Returns (succeeded, reason).

	Finished parts stay on disk and are recorded after each one, so a stopped,
	failed or interrupted run can be continued. Only a successful run removes them.
	"""
	ffmpegPath = job.command[0]
	statePath = state_path_for(job.source_path)
	state = load_state(job.source_path)
	if state is None:
		try:
			state = _create_state(job, job.segmented)
		except OSError as error:
			log.error(f"xTrack: could not prepare the resume state for {job.source_path}: {error}")
			return False, _("the folder for the converted files could not be created")
	segmentDir = state["segmentDir"]
	try:
		os.makedirs(segmentDir, exist_ok=True)
	except OSError as error:
		log.error(f"xTrack: could not create {segmentDir}: {error}")
		return False, _("the folder for the converted files could not be created")
	_write_state(statePath, state)

	def runStage(command, stageSeconds, onStagePercent):
		return runFfmpeg(command, workingDir, stageSeconds, onStagePercent, registerProcess, lowPriority=True)

	totalSeconds = state["durationSeconds"] or 0
	audioPath = os.path.join(segmentDir, "audio.mka")

	if not state["audioDone"]:
		onProgress(0)
		audioPart = partPathFor(audioPath)
		command = [
			ffmpegPath, "-hide_banner", "-i", job.source_path, "-map", "0:a?", "-vn", "-sn",
			"-progress", "pipe:1", "-nostats", "-y", *state["audioArgs"], audioPart,
		]
		try:
			exitCode, stderrLines = runStage(
				command, totalSeconds, lambda percent: onProgress(percent * AUDIO_END_PERCENT // 100)
			)
		except OSError as error:
			log.error(f"xTrack: could not run ffmpeg for {job.source_path}: {error}")
			return False, _("ffmpeg could not be started")
		if cancelEvent.is_set():
			removeQuietly(audioPart)
			return False, ""
		if exitCode == 0:
			os.replace(audioPart, audioPath)
		elif "does not contain any stream" in "\n".join(stderrLines).lower():
			removeQuietly(audioPart)
			state["hasAudio"] = False
		else:
			removeQuietly(audioPart)
			log.error(f"xTrack: audio step failed for {job.source_path}: {' | '.join(line.strip() for line in stderrLines)}")
			return False, summarizeFfmpegError(stderrLines)
		state["audioDone"] = True
		_write_state(statePath, state)

	segmentExtension = ".webm" if state["outFormat"] == "webm" else ".mp4"
	segmentCount = state["segmentCount"]
	framesPerSegment = state["framesPerSegment"]
	rateNumerator = state["rateNumerator"]
	rateDenominator = state["rateDenominator"]
	segmentPaths = []
	for index in range(segmentCount):
		segmentPath = os.path.join(segmentDir, f"part_{index:04d}{segmentExtension}")
		segmentPaths.append(segmentPath)
		if index in state["doneSegments"]:
			continue
		isLast = index == segmentCount - 1
		startFrame = index * framesPerSegment
		partPath = partPathFor(segmentPath)
		command = [
			ffmpegPath, "-hide_banner", "-ss", _segment_start_text(startFrame, rateNumerator, rateDenominator),
			"-i", job.source_path, "-map", "0:v:0", "-an", "-sn",
			"-progress", "pipe:1", "-nostats", "-y", *state["videoArgs"],
		]
		if isLast:
			segmentSeconds = max(1.0, totalSeconds - float(Fraction(startFrame * rateDenominator, rateNumerator)))
		else:
			command.extend(["-frames:v", str(framesPerSegment)])
			segmentSeconds = float(Fraction(framesPerSegment * rateDenominator, rateNumerator))
		command.append(partPath)
		finishedCount = len(state["doneSegments"])
		onProgress(AUDIO_END_PERCENT + (SEGMENTS_END_PERCENT - AUDIO_END_PERCENT) * finishedCount // segmentCount)

		def onSegmentPercent(percent, finishedCount=finishedCount):
			share = (finishedCount + min(percent, 100) / 100) / segmentCount
			onProgress(int(AUDIO_END_PERCENT + (SEGMENTS_END_PERCENT - AUDIO_END_PERCENT) * share))

		try:
			exitCode, stderrLines = runStage(command, segmentSeconds, onSegmentPercent)
		except OSError as error:
			log.error(f"xTrack: could not run ffmpeg for {job.source_path}: {error}")
			return False, _("ffmpeg could not be started")
		if cancelEvent.is_set():
			removeQuietly(partPath)
			return False, ""
		if exitCode != 0:
			removeQuietly(partPath)
			log.error(f"xTrack: part {index} failed for {job.source_path}: {' | '.join(line.strip() for line in stderrLines)}")
			return False, summarizeFfmpegError(stderrLines)
		try:
			os.replace(partPath, segmentPath)
		except OSError as error:
			log.error(f"xTrack: could not finish part {index}: {error}")
			removeQuietly(partPath)
			return False, _("the output file could not be written")
		state["doneSegments"].append(index)
		_write_state(statePath, state)

	listPath = os.path.join(segmentDir, "parts.txt")
	try:
		with open(listPath, "w", encoding="utf-8") as listFile:
			listFile.writelines(_concat_list_line(path) for path in segmentPaths)
	except OSError as error:
		log.error(f"xTrack: could not write {listPath}: {error}")
		return False, _("the output file could not be written")
	onProgress(SEGMENTS_END_PERCENT)
	command = [ffmpegPath, "-hide_banner", "-f", "concat", "-safe", "0", "-i", listPath]
	if state["hasAudio"]:
		command.extend(["-i", audioPath])
	command.extend(["-map", "0:v:0"])
	if state["hasAudio"]:
		command.extend(["-map", "1:a"])
	command.extend(["-c", "copy", "-progress", "pipe:1", "-nostats", "-y", job.part_path])
	try:
		exitCode, stderrLines = runStage(
			command, totalSeconds,
			lambda percent: onProgress(SEGMENTS_END_PERCENT + (100 - SEGMENTS_END_PERCENT) * min(percent, 100) // 100),
		)
	except OSError as error:
		log.error(f"xTrack: could not run ffmpeg for {job.source_path}: {error}")
		return False, _("ffmpeg could not be started")
	if cancelEvent.is_set():
		removeQuietly(job.part_path)
		return False, ""
	if exitCode != 0:
		removeQuietly(job.part_path)
		log.error(f"xTrack: joining the parts failed for {job.source_path}: {' | '.join(line.strip() for line in stderrLines)}")
		return False, summarizeFfmpegError(stderrLines)
	try:
		os.replace(job.part_path, job.final_path)
	except OSError as error:
		log.error(f"xTrack: could not move {job.part_path} to {job.final_path}: {error}")
		removeQuietly(job.part_path)
		return False, _("the output file could not be written")
	discard_state(job.source_path)
	return True, ""
