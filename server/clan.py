"""Clãs do servidor, compatíveis com ``DataServer/Clan/clans.txt``.

Modelo do legado (``ClanInGame.cpp``): cada clã tem número, marca (versão + BMP
32x32), fundador, donos, sub-chefes e membros, além do dinheiro acumulado.
"""

from __future__ import annotations

import struct
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .protocol import CLAN_MARK_FILE_SIZE, is_valid_clan_mark_bmp
from .storage import GameStorage

CLAN_RANK_MEMBER = 0
CLAN_RANK_VICE = 1
CLAN_RANK_OWNER = 2
CLAN_RANK_NAMES = ("member", "vice leader", "owner")

CLAN_ID_MAX = 999999
CLAN_MARK_BASE = 100_000_000
CLAN_MEMBER_MAX = 99
CLAN_MONEY_MAX = 2_000_000_000
CLAN_NAME_MIN = 2
CLAN_NAME_MAX = 19
CLAN_FIELD_MAX = 32
CLAN_NOTE_MAX = 128
CLAN_SECONDS_PER_DAY = 86400

CLAN_CODE_OK = 1
CLAN_CODE_REFUSED = 0
CLAN_CODE_INVALID = 100
CLAN_CODE_ALREADY = 2
CLAN_CODE_NAME = 3
CLAN_CODE_FULL = 4
CLAN_CODE_RANK_FULL = 3

KOREAN_DEFAULT_NOTE = "설명없음"
ENCODING = "cp949"


def _field(value: str | None, size: int) -> str:
    text = value or ""
    text = text.replace("\t", " ").replace("\r", " ").replace("\n", " ")
    return text[: max(0, size - 1)]


def clan_name_ok(name: str) -> bool:
    """2-19 bytes; sem espaços, caracteres de controle ou '='."""
    raw = name.encode(ENCODING, "replace")
    if not CLAN_NAME_MIN <= len(raw) <= CLAN_NAME_MAX:
        return False
    return all(value > 0x20 and value != 0x7F and value != ord("=") for value in raw)


@dataclass
class ClanMember:
    name: str
    account: str = ""
    rank: int = CLAN_RANK_MEMBER
    job_code: int = 0
    level: int = 0
    join_time: int = 0

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("clan member name is required")
        if not CLAN_RANK_MEMBER <= self.rank <= CLAN_RANK_OWNER:
            self.rank = CLAN_RANK_MEMBER


@dataclass
class Clan:
    clan_id: int
    name: str
    note: str = ""
    founder: str = ""
    register_time: int = 0
    money: int = 0
    point: int = 0
    mark_ver: int = 0
    below_since: int = 0
    members: list[ClanMember] = field(default_factory=list)

    def member(self, name: str) -> ClanMember | None:
        wanted = name.casefold()
        for member in self.members:
            if member.name.casefold() == wanted:
                return member
        return None

    def count_rank(self, rank: int) -> int:
        return sum(1 for member in self.members if member.rank == rank)


@dataclass(frozen=True)
class ClanRules:
    make_level: int = 40
    make_money: int = 500000
    min_count: int = 6
    remove_days: int = 10
    max_owners: int = 5
    max_vices: int = 5
    max_members: int = 0
    mark_vice: bool = False

    @classmethod
    def from_config(cls, config: object) -> "ClanRules":
        def value(name: str, default: int) -> int:
            raw = getattr(config, name, default)
            return int(raw) if raw is not None else default

        return cls(
            make_level=value("clan_make_level", 40),
            make_money=value("clan_make_money", 500000),
            min_count=value("clan_min_count", 6),
            remove_days=value("clan_remove_days", 10),
            max_owners=value("clan_max_owners", 5),
            max_vices=value("clan_max_vices", 5),
            max_members=value("clan_max_members", 0),
            mark_vice=bool(getattr(config, "clan_mark_vice", False)),
        )


