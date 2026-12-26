"""Legacy-compatible DataServer persistence (accounts and character records)."""

from __future__ import annotations

import json
import os
import shutil
import struct
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .protocol import (
    CHAR_LEVEL_OFFSET,
    CHAR_NAME_MAXLEN,
    PLAY_CHAR_MAX,
    ProtocolError,
    SM_TRANSCODE_RECORDDATA,
    SR_RECORD_DEFAULT_SIZE,
    SR_RECORD_MEMORY_SIZE,
    TRANS_RECORD_DATA_SIZE,
    CharacterSummary,
    decode_cstr,
    encode_cstr,
    parse_record_header,
)
from .warehouse import WAREHOUSE_SIZE

ACCOUNT_HEADER = b"PS_TAILID 1.10"
ACCOUNT_SIZE = 240
ACCOUNT_HEADER_SIZE = 16
ACCOUNT_ID_SIZE = 32
ACCOUNT_CHAR_NAME_SIZE = 32
_RESERVED_PREFIX = "\uff03"  # CP949 bytes A3 A3 (fullwidth number sign)
_ACCOUNT_STRUCT = struct.Struct("<16s32s" + "32s" * PLAY_CHAR_MAX)


def user_code(name: str | bytes) -> int:
    """Legacy GetUserCode: uppercase ASCII letters, sum bytes modulo 256."""
    raw = name if isinstance(name, bytes) else str(name).encode("utf-8")
    total = 0
    for byte in raw:
        if 0x61 <= byte <= 0x7A:
            byte -= 0x20
        total = (total + byte) & 0xFF
    return total


def is_reserved_filename(name: str) -> bool:
    lower = name.lower()
    if len(lower) == 3 and lower in {"prn", "con"}:
        return True
    if len(lower) == 4 and lower[3].isdigit() and lower[:3] in {"com", "lpt"}:
        return True
    return False


def reserved_filename(name: str) -> str:
    if is_reserved_filename(name):
        return f"{_RESERVED_PREFIX}{name}"
    return name


def is_safe_account_id(user_id: str) -> bool:
    return (
        bool(user_id)
        and len(user_id.encode("utf-8")) <= 31
        and not any(ch in user_id for ch in ("\x00", "/", "\\"))
    )


def validate_character_name(name: str) -> bool:
    if not name or len(name.encode("utf-8")) >= CHAR_NAME_MAXLEN:
        return False
    if name in {".", ".."}:
        return False
    if any(ch in name for ch in ("\x00", "/", "\\")):
        return False
    if any(ord(ch) < 0x20 for ch in name):
        return False
    return True


@dataclass
class AccountData:
    header: str
    user_id: str
    characters: list[str]

    def to_bytes(self) -> bytes:
        names = list(self.characters)[:PLAY_CHAR_MAX]
        names += [""] * (PLAY_CHAR_MAX - len(names))
        return _ACCOUNT_STRUCT.pack(
            encode_cstr(self.header, ACCOUNT_HEADER_SIZE),
            encode_cstr(self.user_id, ACCOUNT_ID_SIZE),
            *[encode_cstr(n, ACCOUNT_CHAR_NAME_SIZE) for n in names],
        )

    @classmethod
    def from_bytes(cls, data: bytes) -> "AccountData":
        raw = (data or b"")[:ACCOUNT_SIZE].ljust(ACCOUNT_SIZE, b"\x00")
        fields = _ACCOUNT_STRUCT.unpack(raw)
        return cls(
            decode_cstr(fields[0]),
            decode_cstr(fields[1]),
            [decode_cstr(value) for value in fields[2:]],
        )


