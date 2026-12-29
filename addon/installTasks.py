# installTasks.py
# Copyright (C) 2026 Chai Chaimee
# Licensed under GNU General Public License. See COPYING.txt for details.

import os
import shutil
import logHandler


LEGACY_ARCH_FOLDERS = ("x86", "x64")


def onInstall():
	"""
	numpy and pyaudiowpatch are no longer shipped inside the add-on. They are
	downloaded into the shared library folder (ChaiChaimee\\bin) the first
	time they are missing, as the build that matches this NVDA's Python and
	bitness. Earlier releases shipped them under globalPlugins/xTrack/libs/x86
	and libs/x64; those two folders are removed here when they are still
	present, because nothing reads them any more.
	"""
	addonDir = os.path.dirname(os.path.abspath(__file__))
	libsDir = os.path.join(addonDir, "globalPlugins", "xTrack", "libs")
	if not os.path.isdir(libsDir):
		return
	for folderName in LEGACY_ARCH_FOLDERS:
		legacyPath = os.path.join(libsDir, folderName)
		if not os.path.isdir(legacyPath):
			continue
		try:
			shutil.rmtree(legacyPath)
			logHandler.log.info("xTrack: removed legacy libs/%s folder during install." % folderName)
		except OSError:
			# Harmless: nothing reads the folder; log so it can be investigated.
			logHandler.log.exception("xTrack: failed to remove legacy libs/%s folder during install." % folderName)