class ClanRegistry:
    """Lista de clãs com persistência no formato legado."""

    def __init__(
        self,
        storage: GameStorage,
        rules: ClanRules | None = None,
        clock: Callable[[], int] | None = None,
    ) -> None:
        self.storage = storage
        self.rules = rules or ClanRules()
        self.clock = clock or (lambda: int(time.time()))
        self._lock = threading.RLock()
        self.clans: list[Clan] = []
        self.next_id = 1
        self._load()

    # -- paths -------------------------------------------------------------

    @property
    def clan_dir(self) -> Path:
        return Path(self.storage.data_root) / "Clan"

    @property
    def mark_dir(self) -> Path:
        return self.clan_dir / "Mark"

    @property
    def file_path(self) -> Path:
        return self.clan_dir / "clans.txt"

    @property
    def tmp_path(self) -> Path:
        return self.clan_dir / "clans.tmp"

    @property
    def bak_path(self) -> Path:
        return self.clan_dir / "clans.bak"

    @property
    def removed_log(self) -> Path:
        return self.clan_dir / "removed.log"

    # -- lookups -----------------------------------------------------------

    def find_by_name(self, name: str) -> Clan | None:
        wanted = (name or "").casefold()
        if not wanted:
            return None
        with self._lock:
            for clan in self.clans:
                if clan.name.casefold() == wanted:
                    return clan
        return None

    def find_by_id(self, clan_id: int) -> Clan | None:
        with self._lock:
            for clan in self.clans:
                if clan.clan_id == clan_id:
                    return clan
        return None

    def find_by_mark(self, mark: int) -> Clan | None:
        return self.find_by_id(int(mark) % 1_000_000)

    def find_member(
        self, name: str
    ) -> tuple[Clan, ClanMember] | None:
        wanted = (name or "").casefold()
        if not wanted:
            return None
        with self._lock:
            for clan in self.clans:
                for member in clan.members:
                    if member.name.casefold() == wanted:
                        return clan, member
        return None

    def is_founder(self, clan: Clan, member: ClanMember) -> bool:
        return (
            member.rank == CLAN_RANK_OWNER
            and clan.founder.casefold() == member.name.casefold()
        )

    def mark_number(self, clan: Clan) -> int:
        return (
            CLAN_MARK_BASE
            + (clan.mark_ver % 100) * 1_000_000
            + clan.clan_id
        )

    # -- minimum members rule ---------------------------------------------

    def min_rule_on(self) -> bool:
        return self.rules.min_count > 1 and self.rules.remove_days > 0

    def update_min_state(self, clan: Clan, now: int) -> bool:
        if self.min_rule_on() and len(clan.members) < self.rules.min_count:
            if not clan.below_since:
                clan.below_since = now
                return True
            return False
        if clan.below_since:
            clan.below_since = 0
            return True
        return False

    def seconds_left(self, clan: Clan, now: int) -> int:
        if not clan.below_since:
            return 0x7FFFFFFF
        left = (
            self.rules.remove_days * CLAN_SECONDS_PER_DAY
            - (now - clan.below_since)
        )
        return max(0, left)

    # -- file --------------------------------------------------------------

    def _load(self) -> None:
        with self._lock:
            self.clans = []
            self.next_id = 1
            path = self.file_path
            if not path.is_file() and self.bak_path.is_file():
                path = self.bak_path
            if not path.is_file():
                return
            try:
                lines = path.read_text(
                    encoding=ENCODING, errors="replace"
                ).splitlines()
            except OSError:
                return
            current: Clan | None = None
            for line in lines:
                if not line or line.startswith("//"):
                    continue
                if line.startswith("NEXTID\t"):
                    try:
                        self.next_id = int(line[7:])
                    except ValueError:
                        pass
                elif line.startswith("CLAN\t"):
                    fields = line[5:].split("\t", 5)
                    current = None
                    if len(fields) < 6:
                        continue
                    try:
                        clan = Clan(
                            clan_id=int(fields[0]),
                            mark_ver=int(fields[1]) % 100,
                            register_time=int(fields[2]),
                            money=int(fields[3]),
                            point=int(fields[4]),
                            name=_field(fields[5], CLAN_FIELD_MAX),
                        )
                    except ValueError:
                        continue
                    if (
                        clan.clan_id <= 0
                        or clan.clan_id > CLAN_ID_MAX
                        or self.find_by_name(clan.name)
                    ):
                        continue
                    self.clans.append(clan)
                    current = clan
                    if clan.clan_id >= self.next_id:
                        self.next_id = clan.clan_id + 1
                elif current is not None and line.startswith("NOTE\t"):
                    current.note = _field(line[5:], CLAN_NOTE_MAX)
                elif current is not None and line.startswith("FOUNDER\t"):
                    current.founder = _field(line[8:], CLAN_FIELD_MAX)
                elif current is not None and line.startswith("BELOW\t"):
                    try:
                        current.below_since = int(line[6:])
                    except ValueError:
                        pass
                elif current is not None and line.startswith("MEMBER\t"):
                    fields = line[7:].split("\t", 5)
                    if len(fields) < 6:
                        continue
                    try:
                        member = ClanMember(
                            name=_field(fields[5], CLAN_FIELD_MAX),
                            account=_field(fields[4], CLAN_FIELD_MAX),
                            rank=int(fields[0]),
                            job_code=int(fields[1]),
                            level=int(fields[2]),
                            join_time=int(fields[3]),
                        )
                    except ValueError:
                        continue
                    if member.name and not self.find_member(
                        member.name
                    ):
                        current.members.append(member)
                elif line == "END":
                    if current is not None:
                        self._fix_founder(current)
                        self._fix_note(current)
                    current = None
            if self.next_id < 1:
                self.next_id = 1

    def save(self) -> bool:
        with self._lock:
            now = self.clock()
            for clan in self.clans:
                self.update_min_state(clan, now)
            try:
                self.clan_dir.mkdir(parents=True, exist_ok=True)
                self.mark_dir.mkdir(parents=True, exist_ok=True)
            except OSError:
                return False
            lines = [
                "// In-game clans (ClanInGame.cpp, clan.md). server.exe "
                "rewrites this file: edit it only while the server is stopped.",
                "// MEMBER rank: 2 owner, 1 vice leader, 0 member",
                f"NEXTID\t{self.next_id}",
            ]
            for clan in self.clans:
                lines.append(
                    "CLAN\t%d\t%d\t%d\t%d\t%d\t%s"
                    % (
                        clan.clan_id,
                        clan.mark_ver,
                        clan.register_time,
                        clan.money,
                        clan.point,
                        clan.name,
                    )
                )
                lines.append(f"NOTE\t{clan.note}")
                lines.append(f"FOUNDER\t{clan.founder}")
                if clan.below_since:
                    lines.append(f"BELOW\t{clan.below_since}")
                for member in clan.members:
                    lines.append(
                        "MEMBER\t%d\t%d\t%d\t%d\t%s\t%s"
                        % (
                            member.rank,
                            member.job_code,
                            member.level,
                            member.join_time,
                            member.account,
                            member.name,
                        )
                    )
                lines.append("END")
            try:
                self.tmp_path.write_text(
                    "\r\n".join(lines) + "\r\n",
                    encoding=ENCODING,
                    errors="replace",
                )
                if self.bak_path.exists():
                    self.bak_path.unlink()
                if self.file_path.exists():
                    self.file_path.rename(self.bak_path)
                self.tmp_path.rename(self.file_path)
            except OSError:
                return False
            return True

    # -- marks -------------------------------------------------------------

    def mark_path(self, number: int) -> Path:
        return self.mark_dir / f"{number}.bmp"

    def read_mark(self, number: int) -> bytes | None:
        try:
            return self.mark_path(number).read_bytes()
        except OSError:
            return None

    def write_mark(self, number: int, data: bytes) -> bool:
        if not is_valid_clan_mark_bmp(data):
            return False
        try:
            self.mark_dir.mkdir(parents=True, exist_ok=True)
            self.mark_path(number).write_bytes(data)
        except OSError:
            return False
        return True

    def delete_mark(self, number: int) -> None:
        try:
            self.mark_path(number).unlink()
        except OSError:
            pass

    @staticmethod
    def default_mark(clan: Clan) -> bytes:
        """Escudo 32x32 24-bit com cor derivada do nome (MakeDefaultMark)."""
        value = 2166136261
        for byte in clan.name.encode(ENCODING, "replace"):
            value = ((value ^ byte) * 16777619) & 0xFFFFFFFF
        red = 60 + (value & 0x7F)
        green = 60 + ((value >> 8) & 0x7F)
        blue = 60 + ((value >> 16) & 0x7F)
        data = bytearray(CLAN_MARK_FILE_SIZE)
        struct.pack_into("<2sIHHI", data, 0, b"BM", CLAN_MARK_FILE_SIZE, 0, 0, 54)
        struct.pack_into("<IiiHHIIii", data, 14, 40, 32, 32, 1, 24, 0, 3072, 2835, 2835)
        for y in range(32):
            row = 54 + (31 - y) * 96
            for x in range(32):
                dx = 15 - x if x < 16 else x - 16
                edge = 14 if y < 20 else 14 - ((y - 20) * 14) // 11
                r = g = b = 0
                if 2 <= y <= 30 and dx <= edge:
                    border = y <= 3 or dx >= edge - 1
                    stripe = dx <= 2
                    if border:
                        r, g, b = 230, 200, 90
                    elif stripe:
                        r, g, b = red // 2, green // 2, blue // 2
                    else:
                        r, g, b = red, green, blue
                data[row + x * 3 : row + x * 3 + 3] = bytes((b, g, r))
        return bytes(data)

    # -- membership operations --------------------------------------------

    def create(
        self,
        *,
        actor: str,
        account: str,
        level: int,
        job_code: int,
        clan_name: str,
        note: str = "",
    ) -> int:
        with self._lock:
            if not actor:
                return CLAN_CODE_INVALID
            if self.find_member(actor):
                return CLAN_CODE_ALREADY
            if self.find_by_name(clan_name) or not clan_name_ok(clan_name):
                return CLAN_CODE_NAME
            if level < self.rules.make_level or self.next_id > CLAN_ID_MAX:
                return CLAN_CODE_INVALID
            now = self.clock()
            clan = Clan(
                clan_id=self.next_id,
                name=_field(clan_name, CLAN_FIELD_MAX),
                note=_field(note, CLAN_NOTE_MAX),
                founder=_field(actor, CLAN_FIELD_MAX),
                register_time=now,
            )
            self._fix_note(clan)
            clan.members.append(
                ClanMember(
                    name=_field(actor, CLAN_FIELD_MAX),
                    account=_field(account, CLAN_FIELD_MAX),
                    rank=CLAN_RANK_OWNER,
                    job_code=job_code,
                    level=level,
                    join_time=now,
                )
            )
            self.next_id += 1
            self.clans.append(clan)
            self.write_mark(
                self.mark_number(clan), self.default_mark(clan)
            )
            self.save()
            return CLAN_CODE_OK

    def invite(
        self,
        *,
        actor: str,
        clan_name: str,
        target: str,
        target_account: str = "",
        target_job: int = 0,
        target_level: int = 0,
    ) -> int:
        with self._lock:
            found = self.find_member(actor)
            if not actor or not clan_name or not target:
                return CLAN_CODE_INVALID
            if (
                found is None
                or found[0].name.casefold() != clan_name.casefold()
                or found[1].rank == CLAN_RANK_MEMBER
            ):
                return CLAN_CODE_REFUSED
            clan = found[0]
            if self.find_member(target):
                return CLAN_CODE_REFUSED
            if (
                self.rules.max_members > 0
                and len(clan.members) >= self.rules.max_members
            ):
                return CLAN_CODE_FULL
            clan.members.append(
                ClanMember(
                    name=_field(target, CLAN_FIELD_MAX),
                    account=_field(target_account, CLAN_FIELD_MAX),
                    rank=CLAN_RANK_MEMBER,
                    job_code=target_job,
                    level=target_level,
                    join_time=self.clock(),
                )
            )
            self.save()
            return CLAN_CODE_OK

    def leave(self, actor: str, clan_name: str) -> int:
        with self._lock:
            found = self.find_member(actor)
            if not actor or not clan_name:
                return CLAN_CODE_INVALID
            if (
                found is None
                or found[0].name.casefold() != clan_name.casefold()
            ):
                return CLAN_CODE_REFUSED
            clan, member = found
            if self.is_founder(clan, member):
                return CLAN_CODE_FULL
            self._remove_member(clan, member.name)
            self.save()
            return CLAN_CODE_OK

    def disband(self, actor: str, clan_name: str) -> int:
        with self._lock:
            found = self.find_member(actor)
            if not actor or not clan_name:
                return CLAN_CODE_INVALID
            if (
                found is None
                or found[0].name.casefold() != clan_name.casefold()
                or found[1].rank != CLAN_RANK_OWNER
            ):
                return CLAN_CODE_REFUSED
            clan, member = found
            if not self.is_founder(clan, member):
                self._remove_member(clan, member.name)
                self.save()
                return CLAN_CODE_OK
            self._delete_clan(clan)
            self.save()
            return CLAN_CODE_OK

    def kick(
        self, actor: str, clan_name: str, targets: list[str] | tuple[str, ...]
    ) -> tuple[int, tuple[str, ...], bool]:
        with self._lock:
            found = self.find_member(actor)
            if not actor or not clan_name:
                return CLAN_CODE_INVALID, (), False
            if (
                found is None
                or found[0].name.casefold() != clan_name.casefold()
                or found[1].rank == CLAN_RANK_MEMBER
            ):
                return CLAN_CODE_REFUSED, (), False
            clan, me = found
            founder = self.is_founder(clan, me)
            removed: list[str] = []
            refused = False
            for name in targets:
                pair = self.find_member(name)
                if pair is None or pair[0] is not clan:
                    continue
                target = pair[1]
                if target.name.casefold() == me.name.casefold():
                    refused = True
                    continue
                if (
                    self.is_founder(clan, target)
                    or (
                        target.rank == CLAN_RANK_OWNER
                        and not founder
                    )
                    or (
                        target.rank == CLAN_RANK_VICE
                        and me.rank != CLAN_RANK_OWNER
                    )
                ):
                    refused = True
                    continue
                removed.append(target.name)
                self._remove_member(clan, target.name)
            if removed:
                self.save()
            code = (
                CLAN_CODE_OK
                if removed
                else (
                    CLAN_CODE_FULL if refused else CLAN_CODE_REFUSED
                )
            )
            return code, tuple(removed), refused

    def set_rank(
        self, actor: str, target: str, new_rank: int
    ) -> tuple[int, str]:
        new_rank = min(CLAN_RANK_OWNER, max(CLAN_RANK_MEMBER, new_rank))
        with self._lock:
            found = self.find_member(actor)
            if found is None or found[1].rank != CLAN_RANK_OWNER:
                return 0, "Only clan owners can change ranks."
            clan, me = found
            pair = self.find_member(target)
            if pair is None or pair[0] is not clan:
                return 0, f"{target} is not in clan [{clan.name}]."
            other = pair[1]
            if other.rank == new_rank:
                return 1, ""
            if self.is_founder(clan, other):
                return 0, "The founder's rank cannot be changed."
            if (
                other.rank == CLAN_RANK_OWNER
                and not self.is_founder(clan, me)
            ):
                return (
                    0,
                    "Only the founder can change another owner's rank.",
                )
            if (
                new_rank == CLAN_RANK_OWNER
                and clan.count_rank(CLAN_RANK_OWNER)
                >= self.rules.max_owners
            ):
                return (
                    CLAN_CODE_RANK_FULL,
                    f"Clan [{clan.name}] already has "
                    f"{self.rules.max_owners} owners.",
                )
            if (
                new_rank == CLAN_RANK_VICE
                and clan.count_rank(CLAN_RANK_VICE)
                >= self.rules.max_vices
            ):
                return (
                    CLAN_CODE_RANK_FULL,
                    f"Clan [{clan.name}] already has "
                    f"{self.rules.max_vices} vice leaders.",
                )
            other.rank = new_rank
            self.save()
            return 1, ""

    def add_money(self, clan_id: int, amount: int) -> int | None:
        with self._lock:
            clan = self.find_by_id(clan_id)
            if clan is None:
                return None
            value = clan.money + amount
            if value < 0:
                return None
            clan.money = min(CLAN_MONEY_MAX, value)
            self.save()
            return clan.money

    def add_point(self, clan_id: int, points: int) -> int | None:
        with self._lock:
            clan = self.find_by_id(clan_id)
            if clan is None:
                return None
            clan.point = max(0, clan.point + points)
            self.save()
            return clan.point

    def set_mark(self, actor: str, data: bytes) -> bool:
        with self._lock:
            found = self.find_member(actor)
            if found is None:
                return False
            clan, member = found
            allowed = member.rank == CLAN_RANK_OWNER or (
                member.rank == CLAN_RANK_VICE
                and self.rules.mark_vice
            )
            if not allowed:
                return False
            old = self.mark_number(clan)
            clan.mark_ver = (clan.mark_ver + 1) % 100
            if not self.write_mark(self.mark_number(clan), data):
                clan.mark_ver = (clan.mark_ver + 99) % 100
                return False
            self.delete_mark(old)
            self.save()
            return True

    def remove_expired(self, now: int | None = None) -> tuple[Clan, ...]:
        """Remove clãs abaixo do mínimo por dias demais (tick do servidor)."""
        with self._lock:
            current = self.clock() if now is None else now
            for clan in self.clans:
                self.update_min_state(clan, current)
            expired = [
                clan
                for clan in self.clans
                if clan.below_since
                and self.seconds_left(clan, current) <= 0
            ]
            if not expired:
                return ()
            try:
                self.clan_dir.mkdir(parents=True, exist_ok=True)
                with self.removed_log.open(
                    "a", encoding=ENCODING, errors="replace"
                ) as handle:
                    day = time.strftime(
                        "%Y-%m-%d", time.localtime(current)
                    )
                    for clan in expired:
                        handle.write(
                            f"{day} clan [{clan.name}] id {clan.clan_id} "
                            f"removed: {len(clan.members)} members "
                            f"(minimum {self.rules.min_count}) since "
                            f"{clan.below_since}, founder {clan.founder}\r\n"
                        )
            except OSError:
                pass
            for clan in expired:
                self._delete_clan(clan)
            self.save()
            return tuple(expired)

    # -- internals ---------------------------------------------------------

    def _fix_founder(self, clan: Clan) -> None:
        if clan.founder and clan.member(clan.founder):
            member = clan.member(clan.founder)
            if member is not None and member.rank == CLAN_RANK_OWNER:
                return
        for member in clan.members:
            if member.rank == CLAN_RANK_OWNER:
                clan.founder = member.name
                return
        clan.founder = ""

    @staticmethod
    def _fix_note(clan: Clan) -> None:
        if not clan.note or clan.note.rstrip(".") == KOREAN_DEFAULT_NOTE:
            clan.note = clan.name

    def _remove_member(self, clan: Clan, name: str) -> None:
        wanted = name.casefold()
        clan.members = [
            member
            for member in clan.members
            if member.name.casefold() != wanted
        ]
        self._fix_founder(clan)

    def _delete_clan(self, clan: Clan) -> None:
        if clan in self.clans:
            self.clans.remove(clan)
        self.delete_mark(self.mark_number(clan))


__all__ = [
    "CLAN_CODE_ALREADY",
    "CLAN_CODE_FULL",
    "CLAN_CODE_INVALID",
    "CLAN_CODE_NAME",
    "CLAN_CODE_OK",
    "CLAN_CODE_REFUSED",
    "CLAN_ID_MAX",
    "CLAN_MARK_BASE",
    "CLAN_MEMBER_MAX",
    "CLAN_MONEY_MAX",
    "CLAN_RANK_MEMBER",
    "CLAN_RANK_NAMES",
    "CLAN_RANK_OWNER",
    "CLAN_RANK_VICE",
    "Clan",
    "ClanMember",
    "ClanRegistry",
    "ClanRules",
    "clan_name_ok",
]
