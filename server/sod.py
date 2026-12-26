"""Ledger de SOD (Bellatra e Ardor) compatível com ``DataServer/Sod``.

Porta de ``SodScore.cpp``: totais por personagem/clã, temporada semanal,
dono/ícones, imposto retido e histórico. A persistência usa os mesmos
arquivos de texto do legado (``totals.txt``, ``season.txt``, ``runs.log`` e
``history.txt``).
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from .clan import ClanRegistry
from .storage import GameStorage

SOD_ARENA_NAMES = ("Bellatra", "Ardor")
SOD_ARENA_TOWNS = ("Navisko", "Ricarten")
SOD_ARENA_MAX = 2
SOD_TOP_MAX = 10
SOD_VALUE_MAX = 2_000_000_000
SOD_DEFAULT_TAX = 10
ENCODING = "cp949"

SOD_TOTALS_FILE = "totals.txt"
SOD_SEASON_FILE = "season.txt"
SOD_RUNS_LOG = "runs.log"
SOD_HISTORY_LOG = "history.txt"


def _int(value: str, default: int = 0) -> int:
    try:
        return int(value, 10)
    except (TypeError, ValueError):
        return default


def _clamp_tax(value: int) -> int:
    return max(0, min(100, int(value)))


def _format_clan_name(
    clan_registry: ClanRegistry | None, clan_id: int
) -> str:
    if not clan_id or clan_registry is None:
        return ""
    clan = clan_registry.find_by_id(clan_id)
    return clan.name if clan is not None else ""


@dataclass(frozen=True)
class SodRules:
    rookie: bool = False
    season_day: int = 0
    season_hour: int = 21
    tax_rates: tuple[int, int] = (SOD_DEFAULT_TAX, SOD_DEFAULT_TAX)

    @classmethod
    def from_config(cls, config: object) -> "SodRules":
        day = int(getattr(config, "sod_season_day", 0))
        hour = int(getattr(config, "sod_season_hour", 21))
        if day < 0 or day > 6:
            day = -1
        hour = max(0, min(23, hour))
        return cls(
            rookie=bool(getattr(config, "sod_rookie", False)),
            season_day=day,
            season_hour=hour,
        )

    @property
    def seasons_on(self) -> bool:
        return 0 <= self.season_day <= 6


@dataclass
class SodPlayerStat:
    runs: int = 0
    points: int = 0
    best: int = 0
    kills: int = 0
    prize: int = 0
    wins: int = 0
    clan_id: int = 0
    last_run: int = 0


@dataclass
class SodClanStat:
    runs: int = 0
    points: int = 0
    best: int = 0


@dataclass
class SodRunRow:
    name: str
    clan_id: int
    level: int
    score: int
    kills: int
    round_no: int
    knocked_out: int
    prize: int
    tax: int
    team: int = 1
    fee: int = 0


@dataclass(frozen=True)
class SodRunSummary:
    arena: int
    run_code: int
    total_users: int
    recorded: int
    best_name: str
    best_score: int
    best_clan_id: int
    best_clan_points: int


@dataclass(frozen=True)
class SodSeasonEvent:
    arena: int
    season: int
    owners: tuple[int, int, int]
    owner_points: tuple[int, int, int]
    top_player: str
    top_points: int
    tax_paid: int
    pot_paid: int


@dataclass
class SodArenaState:
    arena: int
    tax_rate: int = SOD_DEFAULT_TAX
    players: dict[str, SodPlayerStat] = field(default_factory=dict)
    clans: dict[int, SodClanStat] = field(default_factory=dict)
    season_players: dict[str, SodPlayerStat] = field(default_factory=dict)
    season_clans: dict[int, SodClanStat] = field(default_factory=dict)
    season_no: int = 1
    season_start: int = 0
    owner: list[int] = field(default_factory=lambda: [0, 0, 0])
    owner_since: int = 0
    season_tax: int = 0
    pot: int = 0
    next_close: int = 0
    run_code: int = 0
    run: list[SodRunRow] = field(default_factory=list)
    entry_was_open: bool = False


class SodLedger:
    """Ledger das duas arenas de SOD, persistido em ``DataServer/Sod``."""

    def __init__(
        self,
        storage: GameStorage,
        *,
        rules: SodRules | None = None,
        clock: Callable[[], int] | None = None,
        server_dir: str | Path | None = None,
    ) -> None:
        self.storage = storage
        self.rules = rules or SodRules()
        self.clock = clock or (lambda: int(time.time()))
        self.server_dir = (
            Path(server_dir)
            if server_dir is not None
            else Path(storage.data_root).parent
        )
        self._lock = threading.RLock()
        self.tax_rates = self._load_tax_rates()
        self._states = [
            self._load_arena(0, self.tax_rates[0]),
            self._load_arena(1, self.tax_rates[1]),
        ]

    # -- paths -------------------------------------------------------------

    @property
    def root(self) -> Path:
        return Path(self.storage.data_root) / "Sod"

    def arena_dir(self, arena: int) -> Path:
        return self.root / SOD_ARENA_NAMES[arena]

    def _path(self, arena: int, filename: str) -> Path:
        return self.arena_dir(arena) / filename

    def _backup_path(self, arena: int, filename: str) -> Path:
        path = self._path(arena, filename)
        return path.with_suffix(".bak")

    # -- configuration -----------------------------------------------------

    def _load_tax_rates(self) -> tuple[int, int]:
        defaults = self.rules.tax_rates
        paths = (
            (self.server_dir / "Bellatra" / "bellatra.ini", "*BELATRA_TAX"),
            (self.server_dir / "Bellatra" / "ardor.ini", "*ARDOR_TAX"),
        )
        rates: list[int] = []
        for index, (path, key) in enumerate(paths):
            fallback = _clamp_tax(defaults[index])
            rates.append(self._read_ini_int(path, key, fallback))
        return rates[0], rates[1]

    @staticmethod
    def _read_ini_int(path: Path, key: str, default: int) -> int:
        try:
            text = path.read_text(encoding=ENCODING, errors="replace")
        except OSError:
            return default
        wanted = key.upper()
        for raw in text.splitlines():
            line = raw.strip()
            if not line or line.startswith("//"):
                continue
            parts = line.replace("\t", " ").split()
            if parts and parts[0].upper() == wanted and len(parts) > 1:
                try:
                    return _clamp_tax(int(parts[1], 10))
                except ValueError:
                    continue
        return default

    # -- loading and saving ------------------------------------------------

    @staticmethod
    def _read_text(path: Path) -> str | None:
        try:
            return path.read_text(encoding=ENCODING, errors="replace")
        except OSError:
            return None

    def _open_text(self, arena: int, filename: str) -> str | None:
        text = self._read_text(self._path(arena, filename))
        if text is None:
            text = self._read_text(self._backup_path(arena, filename))
        return text

    def _load_arena(self, arena: int, tax_rate: int) -> SodArenaState:
        state = SodArenaState(arena=arena, tax_rate=tax_rate)
        self._load_file(state, SOD_TOTALS_FILE, season=False)
        self._load_file(state, SOD_SEASON_FILE, season=True)
        if not state.season_start:
            state.season_start = int(self.clock())
        state.next_close = self._next_close(state.season_start)
        return state

    def _load_file(
        self, state: SodArenaState, filename: str, *, season: bool
    ) -> None:
        text = self._open_text(state.arena, filename)
        if text is None:
            return
        for raw in text.splitlines():
            line = raw.rstrip("\r\n")
            if not line or line.startswith("//"):
                continue
            if line.startswith("P\t"):
                fields = line[2:].split("\t", 8)
                if len(fields) < 9 or not fields[8]:
                    continue
                name = fields[8]
                stat = SodPlayerStat(
                    runs=_int(fields[0]),
                    points=_int(fields[1]),
                    best=_int(fields[2]),
                    kills=_int(fields[3]),
                    prize=_int(fields[4]),
                    wins=_int(fields[5]),
                    clan_id=_int(fields[6]),
                    last_run=_int(fields[7]),
                )
                target = (
                    state.season_players if season else state.players
                )
                target[name] = stat
            elif line.startswith("C\t"):
                fields = line[2:].split("\t", 3)
                if len(fields) < 3:
                    continue
                clan_id = _int(fields[0])
                if clan_id <= 0:
                    continue
                stat = SodClanStat(
                    runs=_int(fields[1]),
                    points=_int(fields[2]),
                    best=_int(fields[3]) if len(fields) > 3 else 0,
                )
                target = state.season_clans if season else state.clans
                target[clan_id] = stat
            elif season and line.startswith("SEASON\t"):
                fields = line[7:].split("\t")
                if fields:
                    state.season_no = max(1, _int(fields[0], 1))
                if len(fields) > 1:
                    state.season_start = _int(fields[1])
            elif season and line.startswith("OWNER\t"):
                fields = line[6:].split("\t")
                for index in range(3):
                    if index < len(fields):
                        state.owner[index] = _int(fields[index])
                if len(fields) > 3:
                    state.owner_since = _int(fields[3])
            elif season and line.startswith("TAX\t"):
                fields = line[4:].split("\t")
                if fields:
                    state.season_tax = _int(fields[0])
                if len(fields) > 1:
                    state.pot = _int(fields[1])

    @staticmethod
    def _put_stat(name: str, stat: SodPlayerStat) -> str:
        return (
            f"P\t{stat.runs}\t{stat.points}\t{stat.best}\t"
            f"{stat.kills}\t{stat.prize}\t{stat.wins}\t"
            f"{stat.clan_id}\t{stat.last_run}\t{name}\r\n"
        )

    def _commit(self, arena: int, filename: str, content: str) -> bool:
        directory = self.arena_dir(arena)
        target = self._path(arena, filename)
        tmp = self._path(arena, filename + ".tmp")
        backup = self._backup_path(arena, filename)
        try:
            directory.mkdir(parents=True, exist_ok=True)
            tmp.write_text(content, encoding=ENCODING, errors="replace")
            if backup.exists():
                backup.unlink()
            if target.exists():
                target.rename(backup)
            tmp.rename(target)
        except OSError:
            return False
        return True

    def _save_totals(self, state: SodArenaState) -> bool:
        lines = [
            f"// {SOD_ARENA_NAMES[state.arena]} all-time SOD totals "
            "(SodScore.cpp). server.exe rewrites this file: edit it only "
            "while the server is stopped.\r\n",
            "// P runs points best kills prize wins clanid lastrun name / "
            "C clanid runs points bestrun\r\n",
        ]
        for name in sorted(state.players):
            lines.append(self._put_stat(name, state.players[name]))
        for clan_id in sorted(state.clans):
            stat = state.clans[clan_id]
            lines.append(
                f"C\t{clan_id}\t{stat.runs}\t{stat.points}\t"
                f"{stat.best}\r\n"
            )
        return self._commit(state.arena, SOD_TOTALS_FILE, "".join(lines))

    def _save_season(self, state: SodArenaState) -> bool:
        lines = [
            f"// {SOD_ARENA_NAMES[state.arena]} SOD season "
            "(SodScore.cpp). server.exe rewrites this file: edit it only "
            "while the server is stopped.\r\n",
            "// OWNER: the clan ids of the last season's 1st (owns the "
            "arena, gets the tax), 2nd, 3rd\r\n",
            f"SEASON\t{state.season_no}\t{state.season_start}\r\n",
            f"OWNER\t{state.owner[0]}\t{state.owner[1]}\t"
            f"{state.owner[2]}\t{state.owner_since}\r\n",
            f"TAX\t{state.season_tax}\t{state.pot}\r\n",
        ]
        for name in sorted(state.season_players):
            lines.append(
                self._put_stat(name, state.season_players[name])
            )
        for clan_id in sorted(state.season_clans):
            stat = state.season_clans[clan_id]
            lines.append(
                f"C\t{clan_id}\t{stat.runs}\t{stat.points}\t"
                f"{stat.best}\r\n"
            )
        return self._commit(state.arena, SOD_SEASON_FILE, "".join(lines))

    def _append(
        self,
        arena: int,
        filename: str,
        message: str,
        now: int | None = None,
    ) -> None:
        try:
            directory = self.arena_dir(arena)
            directory.mkdir(parents=True, exist_ok=True)
            stamp = time.strftime(
                "%Y-%m-%d %H:%M:%S",
                time.localtime(self.clock() if now is None else now),
            )
            with self._path(arena, filename).open(
                "a", encoding=ENCODING, errors="replace"
            ) as handle:
                handle.write(f"{stamp}\t{message}\r\n")
        except OSError:
            pass

    # -- seasons -----------------------------------------------------------

    def _next_close(self, from_time: int) -> int:
        if not self.rules.seasons_on:
            return 0
        tm = time.localtime(from_time)
        delta = (self.rules.season_day - tm.tm_wday) % 7
        hour = self.rules.season_hour
        close = int(
            time.mktime(
                (
                    tm.tm_year,
                    tm.tm_mon,
                    tm.tm_mday + delta,
                    hour,
                    0,
                    0,
                    0,
                    0,
                    -1,
                )
            )
        )
        if close <= from_time:
            close = int(
                time.mktime(
                    (
                        tm.tm_year,
                        tm.tm_mon,
                        tm.tm_mday + delta + 7,
                        hour,
                        0,
                        0,
                        0,
                        0,
                        -1,
                    )
                )
            )
        return close

    def _state(self, arena: int) -> SodArenaState | None:
        if 0 <= arena < SOD_ARENA_MAX:
            return self._states[arena]
        return None

    def tick(
        self,
        arena: int,
        entry_open: bool = False,
        *,
        now: int | None = None,
        clan_registry: ClanRegistry | None = None,
    ) -> SodSeasonEvent | None:
        with self._lock:
            state = self._state(arena)
            if state is None:
                return None
            state.entry_was_open = bool(entry_open)
            current = int(self.clock() if now is None else now)
            if state.next_close and current >= state.next_close:
                return self.close_season(
                    arena, clan_registry, now=current
                )
            return None

    def close_season(
        self,
        arena: int,
        clan_registry: ClanRegistry | None = None,
        *,
        now: int | None = None,
    ) -> SodSeasonEvent | None:
        with self._lock:
            state = self._state(arena)
            if state is None:
                return None
            current = int(self.clock() if now is None else now)
            ranked = self._ranked_clans(
                state.season_clans, clan_registry
            )
            top_player = self._ranked_players(state.season_players)
            old_season = state.season_no
            owners = [0, 0, 0]
            owner_points = [0, 0, 0]
            for index in range(3):
                if index < len(ranked):
                    owners[index], owner_points[index] = ranked[index]
            state.owner = owners
            state.owner_since = current
            best_name = top_player[0][0] if top_player else ""
            best_points = top_player[0][1] if top_player else 0
            history = (
                f"season {old_season}\t"
                f"1st {owners[0]} "
                f"{_format_clan_name(clan_registry, owners[0])} "
                f"({owner_points[0]})\t"
                f"2nd {owners[1]} "
                f"{_format_clan_name(clan_registry, owners[1])} "
                f"({owner_points[1]})\t"
                f"3rd {owners[2]} "
                f"{_format_clan_name(clan_registry, owners[2])} "
                f"({owner_points[2]})\t"
                f"best player {best_name} ({best_points})\t"
                f"tax paid {state.season_tax}"
            )
            self._append(
                arena, SOD_HISTORY_LOG, history, now=current
            )
            pot_paid = 0
            if owners[0] and state.pot > 0 and clan_registry is not None:
                pot = min(state.pot, SOD_VALUE_MAX)
                left = clan_registry.add_money(owners[0], pot)
                if left is not None:
                    pot_paid = pot
                    state.pot = 0
            event = SodSeasonEvent(
                arena=arena,
                season=old_season,
                owners=(owners[0], owners[1], owners[2]),
                owner_points=(
                    owner_points[0],
                    owner_points[1],
                    owner_points[2],
                ),
                top_player=best_name,
                top_points=best_points,
                tax_paid=state.season_tax,
                pot_paid=pot_paid,
            )
            state.season_no = old_season + 1
            state.season_start = current
            state.next_close = self._next_close(current)
            state.season_players.clear()
            state.season_clans.clear()
            state.season_tax = 0
            self._save_season(state)
            return event

    # -- clan queries ------------------------------------------------------

    def owner_clan(
        self,
        arena: int,
        place: int = 0,
        clan_registry: ClanRegistry | None = None,
    ) -> int:
        if not 0 <= place <= 2:
            return 0
        with self._lock:
            state = self._state(arena)
            if state is None:
                return 0
            clan_id = state.owner[place]
            if clan_id <= 0:
                return 0
            if (
                clan_registry is not None
                and clan_registry.find_by_id(clan_id) is None
            ):
                return 0
            return clan_id

    def clan_flag(
        self,
        clan_id: int,
        clan_registry: ClanRegistry | None = None,
    ) -> int:
        if clan_id <= 0:
            return 0
        with self._lock:
            flag = 0
            for arena in range(SOD_ARENA_MAX):
                if arena == 1 and not self.rules.rookie:
                    continue
                state = self._states[arena]
                for place in range(3):
                    if state.owner[place] == clan_id:
                        if (
                            clan_registry is not None
                            and clan_registry.find_by_id(clan_id) is None
                        ):
                            break
                        flag |= (place + 1) << (4 * arena)
                        break
            return flag

    def tax_rate(self, arena: int) -> int:
        with self._lock:
            state = self._state(arena)
            return state.tax_rate if state is not None else 0

    def season_tax(self, arena: int) -> int:
        with self._lock:
            state = self._state(arena)
            if state is None:
                return 0
            return min(SOD_VALUE_MAX, max(0, state.season_tax))

    @staticmethod
    def _ranked_clans(
        clans: dict[int, SodClanStat],
        clan_registry: ClanRegistry | None,
    ) -> list[tuple[int, int]]:
        ranked: list[tuple[int, int]] = []
        for clan_id in sorted(clans):
            points = clans[clan_id].points
            if points <= 0:
                continue
            if (
                clan_registry is not None
                and clan_registry.find_by_id(clan_id) is None
            ):
                continue
            ranked.append((clan_id, points))
        ranked.sort(key=lambda item: (-item[1], item[0]))
        return ranked

    @staticmethod
    def _ranked_players(
        players: dict[str, SodPlayerStat], *, by_best: bool = False
    ) -> list[tuple[str, int]]:
        ranked = [
            (name, stat.best if by_best else stat.points)
            for name, stat in players.items()
            if (stat.best if by_best else stat.points) > 0
        ]
        ranked.sort(key=lambda item: (-item[1], item[0]))
        return ranked

    def season_clans(
        self,
        arena: int,
        limit: int = SOD_TOP_MAX,
        clan_registry: ClanRegistry | None = None,
    ) -> tuple[tuple[int, int], ...]:
        if limit <= 0:
            return ()
        with self._lock:
            state = self._state(arena)
            if state is None:
                return ()
            ranked = self._ranked_clans(
                state.season_clans, clan_registry
            )
            return tuple(
                (clan_id, min(SOD_VALUE_MAX, points))
                for clan_id, points in ranked[:limit]
            )

    # -- runs --------------------------------------------------------------

    def player_result(
        self,
        arena: int,
        run_code: int,
        name: str,
        *,
        level: int,
        score: int,
        kills: int,
        round_no: int,
        knocked_out: int,
        prize: int,
        tax: int,
        team: int = 1,
        fee: int = 0,
        clan_registry: ClanRegistry | None = None,
        now: int | None = None,
    ) -> SodRunRow | None:
        if not name:
            return None
        with self._lock:
            state = self._state(arena)
            if state is None:
                return None
            current = int(self.clock() if now is None else now)
            if state.run_code != run_code:
                state.run.clear()
                state.run_code = run_code
            if any(row.name == name for row in state.run):
                return None
            score = max(0, int(score))
            clan_id = 0
            if clan_registry is not None:
                found = clan_registry.find_member(name)
                if found is not None:
                    clan_id = found[0].clan_id
            row_tax = max(0, int(tax))
            row = SodRunRow(
                name=name,
                clan_id=clan_id,
                level=int(level),
                score=score,
                kills=int(kills),
                round_no=int(round_no),
                knocked_out=int(knocked_out),
                prize=int(prize),
                tax=row_tax,
                team=int(team),
                fee=int(fee),
            )
            state.run.append(row)
            owner = self.owner_clan(arena, 0, clan_registry)
            tax_to = "none"
            if row_tax > 0:
                paid = False
                if owner and clan_registry is not None:
                    left = clan_registry.add_money(owner, row_tax)
                    if left is not None:
                        state.season_tax += row_tax
                        tax_to = "owner"
                        paid = True
                if not paid:
                    state.pot += row_tax
                    tax_to = "pot"
            counts = knocked_out >= 0
            for target in (state.players, state.season_players):
                stat = target.setdefault(name, SodPlayerStat())
                stat.runs += 1
                stat.kills += row.kills
                stat.prize += row.prize
                stat.clan_id = clan_id
                stat.last_run = current
                if counts:
                    stat.points += score
                    if score > stat.best:
                        stat.best = score
            status = (
                "finished"
                if knocked_out == 0
                else "out"
                if knocked_out < 0
                else "knocked out"
            )
            message = (
                f"run {run_code & 0xFFFFFFFF:08X}\t{name}\t{status}\t"
                f"lv {row.level}\tteam {row.team}\tclan {row.clan_id}\t"
                f"score {row.score}\tkills {row.kills}\t"
                f"round {row.round_no}\tprize {row.prize}\t"
                f"tax {row.tax} ({tax_to})\tfee {row.fee}"
            )
            self._append(arena, SOD_RUNS_LOG, message, now=current)
            return row

    def run_end(
        self,
        arena: int,
        run_code: int,
        total_users: int,
        *,
        clan_registry: ClanRegistry | None = None,
        now: int | None = None,
    ) -> SodRunSummary | None:
        with self._lock:
            state = self._state(arena)
            if state is None:
                return None
            current = int(self.clock() if now is None else now)
            if state.run_code != run_code or not state.run:
                self._append(
                    arena,
                    SOD_RUNS_LOG,
                    f"run {run_code & 0xFFFFFFFF:08X}\tEND\t"
                    f"{int(total_users)} entered, nobody finished",
                    now=current,
                )
                return None
            clan_run: dict[int, int] = {}
            best_index = -1
            for index, row in enumerate(state.run):
                if row.knocked_out < 0:
                    continue
                if row.clan_id:
                    clan_run[row.clan_id] = (
                        clan_run.get(row.clan_id, 0) + row.score
                    )
                if best_index < 0 or row.score > state.run[best_index].score:
                    best_index = index
            top_clan = 0
            top_points = 0
            for clan_id in sorted(clan_run):
                points = clan_run[clan_id]
                for target in (state.clans, state.season_clans):
                    stat = target.setdefault(clan_id, SodClanStat())
                    stat.runs += 1
                    stat.points += points
                    if points > stat.best:
                        stat.best = points
                if clan_registry is not None:
                    clan_registry.add_point(clan_id, points)
                if points > top_points:
                    top_clan = clan_id
                    top_points = points
            best_name = ""
            best_score = 0
            if best_index >= 0:
                best = state.run[best_index]
                best_name = best.name
                best_score = best.score
                if best.score > 0:
                    for target in (
                        state.players,
                        state.season_players,
                    ):
                        stat = target.get(best.name)
                        if stat is not None:
                            stat.wins += 1
            self._append(
                arena,
                SOD_RUNS_LOG,
                f"run {run_code & 0xFFFFFFFF:08X}\tEND\t"
                f"{int(total_users)} entered, {len(state.run)} on record, "
                f"best {best_name or '-'} {best_score}, "
                f"best clan {top_clan} {top_points}",
                now=current,
            )
            self._save_totals(state)
            self._save_season(state)
            summary = SodRunSummary(
                arena=arena,
                run_code=run_code,
                total_users=int(total_users),
                recorded=len(state.run),
                best_name=best_name,
                best_score=best_score,
                best_clan_id=top_clan,
                best_clan_points=top_points,
            )
            state.run.clear()
            return summary


__all__ = [
    "SOD_ARENA_MAX",
    "SOD_ARENA_NAMES",
    "SOD_ARENA_TOWNS",
    "SOD_DEFAULT_TAX",
    "SOD_HISTORY_LOG",
    "SOD_RUNS_LOG",
    "SOD_SEASON_FILE",
    "SOD_TOTALS_FILE",
    "SOD_TOP_MAX",
    "SOD_VALUE_MAX",
    "SodArenaState",
    "SodClanStat",
    "SodLedger",
    "SodPlayerStat",
    "SodRules",
    "SodRunRow",
    "SodRunSummary",
    "SodSeasonEvent",
]
