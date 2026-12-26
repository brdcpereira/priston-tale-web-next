"""Legacy-compatible offline password storage (*OFFLINE_PASSWORDS)."""

from __future__ import annotations

import hmac
import os
from pathlib import Path

PASSWORD_DIR_NAME = "password"
_FORBIDDEN_ID_CHARS = set('\\/:*?"<>|.')
_FNV_MULTIPLIER = 1099511628211
_FNV_INITIAL = 1469598103934665603  # exact value from the legacy server
_ROUNDS = 20000


def offline_password_hash(user_id: str | bytes, password: str | bytes) -> str:
    """Return the 16-char uppercase hex hash used by the C++ server."""
    user_bytes = user_id if isinstance(user_id, bytes) else str(user_id).encode("utf-8")
    password_bytes = (
        password if isinstance(password, bytes) else str(password).encode("utf-8")
    )
    prefix = b"PristonWeb|"
    salted = bytearray(prefix + user_bytes + b"|" + password_bytes)
    # The legacy code lowercases the literal prefix plus the user ID only.
    for index in range(min(len(prefix) + len(user_bytes), len(salted))):
        byte = salted[index]
        if 0x41 <= byte <= 0x5A:
            salted[index] = byte + 0x20

    hash_value = _FNV_INITIAL
    mask = 0xFFFFFFFFFFFFFFFF
    for _ in range(_ROUNDS):
        for byte in salted:
            hash_value ^= byte
            hash_value = (hash_value * _FNV_MULTIPLIER) & mask
        hash_value ^= hash_value >> 29
    return f"{hash_value >> 32:08X}{hash_value & 0xFFFFFFFF:08X}"


def is_valid_password_id(user_id: str) -> bool:
    return bool(user_id) and not any(ch in _FORBIDDEN_ID_CHARS for ch in user_id)


class OfflinePasswordStore:
    """First login creates ``<data_root>/password/<id>.pw``; later logins check it."""

    def __init__(self, data_root: str | Path) -> None:
        self.data_root = Path(data_root)
        self.password_dir = self.data_root / PASSWORD_DIR_NAME

    def file_path(self, user_id: str) -> Path:
        return self.password_dir / f"{user_id}.pw"

    def verify_or_set(self, user_id: str, password: str) -> bool:
        if not is_valid_password_id(user_id):
            return False
        self.password_dir.mkdir(parents=True, exist_ok=True)
        expected = offline_password_hash(user_id, password)
        path = self.file_path(user_id)
        try:
            stored = path.read_bytes()
        except FileNotFoundError:
            try:
                descriptor = os.open(
                    path,
                    os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                    0o600,
                )
            except FileExistsError:
                try:
                    stored = path.read_bytes()
                except OSError:
                    return False
                stored_text = stored.split(b"\x00", 1)[0].decode(
                    "ascii", errors="replace"
                )
                return hmac.compare_digest(stored_text, expected)
            except OSError:
                return False
            try:
                with os.fdopen(descriptor, "wb") as handle:
                    handle.write(expected.encode("ascii"))
            except OSError:
                return False
            return True
        except OSError:
            return False
        stored_text = stored.split(b"\x00", 1)[0].decode("ascii", errors="replace")
        return hmac.compare_digest(stored_text, expected)


__all__ = [
    "OfflinePasswordStore",
    "is_valid_password_id",
    "offline_password_hash",
]
