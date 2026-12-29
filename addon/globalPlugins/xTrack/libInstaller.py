# libInstaller.py

# The recorder needs two native packages, numpy and pyaudiowpatch. They are not shipped with the add-on: they are
# downloaded once from PyPI, as the wheels that match this NVDA's Python and bitness, into the shared library folder
# (ChaiChaimee\bin), one folder per package, the same layout the other add-ons of ChaiChaimee use. A package that
# is already there (installed by another add-on, for example numpy) is used as it is and is never overwritten.
# Wheels are fetched only from files.pythonhosted.org and are checked against the SHA-256 that PyPI publishes.
# The check reads the disk only; the download runs on a background thread.

import hashlib
import http.client
import importlib
import json
import os
import shutil
import sys
import sysconfig
import threading
import time
import urllib.error
import urllib.request
import zipfile

import addonHandler
import queueHandler
import tones
import ui
from logHandler import log

from . import netUtils

addonHandler.initTranslation()

PYPI = "https://pypi.org/pypi/%s/%s/json"
ALLOWED_PREFIX = "https://files.pythonhosted.org/"
USER_AGENT = "NVDA-xTrack"
CHUNK = 256 * 1024
OWN_MARKER = ".xtrack-ok"
# Marker written by the OCR add-on of the same author for the packages it installs; its first field is the Python tag.
MARKER_NAMES = (OWN_MARKER, ".thaiocr-ok")
STAGING_PREFIX = "xtrack-"

# (distribution folder name, module that proves the install)
LIBRARIES = (
	("numpy", "numpy"),
	("pyaudiowpatch", "pyaudiowpatch"),
)
PYAUDIOWPATCH_VERSION = "0.2.12.9"

OFFLINE = "offline"
UNSUPPORTED = "unsupported"
CORRUPT = "corrupt"
EXTRACT = "extract"


class SetupError(Exception):
	def __init__(self, code, detail=""):
		super().__init__(code, detail)
		self.code = code
		self.detail = detail


def _is64Bit():
	return sys.maxsize > 2 ** 32


def pythonTag():
	major, minor = sys.version_info[:2]
	platform = sysconfig.get_platform().replace("-", "_").replace(".", "_")
	return "cp%d%d_%s" % (major, minor, platform)


def _wantedVersion(distribution):
	if distribution == "pyaudiowpatch":
		return PYAUDIOWPATCH_VERSION
	# 32-bit NVDA (Python 3.11) takes NumPy 1 so that the OCR add-on, which has no modern onnxruntime for 32-bit and
	# builds its legacy package set on NumPy 1, can share this copy; 64-bit NVDA takes the NumPy 2 build.
	return "2.2.6" if _is64Bit() else "1.26.4"


def _markerTag(folder):
	for name in MARKER_NAMES:
		path = os.path.join(folder, name)
		if os.path.isfile(path):
			try:
				with open(path, encoding="utf-8") as marker:
					return marker.read().strip().partition("|")[0]
			except OSError:
				return ""
	return None


def _isUsable(folder, module):
	"""True for a finished install that holds the module and, when a marker says so, was built for this Python."""
	if folder.endswith(".tmp"):
		return False
	if not (os.path.isdir(os.path.join(folder, module)) or os.path.isfile(os.path.join(folder, module + ".py"))):
		return False
	tag = _markerTag(folder)
	return tag is None or tag == pythonTag()


def packageFolders(hubDir, distribution, module):
	"""Usable folders of a package in the hub, newest first. A numbered sibling (numpy~2) counts as the package."""
	if not os.path.isdir(hubDir):
		return []
	found = []
	for entry in os.listdir(hubDir):
		folder = os.path.join(hubDir, entry)
		if os.path.isdir(folder) and entry.split("~", 1)[0].lower() == distribution and _isUsable(folder, module):
			found.append(folder)
	return sorted(found, key=os.path.getmtime, reverse=True)


def usablePackageFolders(hubDir):
	"""[(distribution, folder)] of the newest usable install of every package this add-on needs."""
	result = []
	for distribution, module in LIBRARIES:
		folders = packageFolders(hubDir, distribution, module)
		if folders:
			result.append((distribution, folders[0]))
	return result


def missingLibraries(hubDir):
	return [entry for entry in LIBRARIES if not packageFolders(hubDir, entry[0], entry[1])]


def _suffixes():
	major, minor = sys.version_info[:2]
	platform = sysconfig.get_platform().replace("-", "_").replace(".", "_")
	suffixes = ["-cp%d%d-cp%d%d-%s.whl" % (major, minor, major, minor, platform)]
	suffixes.extend("-cp%d%d-abi3-%s.whl" % (major, abi, platform) for abi in range(minor, 1, -1))
	suffixes.append("-py3-none-%s.whl" % platform)
	return tuple(suffixes)


def findWheel(distribution, version):
	request = urllib.request.Request(PYPI % (distribution, version), headers={"User-Agent": USER_AGENT})
	try:
		with netUtils.openUrl(request, timeout=60) as response:
			files = json.loads(response.read())["urls"]
	except (OSError, ValueError, KeyError, http.client.HTTPException) as error:
		raise SetupError(OFFLINE, "%s %s: %s" % (distribution, version, error))
	for suffix in _suffixes():
		for item in files:
			if item.get("packagetype") == "bdist_wheel" and item.get("filename", "").endswith(suffix):
				return item
	raise SetupError(UNSUPPORTED, "%s %s" % (distribution, version))


