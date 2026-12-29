# overlay_loader.py

import os
import sys

from . import libInstaller


def _addDllDirectorySafe(path):
	if not os.path.isdir(path):
		return
	if hasattr(os, "add_dll_directory"):
		try:
			os.add_dll_directory(path)
		except (OSError, FileNotFoundError):
			pass


def _addSysPathSafe(path):
	if os.path.isdir(path) and path not in sys.path:
		sys.path.insert(0, path)


def _logWarning(message):
	try:
		from logHandler import log
		log.warning("[overlay_loader] %s" % message)
	except ImportError:
		import builtins
		builtins.print("[overlay_loader] WARNING: %s" % message)


def _logInfo(message):
	try:
		from logHandler import log
		log.info("[overlay_loader] %s" % message)
	except ImportError:
		import builtins
		builtins.print("[overlay_loader] %s" % message)


def _addPackageFolder(folder):
	"""Puts a downloaded package folder on sys.path and registers the folders its DLLs sit in."""
	_addSysPathSafe(folder)
	_addDllDirectorySafe(folder)
	try:
		entries = os.listdir(folder)
	except OSError:
		return
	for entry in entries:
		if entry.endswith(".libs"):
			_addDllDirectorySafe(os.path.join(folder, entry))


def overlayBinaries(hubDir):
	"""
	Wires up sys.path for the recorder.

	The add-on's own 'libs' folder (recorder_backend.py, pydub) is added
	first. numpy and pyaudiowpatch are not shipped with the add-on: they are
	downloaded into the shared hub (ChaiChaimee\\bin) by libInstaller, one folder
	per package, and each folder found there for this Python is added here.
	This function never copies or deletes files; it only inserts paths, which
	keeps it well under NVDA's main-thread execution budget on every startup.
	It runs again after a download finishes.

	IMPORTANT: pyaudiowpatch/__init__.py does an ABSOLUTE import,
	`import _portaudiowpatch as pa` (not a relative `from . import`), so
	for that to resolve, the pyaudiowpatch package folder itself
	(<hub>\\pyaudiowpatch\\pyaudiowpatch) must be inserted into sys.path
	directly -- adding only its parent is not enough, since Python has no
	way to find a top-level "_portaudiowpatch" module sitting one level
	deeper than a sys.path entry. add_dll_directory is a separate, unrelated
	mechanism (it only affects how Windows resolves DLLs that
	_portaudiowpatch.pyd itself depends on); it does not make the .pyd
	importable, so both steps are required.
	"""
	libsDir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "libs")
	if os.path.isdir(libsDir):
		_addSysPathSafe(libsDir)
	else:
		_logWarning("libs directory not found at %s, recorder_backend.py cannot be imported" % libsDir)

	folders = dict(libInstaller.usablePackageFolders(hubDir))
	for distribution, module in libInstaller.LIBRARIES:
		folder = folders.get(distribution)
		if not folder:
			_logWarning("%s not found in %s; it is downloaded when missing" % (distribution, hubDir))
			continue
		_addPackageFolder(folder)

	pyaudiowpatchFolder = folders.get("pyaudiowpatch")
	if not pyaudiowpatchFolder:
		return
	pyaudiowpatchPkgDir = os.path.join(pyaudiowpatchFolder, "pyaudiowpatch")
	_addSysPathSafe(pyaudiowpatchPkgDir)
	_addDllDirectorySafe(pyaudiowpatchPkgDir)

	try:
		import pyaudiowpatch  # noqa: F401
		_logInfo("Successfully loaded pyaudiowpatch from %s" % pyaudiowpatchFolder)
	except (ImportError, OSError) as e:
		# A missing or mismatched .pyd/DLL surfaces as ImportError or OSError.
		_logWarning("pyaudiowpatch import failed: %s" % e)