class GameStorage:
    """Stores DataServer files at ``data_root`` (the DataServer directory)."""

    def __init__(
        self,
        data_root: str | Path,
        *,
        character_name_list_dir: str | Path | None = None,
    ) -> None:
        self.data_root = Path(data_root)
        self.userinfo_dir = self.data_root / "userinfo"
        self.userdata_dir = self.data_root / "userdata"
        self.userdata_backup_dir = self.data_root / "userdata_backup"
        self.deleted_dir = self.data_root / "deleted"
        self.password_dir = self.data_root / "password"
        self.character_name_list_dir = (
            Path(character_name_list_dir)
            if character_name_list_dir is not None
            else None
        )

    # -- paths -------------------------------------------------------------

    def account_path(self, user_id: str) -> Path:
        filename = f"{reserved_filename(user_id)}.dat"
        return self.userinfo_dir / str(user_code(user_id)) / filename

    def record_path(self, name: str) -> Path:
        return (
            self.userdata_dir
            / str(user_code(name))
            / f"{name}.dat"
        )

    def backup_path(self, name: str) -> Path:
        return (
            self.userdata_backup_dir
            / str(user_code(name))
            / f"{name}.dat"
        )

    def deleted_path(self, name: str) -> Path:
        return self.deleted_dir / f"{name}.dat"

    def quest_path(self, name: str) -> Path:
        return (
            self.data_root
            / "quests"
            / str(user_code(name))
            / f"{reserved_filename(name)}.json"
        )

    def save_quest_state(
        self, name: str, state: Mapping[str, object]
    ) -> bool:
        if not validate_character_name(name):
            raise ValueError("unsafe character name")
        data = json.dumps(
            state, ensure_ascii=False, sort_keys=True
        ).encode("utf-8")
        try:
            self._atomic_write(self.quest_path(name), data)
        except OSError:
            return False
        return True

    def load_quest_state(self, name: str) -> dict[str, object] | None:
        if not validate_character_name(name):
            return None
        try:
            raw = self.quest_path(name).read_text(encoding="utf-8")
            state = json.loads(raw)
        except (OSError, ValueError):
            return None
        return state if isinstance(state, dict) else None

    def warehouse_path(self, name: str) -> Path:
        return (
            self.data_root
            / "warehouse"
            / str(user_code(name))
            / f"{reserved_filename(name)}.bin"
        )

    def save_warehouse(self, name: str, payload: bytes) -> bool:
        if not validate_character_name(name):
            raise ValueError("unsafe character name")
        if len(payload) != WAREHOUSE_SIZE:
            raise ValueError("invalid warehouse size")
        try:
            self._atomic_write(self.warehouse_path(name), payload)
        except OSError:
            return False
        return True

    def load_warehouse(self, name: str) -> bytes | None:
        if not validate_character_name(name):
            return None
        try:
            payload = self.warehouse_path(name).read_bytes()
        except OSError:
            return None
        return payload if len(payload) == WAREHOUSE_SIZE else None

    def currency_path(self, name: str) -> Path:
        return (
            self.data_root
            / "currency"
            / f"{reserved_filename(name)}.json"
        )

    def save_currency(
        self, name: str, state: Mapping[str, object]
    ) -> bool:
        if not validate_character_name(name):
            raise ValueError("unsafe character name")
        data = json.dumps(
            state, ensure_ascii=False, sort_keys=True
        ).encode("utf-8")
        try:
            self._atomic_write(self.currency_path(name), data)
        except OSError:
            return False
        return True

    def load_currency(self, name: str) -> dict[str, object] | None:
        if not validate_character_name(name):
            return None
        try:
            raw = self.currency_path(name).read_text(encoding="utf-8")
            state = json.loads(raw)
        except (OSError, ValueError):
            return None
        return state if isinstance(state, dict) else None

    def prestige_path(self, name: str) -> Path:
        return (
            self.data_root
            / "prestige"
            / f"{reserved_filename(name)}.json"
        )

    def save_prestige(
        self, name: str, state: Mapping[str, object]
    ) -> bool:
        if not validate_character_name(name):
            raise ValueError("unsafe character name")
        data = json.dumps(
            state, ensure_ascii=False, sort_keys=True
        ).encode("utf-8")
        try:
            self._atomic_write(self.prestige_path(name), data)
        except OSError:
            return False
        return True

    def load_prestige(self, name: str) -> dict[str, object] | None:
        if not validate_character_name(name):
            return None
        try:
            raw = self.prestige_path(name).read_text(encoding="utf-8")
            state = json.loads(raw)
        except (OSError, ValueError):
            return None
        return state if isinstance(state, dict) else None

    # -- helpers -----------------------------------------------------------

    @staticmethod
    def _atomic_write(path: Path, data: bytes) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        temp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
        try:
            temp.write_bytes(data)
            os.replace(temp, path)
        finally:
            try:
                if temp.exists():
                    temp.unlink()
            except OSError:
                pass

    @staticmethod
    def _read_account_file(path: Path) -> AccountData | None:
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            return None
        except OSError:
            return None
        return AccountData.from_bytes(data)

    def _write_account(self, user_id: str, account: AccountData) -> None:
        self._atomic_write(self.account_path(user_id), account.to_bytes())

    def load_account(self, user_id: str) -> AccountData | None:
        if not is_safe_account_id(user_id):
            return None
        return self._read_account_file(self.account_path(user_id))

    def list_accounts(self) -> list[str]:
        """Return the account ids found in ``userinfo/<code>/*.dat``."""
        if not self.userinfo_dir.is_dir():
            return []
        accounts: set[str] = set()
        for directory in sorted(self.userinfo_dir.iterdir()):
            if not directory.is_dir():
                continue
            for path in sorted(directory.glob("*.dat")):
                account = self._read_account_file(path)
                if account is not None and account.user_id:
                    accounts.add(account.user_id)
        return sorted(accounts)

    def character_summary(self, name: str) -> CharacterSummary | None:
        """Read a character summary by record name (independent of account)."""
        if not validate_character_name(name):
            return None
        state, raw = self._record_state(self.record_path(name), name)
        if state != "ok" or raw is None:
            return None
        return self._summary_from_record(name, raw)

    def load_named_record(self, name: str) -> bytes | None:
        """Read the padded record bytes for a valid character name."""
        if not validate_character_name(name):
            return None
        state, raw = self._record_state(self.record_path(name), name)
        if state != "ok" or raw is None:
            return None
        return raw

    def ensure_account(self, user_id: str) -> AccountData:
        """Create or load the sPLAY_USER_DATA file (SendUserDataToClient)."""
        if not is_safe_account_id(user_id):
            raise ValueError("unsafe account id")
        path = self.account_path(user_id)
        account = self._read_account_file(path)
        if account is not None and account.user_id.lower() == user_id.lower():
            return account
        if path.exists():
            # Keep unreadable/mismatched account files next to the new one.
            try:
                shutil.copyfile(path, path.with_name(path.name + ".bad"))
            except OSError:
                pass
        account = AccountData(
            ACCOUNT_HEADER.decode("ascii"), user_id, [""] * PLAY_CHAR_MAX
        )
        self._write_account(user_id, account)
        return account

    # -- name validation ---------------------------------------------------

    def _character_filename_bytes(self, name: str) -> bytes:
        filename = f"{reserved_filename(name)}.dat"
        return filename.encode("utf-8")

    def check_name_allowed(self, name: str) -> bool:
        """Mimic c_CheckName: a matching entry in <code>.txt forbids the name."""
        if self.character_name_list_dir is None:
            return True
        code = user_code(name)
        path = self.character_name_list_dir / f"{code}.txt"
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            return True
        except OSError:
            return True
        if not data:
            return False
        target = self._character_filename_bytes(name)
        for offset in range(0, len(data) - (len(data) % 48), 48):
            entry = data[offset : offset + 48].split(b"\x00", 1)[0]
            if entry == target:
                return False
        return True

    def is_data(self, name: str) -> bool:
        """Return True when the name is invalid or already has a record file."""
        if not validate_character_name(name):
            return True
        if not self.check_name_allowed(name):
            return True
        return self.record_path(name).exists()

    def account_character_name(self, user_id: str, name: str) -> str | None:
        path = self.account_path(user_id)
        account = self._read_account_file(path)
        if account is None:
            return None
        for stored in account.characters:
            if stored and stored.lower() == name.lower():
                return stored
        return None

    # -- character file state ---------------------------------------------

    @staticmethod
    def _pad_record(raw: bytes) -> bytes:
        return raw[:TRANS_RECORD_DATA_SIZE].ljust(
            TRANS_RECORD_DATA_SIZE, b"\x00"
        )

    @classmethod
    def _record_state(cls, path: Path, name: str) -> tuple[str, bytes | None]:
        try:
            raw = path.read_bytes()
        except FileNotFoundError:
            return "missing", None
        except OSError:
            return "missing", None
        padded = cls._pad_record(raw)
        try:
            header = parse_record_header(padded)
        except ProtocolError:
            header = None
        if header is not None and header.name.lower() == name.lower():
            return "ok", padded
        if not any(raw):
            return "placeholder", padded
        return "bad", padded

    @staticmethod
    def _summary_from_record(
        name: str, raw: bytes
    ) -> CharacterSummary | None:
        try:
            header = parse_record_header(raw)
        except ProtocolError:
            return None
        if header.name.lower() != name.lower():
            return None
        return CharacterSummary(
            name=header.name,
            model_name=header.model_name,
            model_name2=header.model_name2,
            job_code=header.job_code,
            level=header.level,
            brood=header.brood,
            armor_code=0,
            start_field=header.start_field,
            pos_x=header.pos_x,
            pos_z=header.pos_z,
        )

    # -- account character list -------------------------------------------

    def list_characters(self, user_id: str) -> list[CharacterSummary]:
        account = self.ensure_account(user_id)
        changed = False
        result: list[CharacterSummary] = []
        for index, name in enumerate(account.characters):
            if not name:
                continue
            if not validate_character_name(name):
                continue
            main_state, raw = self._record_state(self.record_path(name), name)
            if main_state != "ok":
                backup_state, backup_raw = self._record_state(
                    self.backup_path(name), name
                )
                if backup_state == "ok":
                    assert backup_raw is not None
                    try:
                        restored = self.backup_path(name).read_bytes()
                    except OSError:
                        restored = backup_raw[:TRANS_RECORD_DATA_SIZE]
                    self._atomic_write(self.record_path(name), restored)
                    main_state, raw = "ok", backup_raw
                elif main_state == "bad" or backup_state == "bad":
                    # Keep unreadable entries in the account, just don't show them.
                    continue
                else:
                    # Placeholder (created, never saved) or missing record:
                    # the legacy server drops the account slot and deletes
                    # the never-saved file so the name can be created again.
                    if main_state == "placeholder":
                        try:
                            self.record_path(name).unlink()
                        except OSError:
                            pass
                    account.characters[index] = ""
                    changed = True
                    continue
            if raw is None:
                continue
            if len(name.encode("utf-8")) >= CHAR_NAME_MAXLEN:
                continue
            summary = self._summary_from_record(name, raw)
            if summary is not None:
                result.append(summary)
        if changed:
            self._write_account(user_id, account)
        return result

    # -- character create/delete ------------------------------------------

    def create_character(self, user_id: str, name: str) -> bool:
        path = self.account_path(user_id)
        account = self._read_account_file(path)
        if account is None:
            return False
        if self.is_data(name):
            return False
        if any(
            stored and stored.lower() == name.lower()
            for stored in account.characters
        ):
            return False
        for index, stored in enumerate(account.characters):
            if not stored:
                account.characters[index] = name
                self._write_account(user_id, account)
                self._atomic_write(
                    self.record_path(name),
                    b"\x00" * SR_RECORD_MEMORY_SIZE,
                )
                return True
        return False

    def delete_character(self, user_id: str, name: str) -> bool:
        path = self.account_path(user_id)
        account = self._read_account_file(path)
        if account is None:
            return False
        for index, stored in enumerate(account.characters):
            if stored and stored.lower() == name.lower():
                account.characters[index] = ""
                self._write_account(user_id, account)
                if not validate_character_name(stored):
                    return True
                record_path = self.record_path(stored)
                raw: bytes | None = None
                try:
                    raw = self._pad_record(record_path.read_bytes())
                except OSError:
                    raw = None
                if raw is not None:
                    level = struct.unpack_from("<i", raw, CHAR_LEVEL_OFFSET)[0]
                    if level >= 10:
                        deleted = self.deleted_path(stored)
                        deleted.parent.mkdir(parents=True, exist_ok=True)
                        # Legacy CopyFile(..., bFailIfExists): level >= 20 keeps an
                        # existing deleted/ archive; level 10-19 overwrites it.
                        if level < 20 or not deleted.exists():
                            try:
                                shutil.copyfile(record_path, deleted)
                            except OSError:
                                pass
                try:
                    record_path.unlink()
                except OSError:
                    pass
                return True
        return True

    # -- record load/save --------------------------------------------------

    def load_character_record(self, user_id: str, name: str) -> bytes | None:
        stored = self.account_character_name(user_id, name)
        if stored is None or not validate_character_name(stored):
            return None
        path = self.record_path(stored)
        try:
            raw = self._pad_record(path.read_bytes())
        except OSError:
            return None
        if not any(raw):
            return None
        try:
            header = parse_record_header(raw)
        except ProtocolError:
            return None
        if header.size <= 0 or header.size > TRANS_RECORD_DATA_SIZE:
            return None
        if header.code != SM_TRANSCODE_RECORDDATA:
            return None
        return raw

    def save_record(self, name: str, payload: bytes) -> bool:
        if not validate_character_name(name):
            return False
        if len(payload) < 8:
            return False
        size = struct.unpack_from("<i", payload, 0)[0]
        if size <= 0 or size > TRANS_RECORD_DATA_SIZE or size > len(payload):
            return False
        write_len = max(size, SR_RECORD_DEFAULT_SIZE)
        if write_len > len(payload):
            data = bytes(payload[:size]).ljust(write_len, b"\x00")
        else:
            data = bytes(payload[:write_len])
        main = self.record_path(name)
        backup = self.backup_path(name)
        if main.exists():
            backup.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copyfile(main, backup)
            except OSError:
                pass
        try:
            self._atomic_write(main, data)
        except OSError:
            return False
        return True


__all__ = [
    "ACCOUNT_HEADER",
    "AccountData",
    "GameStorage",
    "is_reserved_filename",
    "is_safe_account_id",
    "reserved_filename",
    "user_code",
    "validate_character_name",
]
