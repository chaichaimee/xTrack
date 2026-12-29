# hubTools.py

# Keeps ffmpeg.exe and ffprobe.exe in the shared library folder (ChaiChaimee\bin). The add-on package may carry
# its own copy in libs\; that copy is moved into the hub when the hub has none, and otherwise compared with the
# hub copy so the newer one stays. Nothing here touches the network.

import hashlib
import os
import re
import shutil
import subprocess
import threading

from logHandler import log


def _fileSha256(filePath):
	digest = hashlib.sha256()
	with open(filePath, "rb") as fileHandle:
		for chunk in iter(lambda: fileHandle.read(1024 * 1024), b""):
			digest.update(chunk)
	return digest.hexdigest()


def _readToolVersion(exePath):
	# First output line is "ffmpeg version 7.1.1-essentials_build-..." for a
	# release or "ffmpeg version N-118000-g..." for a git build.
	try:
		versionOutput = subprocess.run(
			[exePath, "-version"], capture_output=True, timeout=15, check=False,
			creationflags=subprocess.CREATE_NO_WINDOW
		).stdout
		firstLine = versionOutput.decode("utf-8", "replace").splitlines()[0]
	except (OSError, subprocess.SubprocessError, IndexError):
		return None
	match = re.search(r"version\s+(\S+)", firstLine)
	if not match:
		return None
	versionToken = match.group(1)
	release = re.match(r"(\d+(?:\.\d+)*)", versionToken)
	if release:
		return ("release", tuple(int(part) for part in release.group(1).split(".")))
	build = re.match(r"N-(\d+)", versionToken)
	if build:
		return ("build", (int(build.group(1)),))
	return None


def _isBundledToolNewer(bundledPath, sharedPath):
	bundledVersion = _readToolVersion(bundledPath)
	sharedVersion = _readToolVersion(sharedPath)
	if bundledVersion and sharedVersion and bundledVersion[0] == sharedVersion[0]:
		return bundledVersion[1] > sharedVersion[1]
	# A release against a git build, or an unreadable version, cannot be
	# ranked by number: the more recent file time decides.
	return os.path.getmtime(bundledPath) > os.path.getmtime(sharedPath)


def _replaceSharedTool(bundledPath, sharedPath):
	# Staged next to the target so the swap is one atomic replace and a
	# failure (file in use) leaves the old hub copy untouched.
	stagedPath = sharedPath + ".new"
	try:
		shutil.copy2(bundledPath, stagedPath)
		os.replace(stagedPath, sharedPath)
	finally:
		if os.path.exists(stagedPath):
			os.remove(stagedPath)
	os.remove(bundledPath)


def _reconcileBundledTool(bundledPath, sharedPath, moveOnly):
	# 1. The hub has no copy yet but libs\ does: move it into the hub.
	# 2. Both exist: identical hash -> delete the libs\ copy; different and
	#    the bundled one is newer -> replace the hub copy; otherwise keep the
	#    hub copy and delete the libs\ one. A failure (for example the hub
	#    file is in use) keeps the libs\ copy and retries on the next start.
	toolName = os.path.basename(sharedPath)
	try:
		if not os.path.exists(bundledPath):
			return
		if not os.path.exists(sharedPath):
			shutil.move(bundledPath, sharedPath)
			log.info(f"xTrack: migrated bundled {toolName} to shared bin: {sharedPath}")
			return
		if moveOnly:
			return
		if _fileSha256(bundledPath) == _fileSha256(sharedPath):
			os.remove(bundledPath)
			log.info(f"xTrack: removed duplicate bundled {toolName} from {bundledPath} (identical copy in shared bin)")
			return
		if not _isBundledToolNewer(bundledPath, sharedPath):
			os.remove(bundledPath)
			log.info(f"xTrack: kept shared bin {toolName} (bundled copy is not newer), removed {bundledPath}")
			return
		_replaceSharedTool(bundledPath, sharedPath)
		log.info(f"xTrack: replaced shared bin {toolName} with the newer bundled copy")
	except OSError:
		log.error(f"xTrack: could not update {toolName} in shared bin", exc_info=True)


def _reconcilePendingTools(toolPairs):
	for bundledPath, sharedPath in toolPairs:
		_reconcileBundledTool(bundledPath, sharedPath, False)


def syncBundledTools(sharedBinDir, toolPairs):
	"""Move bundled tools into the hub now; compare the ones that exist in both places in the background."""
	try:
		os.makedirs(sharedBinDir, exist_ok=True)
	except OSError:
		log.error(f"xTrack: cannot create shared bin folder {sharedBinDir}", exc_info=True)
		return
	# The quick move into an empty hub runs now so the tools exist before the
	# first use; hashing and version checks are slow and run off the main thread.
	for bundledPath, sharedPath in toolPairs:
		_reconcileBundledTool(bundledPath, sharedPath, True)
	pendingPairs = [pair for pair in toolPairs if os.path.exists(pair[0])]
	if not pendingPairs:
		return
	threading.Thread(target=_reconcilePendingTools, args=(pendingPairs,), name="xTrackToolCheck", daemon=True).start()
