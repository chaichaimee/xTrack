# netUtils.py

import ctypes
import socket
import ssl
import urllib.error
import urllib.parse
import urllib.request
from ctypes import wintypes

from logHandler import log

CERT_PROBE_TIMEOUT_SECONDS = 10
X509_ASN_ENCODING = 0x00000001
HTTPS_PORT = 443


class _UsageList(ctypes.Structure):
	_fields_ = [
		("cUsageIdentifier", wintypes.DWORD),
		("rgpszUsageIdentifier", ctypes.c_void_p),
	]


class _CertUsageMatch(ctypes.Structure):
	_fields_ = [
		("dwType", wintypes.DWORD),
		("Usage", _UsageList),
	]


class _CertChainPara(ctypes.Structure):
	_fields_ = [
		("cbSize", wintypes.DWORD),
		("RequestedUsage", _CertUsageMatch),
	]


def _isCertError(error):
	reason = getattr(error, "reason", error)
	return isinstance(reason, ssl.SSLCertVerificationError)


def _hostAndPort(request):
	url = request if isinstance(request, str) else request.full_url
	parts = urllib.parse.urlsplit(url)
	return parts.hostname, parts.port or HTTPS_PORT


def _certifiBundlePath():
	try:
		import certifi
		return certifi.where()
	except (ImportError, OSError):
		return None


def _refreshWindowsRoots(host, port):
	# Windows downloads a missing trusted root only when it is asked to build a
	# certificate chain for a server certificate. Python never asks, so the
	# chain is built here. The probe connection ends after the handshake and
	# carries no request data; every real request is still fully verified.
	probeContext = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
	probeContext.check_hostname = False
	probeContext.verify_mode = ssl.CERT_NONE
	with socket.create_connection((host, port), timeout=CERT_PROBE_TIMEOUT_SECONDS) as rawSocket:
		with probeContext.wrap_socket(rawSocket, server_hostname=host) as tlsSocket:
			certBytes = tlsSocket.getpeercert(True)
	if not certBytes:
		raise OSError("server sent no certificate")
	crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
	crypt32.CertCreateCertificateContext.restype = ctypes.c_void_p
	crypt32.CertCreateCertificateContext.argtypes = [wintypes.DWORD, ctypes.c_char_p, wintypes.DWORD]
	crypt32.CertGetCertificateChain.restype = wintypes.BOOL
	crypt32.CertGetCertificateChain.argtypes = [
		ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
		ctypes.POINTER(_CertChainPara), wintypes.DWORD, ctypes.c_void_p,
		ctypes.POINTER(ctypes.c_void_p),
	]
	crypt32.CertFreeCertificateChain.argtypes = [ctypes.c_void_p]
	crypt32.CertFreeCertificateContext.argtypes = [ctypes.c_void_p]
	certContext = crypt32.CertCreateCertificateContext(X509_ASN_ENCODING, certBytes, len(certBytes))
	if not certContext:
		raise ctypes.WinError(ctypes.get_last_error())
	chainContext = ctypes.c_void_p()
	chainPara = _CertChainPara()
	chainPara.cbSize = ctypes.sizeof(_CertChainPara)
	try:
		crypt32.CertGetCertificateChain(
			None, certContext, None, None, ctypes.byref(chainPara), 0, None, ctypes.byref(chainContext)
		)
	finally:
		if chainContext.value:
			crypt32.CertFreeCertificateChain(chainContext)
		crypt32.CertFreeCertificateContext(certContext)


def openUrl(request, timeout=None):
	"""Opens a URL with full certificate verification, repairing a missing local root first.

	Order: normal request, then a retry after Windows has fetched the missing trusted
	root, then a retry with the bundled Mozilla root list added to the system roots.
	"""
	extraArgs = {} if timeout is None else {"timeout": timeout}
	try:
		return urllib.request.urlopen(request, **extraArgs)
	except (urllib.error.URLError, ssl.SSLError) as error:
		if not _isCertError(error):
			raise
		firstError = error
	log.debugWarning("netUtils: certificate verification failed, repairing trusted roots")
	host, port = _hostAndPort(request)
	if host:
		try:
			_refreshWindowsRoots(host, port)
		except (OSError, ssl.SSLError, ValueError):
			log.debugWarning("netUtils: Windows root refresh failed", exc_info=True)
		else:
			try:
				return urllib.request.urlopen(request, context=ssl.create_default_context(), **extraArgs)
			except (urllib.error.URLError, ssl.SSLError) as error:
				if not _isCertError(error):
					raise
	bundlePath = _certifiBundlePath()
	if bundlePath:
		bundledContext = ssl.create_default_context(cafile=bundlePath)
		bundledContext.load_default_certs()
		log.debugWarning("netUtils: retrying with the bundled root list")
		return urllib.request.urlopen(request, context=bundledContext, **extraArgs)
	raise firstError
