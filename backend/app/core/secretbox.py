"""Encryption at rest for small secrets in the database (two-factor secrets).

Fernet (AES-128-CBC + HMAC). The key comes from SECRET_KEY or, if unset, from a file that is created once with owner-only
permissions. Stored values carry a prefix so older plain values still read and are re-encrypted the next time they are written.
"""

import os
from functools import lru_cache
from pathlib import Path

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

PREFIX = "enc1:"


class SecretBoxError(Exception):
    """The stored value cannot be decrypted with the current key."""


@lru_cache
def _fernet() -> Fernet:
    s = get_settings()
    if s.secret_key is not None:
        return Fernet(s.secret_key.get_secret_value().encode())
    path = Path(s.secret_key_file)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(Fernet.generate_key())
    return Fernet(path.read_bytes().strip())


def reset_cache() -> None:
    _fernet.cache_clear()


def encrypt(value: str) -> str:
    return PREFIX + _fernet().encrypt(value.encode()).decode()


def decrypt(stored: str) -> str:
    if not stored.startswith(PREFIX):
        return stored  # a value written before encryption existed
    try:
        return _fernet().decrypt(stored[len(PREFIX) :].encode()).decode()
    except InvalidToken as exc:
        raise SecretBoxError("The two-factor secret cannot be read with the current key.") from exc
