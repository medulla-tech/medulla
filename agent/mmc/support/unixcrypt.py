# SPDX-FileCopyrightText: 2026 Siveo <support@siveo.net>
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replacement for crypt.crypt(), the crypt module was removed in Python 3.13.

Calls crypt() from the system libcrypt (libxcrypt on Debian), as the
standard library module did, so the generated hashes are unchanged.
"""

import ctypes
import ctypes.util
import threading

_lock = threading.Lock()
_crypt_func = None


def _load():
    global _crypt_func
    if _crypt_func is None:
        name = ctypes.util.find_library("crypt")
        lib = ctypes.CDLL(name, use_errno=True) if name else ctypes.CDLL(None, use_errno=True)
        func = lib.crypt
        func.argtypes = (ctypes.c_char_p, ctypes.c_char_p)
        func.restype = ctypes.c_char_p
        _crypt_func = func
    return _crypt_func


def crypt(word, salt):
    """Hash `word` with `salt` like crypt.crypt() (e.g. salt "$6$xxxx$" for SHA-512)."""
    func = _load()
    # crypt() returns a static buffer: serialize the calls and copy the result
    with _lock:
        result = func(word.encode("utf-8"), salt.encode("utf-8"))
        if result is None:
            errno = ctypes.get_errno()
            raise OSError(errno, "crypt() failed")
        return result.decode("utf-8")