def _download(url, destination):
	if not url.startswith(ALLOWED_PREFIX):
		raise SetupError(CORRUPT, "unexpected download address")
	request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
	try:
		with netUtils.openUrl(request, timeout=60) as response, open(destination, "wb") as output:
			while True:
				block = response.read(CHUNK)
				if not block:
					break
				output.write(block)
	except (OSError, http.client.HTTPException) as error:
		raise SetupError(OFFLINE, str(error))


def _digest(path):
	value = hashlib.sha256()
	with open(path, "rb") as source:
		for block in iter(lambda: source.read(1 << 20), b""):
			value.update(block)
	return value.hexdigest()


def _extract(archive, staging):
	root = os.path.realpath(staging)
	with zipfile.ZipFile(archive) as package:
		for member in package.namelist():
			if not os.path.realpath(os.path.join(root, member)).startswith(root + os.sep):
				raise SetupError(CORRUPT, "unsafe path in package")
		package.extractall(staging)


def _removeStaging(hubDir, path):
	"""Removes this add-on's own staging folder, nothing else."""
	root = os.path.normcase(os.path.realpath(hubDir))
	target = os.path.normcase(os.path.realpath(path))
	if not os.path.basename(target).startswith(STAGING_PREFIX) or not target.startswith(root + os.sep):
		return
	if os.path.isdir(target):
		shutil.rmtree(target, ignore_errors=True)


def _removeOwnInstall(hubDir, folder):
	"""Removes an earlier install made by this add-on (it carries the own marker), nothing else."""
	root = os.path.normcase(os.path.realpath(hubDir))
	target = os.path.normcase(os.path.realpath(folder))
	if not target.startswith(root + os.sep) or not os.path.isfile(os.path.join(folder, OWN_MARKER)):
		return
	shutil.rmtree(folder, ignore_errors=True)


def _freeTarget(hubDir, distribution):
	"""A folder name that is free now. A folder of this name that this add-on did not install belongs to another
	add-on and is never replaced; a numbered sibling is used instead."""
	candidate = os.path.join(hubDir, distribution)
	number = 1
	while os.path.exists(candidate):
		_removeOwnInstall(hubDir, candidate)
		if not os.path.exists(candidate):
			break
		number += 1
		candidate = os.path.join(hubDir, "%s~%d" % (distribution, number))
	return candidate


def _moveIntoPlace(staging, target):
	for attempt in range(5):
		try:
			os.replace(staging, target)
			return
		except OSError:
			if attempt == 4:
				raise
			time.sleep(0.4)


def _installOne(hubDir, distribution):
	version = _wantedVersion(distribution)
	item = findWheel(distribution, version)
	archive = os.path.join(hubDir, STAGING_PREFIX + item["filename"] + ".part")
	staging = os.path.join(hubDir, STAGING_PREFIX + distribution + ".tmp")
	started = time.monotonic()
	try:
		_download(item["url"], archive)
		if _digest(archive) != item.get("digests", {}).get("sha256"):
			raise SetupError(CORRUPT, distribution)
		_removeStaging(hubDir, staging)
		try:
			_extract(archive, staging)
			with open(os.path.join(staging, OWN_MARKER), "w", encoding="utf-8") as marker:
				marker.write("%s|xtrack" % pythonTag())
			target = _freeTarget(hubDir, distribution)
			_moveIntoPlace(staging, target)
		except (OSError, zipfile.BadZipFile) as error:
			raise SetupError(EXTRACT, str(error))
		log.info("xTrack: installed %s into %s in %.0f s" % (item["filename"], target, time.monotonic() - started))
	finally:
		_removeStaging(hubDir, staging)
		if os.path.exists(archive):
			os.remove(archive)


def installMissing(hubDir):
	"""Downloads the packages that are missing from the hub; returns their names. Blocking, background thread only."""
	pending = missingLibraries(hubDir)
	if not pending:
		return []
	os.makedirs(hubDir, exist_ok=True)
	log.info("xTrack: downloading %s into %s" % (", ".join(entry[0] for entry in pending), hubDir))
	for distribution, module in pending:
		_installOne(hubDir, distribution)
	importlib.invalidate_caches()
	return [entry[0] for entry in pending]


def _announce(text):
	queueHandler.queueFunction(queueHandler.eventQueue, ui.message, text)


def _beep(frequency, duration):
	queueHandler.queueFunction(queueHandler.eventQueue, tones.beep, frequency, duration)


_runLock = threading.Lock()


def _run(hubDir, onInstalled):
	if not _runLock.acquire(blocking=False):
		return
	try:
		_announce(_("Downloading audio libraries"))
		_beep(660, 80)
		try:
			installed = installMissing(hubDir)
		except SetupError as error:
			log.error("xTrack: audio libraries were not installed (%s): %s" % (error.code, error.detail))
			_announce(_("Audio libraries could not be downloaded"))
			return
		except OSError:
			log.error("xTrack: audio libraries were not installed", exc_info=True)
			_announce(_("Audio libraries could not be downloaded"))
			return
		if installed:
			onInstalled(hubDir)
		_beep(990, 120)
		_announce(_("Audio libraries ready"))
	finally:
		_runLock.release()


def startMissingLibrariesCheck(hubDir, onInstalled):
	"""Reads the disk, and when a package is missing starts the download on a background thread."""
	if not missingLibraries(hubDir):
		return
	threading.Thread(target=_run, args=(hubDir, onInstalled), name="xTrackLibInstaller", daemon=True).start()
