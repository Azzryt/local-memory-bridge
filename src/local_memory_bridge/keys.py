"""Windows current-user DPAPI. No plaintext key file or non-Windows fallback."""

import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import tempfile
import time

from .errors import VaultError


class DataBlob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]


def _dpapi(data: bytes, protect: bool) -> bytes:
    if os.name != "nt":
        raise VaultError("windows_dpapi_required")
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    raw = ctypes.create_string_buffer(data)
    source = DataBlob(len(data), ctypes.cast(raw, ctypes.POINTER(ctypes.c_ubyte)))
    result = DataBlob()
    function = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    function.argtypes = [
        ctypes.POINTER(DataBlob),
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(DataBlob),
    ]
    function.restype = wintypes.BOOL
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(result)):
        raise VaultError("dpapi_unavailable_for_current_user")
    try:
        return ctypes.string_at(result.data, result.size)
    finally:
        kernel.LocalFree(result.data)


def _current_sid():
    advapi = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
    advapi.GetTokenInformation.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        ctypes.c_void_p,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
    ]
    advapi.ConvertSidToStringSidW.argtypes = [ctypes.c_void_p, ctypes.POINTER(wintypes.LPWSTR)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    token = wintypes.HANDLE()
    if not advapi.OpenProcessToken(wintypes.HANDLE(-1), 8, ctypes.byref(token)):
        raise VaultError("cannot_resolve_user_sid")
    try:
        size = wintypes.DWORD()
        advapi.GetTokenInformation(token, 1, None, 0, ctypes.byref(size))
        buffer = ctypes.create_string_buffer(size.value)
        if not advapi.GetTokenInformation(token, 1, buffer, size, ctypes.byref(size)):
            raise VaultError("cannot_resolve_user_sid")
        sid = ctypes.cast(buffer, ctypes.POINTER(ctypes.c_void_p))[0]
        text = wintypes.LPWSTR()
        if not advapi.ConvertSidToStringSidW(sid, ctypes.byref(text)):
            raise VaultError("cannot_resolve_user_sid")
        try:
            return text.value
        finally:
            kernel.LocalFree(ctypes.cast(text, ctypes.c_void_p))
    finally:
        kernel.CloseHandle(token)


def restrict_directory(path: Path):
    path.mkdir(parents=True, exist_ok=True, mode=0o700)
    if os.name == "nt":
        result = subprocess.run(
            ["icacls", str(path), "/inheritance:r", "/grant:r", f"*{_current_sid()}:(OI)(CI)F"],
            capture_output=True,
            creationflags=0x08000000,
        )
        if result.returncode:
            raise VaultError("cannot_restrict_vault_permissions")
    else:
        path.chmod(0o700)


def install_key(vault: Path, secret: bytes):
    restrict_directory(vault)
    target = vault / "vault.key"
    protected = _dpapi(secret, True)
    fd, name = tempfile.mkstemp(prefix=".wrapped-", dir=vault)
    try:
        with os.fdopen(fd, "wb") as stream:
            stream.write(protected)
            stream.flush()
            os.fsync(stream.fileno())
        # Atomic no-clobber publication: a competing initializer never replaces a key.
        os.link(name, target)
    finally:
        Path(name).unlink(missing_ok=True)


def load_key(vault: Path, create=False) -> bytes:
    vault = Path(vault)
    target = vault / "vault.key"
    if not target.exists():
        if not create or ((vault / "memory.db").exists() and not target.exists()):
            raise VaultError("missing_key_no_automatic_replacement")
        try:
            install_key(vault, os.urandom(32))
        except FileExistsError:
            pass
    for _ in range(3):
        try:
            secret = _dpapi(target.read_bytes(), False)
            if len(secret) != 32:
                raise VaultError("invalid_wrapped_key")
            return secret
        except FileNotFoundError:
            time.sleep(0.02)
    raise VaultError("key_unavailable")
