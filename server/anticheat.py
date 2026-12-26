"""Limites consultivos de anticheat e auditoria de movimento.

Nunca pune: registra advertências em log e, quando suspeitas, em JSONL. O modo
``shadow`` opcional leva o jogador a uma sala de educação não punitiva, com
duração limitada e tudo auditado.
"""

from __future__ import annotations

import json
import logging
import math
import secrets
import threading
import time
import uuid
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

LOG = logging.getLogger("priston.anticheat")

SERIAL_MASK = 0x20000000


def _int_field(
    data: dict[str, Any], key: str, default: int, *, minimum: int = 0
) -> int:
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{key} must be an integer")
    if value < minimum:
        raise ValueError(f"{key} must be >= {minimum}")
    return value


def _number_field(
    data: dict[str, Any], key: str, default: float, *, minimum: float = 0
) -> float:
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"{key} must be a number")
    if value < minimum:
        raise ValueError(f"{key} must be >= {minimum}")
    return float(value)


@dataclass(frozen=True)
class AnticheatConfig:
    window_seconds: int = 3600
    max_drops_per_window: int = 60
    per_level_bonus: int = 2
    max_value_per_window: int = 5_000_000
    max_same_item_per_window: int = 20
    max_same_mob_per_window: int = 30
    min_interval_seconds: float = 0.05
    max_value_per_level: int = 100_000
    max_shop_purchases_per_window: int = 200
    max_trade_items_per_window: int = 100
    max_trade_value_per_window: int = 20_000_000
    max_warehouse_operations_per_window: int = 200
    max_player_speed: int = 4096
    player_speed_per_level: int = 32
    max_teleport_distance: int = 32768
    min_position_interval: float = 0.01
    max_attacks_per_second: int = 20
    max_packets_per_second: int = 300
    rate_warning_interval: float = 5.0
    enforcement: str = "log"
    shadow_warning_threshold: int = 8
    shadow_seconds: int = 120

    @property
    def shadow_enabled(self) -> bool:
        return self.enforcement == "shadow"

    def to_dict(self) -> dict[str, object]:
        return {
            "window_seconds": self.window_seconds,
            "max_drops_per_window": self.max_drops_per_window,
            "per_level_bonus": self.per_level_bonus,
            "max_value_per_window": self.max_value_per_window,
            "max_same_item_per_window": self.max_same_item_per_window,
            "max_same_mob_per_window": self.max_same_mob_per_window,
            "min_interval_seconds": self.min_interval_seconds,
            "max_value_per_level": self.max_value_per_level,
            "max_shop_purchases_per_window": (
                self.max_shop_purchases_per_window
            ),
            "max_trade_items_per_window": self.max_trade_items_per_window,
            "max_trade_value_per_window": self.max_trade_value_per_window,
            "max_warehouse_operations_per_window": (
                self.max_warehouse_operations_per_window
            ),
            "max_player_speed": self.max_player_speed,
            "player_speed_per_level": self.player_speed_per_level,
            "max_teleport_distance": self.max_teleport_distance,
            "min_position_interval": self.min_position_interval,
            "max_attacks_per_second": self.max_attacks_per_second,
            "max_packets_per_second": self.max_packets_per_second,
            "rate_warning_interval": self.rate_warning_interval,
            "enforcement": self.enforcement,
            "shadow_warning_threshold": self.shadow_warning_threshold,
            "shadow_seconds": self.shadow_seconds,
        }

    @classmethod
    def from_dict(cls, data: object) -> AnticheatConfig:
        if not isinstance(data, dict):
            raise ValueError("anticheat config must be an object")
        enforcement = data.get("enforcement", "log")
        if enforcement not in ("log", "shadow"):
            raise ValueError(
                "enforcement must be 'log' or 'shadow'"
            )
        return cls(
            enforcement=enforcement,
            window_seconds=_int_field(
                data, "window_seconds", 3600, minimum=1
            ),
            max_drops_per_window=_int_field(
                data, "max_drops_per_window", 60
            ),
            per_level_bonus=_int_field(data, "per_level_bonus", 2),
            max_value_per_window=_int_field(
                data, "max_value_per_window", 5_000_000
            ),
            max_same_item_per_window=_int_field(
                data, "max_same_item_per_window", 20
            ),
            max_same_mob_per_window=_int_field(
                data, "max_same_mob_per_window", 30
            ),
            min_interval_seconds=_number_field(
                data, "min_interval_seconds", 0.05
            ),
            max_value_per_level=_int_field(
                data, "max_value_per_level", 100_000
            ),
            max_shop_purchases_per_window=_int_field(
                data, "max_shop_purchases_per_window", 200
            ),
            max_trade_items_per_window=_int_field(
                data, "max_trade_items_per_window", 100
            ),
            max_trade_value_per_window=_int_field(
                data, "max_trade_value_per_window", 20_000_000
            ),
            max_warehouse_operations_per_window=_int_field(
                data, "max_warehouse_operations_per_window", 200
            ),
            max_player_speed=_int_field(
                data, "max_player_speed", 4096, minimum=1
            ),
            player_speed_per_level=_int_field(
                data, "player_speed_per_level", 32
            ),
            max_teleport_distance=_int_field(
                data, "max_teleport_distance", 32768, minimum=1
            ),
            min_position_interval=_number_field(
                data, "min_position_interval", 0.01
            ),
            max_attacks_per_second=_int_field(
                data, "max_attacks_per_second", 20, minimum=1
            ),
            max_packets_per_second=_int_field(
                data, "max_packets_per_second", 300, minimum=1
            ),
            rate_warning_interval=_number_field(
                data, "rate_warning_interval", 5.0
            ),
            shadow_warning_threshold=_int_field(
                data, "shadow_warning_threshold", 8, minimum=1
            ),
            shadow_seconds=_int_field(
                data, "shadow_seconds", 120, minimum=1
            ),
        )


def load_anticheat_config(path: str | Path) -> AnticheatConfig:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return AnticheatConfig.from_dict(data)


class RateTracker:
    def __init__(self, limit: int, window: float = 1.0) -> None:
        if limit <= 0:
            raise ValueError("rate limit must be positive")
        if window <= 0:
            raise ValueError("rate window must be positive")
        self.limit = limit
        self.window = window
        self._times: deque[float] = deque(maxlen=limit + 1)

    def hit(self, now: float) -> tuple[bool, int]:
        self._times.append(now)
        cutoff = now - self.window
        while self._times and self._times[0] < cutoff:
            self._times.popleft()
        count = len(self._times)
        return count > self.limit, count


@dataclass(frozen=True)
class ShadowEntry:
    """Estadia na sala de educação (shadow), sem punição real."""

    serial: int
    started: float
    until: float
    warnings: int

    def remaining(self, now: float) -> float:
        return max(0.0, self.until - now)


class ShadowTracker:
    """Decide quando um jogador entra na sala de educação.

    Conta advertências dentro de uma janela e, ao atingir o limiar, abre uma
    estadia de duração fixa. As advertências são zeradas na entrada, então uma
    nova estadia exige outro ciclo completo. Nunca bane nem apaga dados.
    """

    def __init__(
        self,
        *,
        threshold: int = 8,
        duration: float = 120.0,
        window: float = 3600.0,
    ) -> None:
        if threshold <= 0:
            raise ValueError("shadow threshold must be positive")
        if duration <= 0:
            raise ValueError("shadow duration must be positive")
        if window <= 0:
            raise ValueError("shadow window must be positive")
        self.threshold = threshold
        self.duration = duration
        self.window = window
        self._lock = threading.Lock()
        self._warnings: dict[int, deque[float]] = {}
        self._entries: dict[int, ShadowEntry] = {}

    def record(self, serial: int, now: float) -> ShadowEntry | None:
        if serial <= 0:
            return None
        with self._lock:
            entry = self._entries.get(serial)
            if entry is not None:
                if now < entry.until:
                    return None
                del self._entries[serial]
            warnings = self._warnings.setdefault(serial, deque())
            warnings.append(now)
            cutoff = now - self.window
            while warnings and warnings[0] < cutoff:
                warnings.popleft()
            if len(warnings) < self.threshold:
                return None
            entry = ShadowEntry(
                serial=serial,
                started=now,
                until=now + self.duration,
                warnings=len(warnings),
            )
            self._entries[serial] = entry
            warnings.clear()
            return entry

    def entry(self, serial: int, now: float) -> ShadowEntry | None:
        with self._lock:
            entry = self._entries.get(serial)
            if entry is None:
                return None
            if now >= entry.until:
                del self._entries[serial]
                return None
            return entry

    def active(self, serial: int, now: float) -> bool:
        return self.entry(serial, now) is not None

    def release(self, serial: int) -> None:
        with self._lock:
            self._entries.pop(serial, None)
            self._warnings.pop(serial, None)


RATE_SERIAL_MASK = 0x10000000


@dataclass(frozen=True)
class RateRecord:
    serial: int
    audit_id: str
    account: str
    character: str
    kind: str
    count: int
    limit: int
    timestamp: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "serial": self.serial,
            "audit_id": self.audit_id,
            "account": self.account,
            "character": self.character,
            "kind": self.kind,
            "count": self.count,
            "limit": self.limit,
            "timestamp": self.timestamp,
        }

    @classmethod
    def from_dict(cls, data: object) -> RateRecord:
        if not isinstance(data, dict):
            raise ValueError("rate record must be an object")
        return cls(
            serial=_int_field(data, "serial", 0, minimum=1),
            audit_id=str(data.get("audit_id", "")),
            account=str(data.get("account", "")),
            character=str(data.get("character", "")),
            kind=str(data.get("kind", "")),
            count=_int_field(data, "count", 0),
            limit=_int_field(data, "limit", 0),
            timestamp=float(data.get("timestamp", 0)),
        )


class RateAuditLog:
    def __init__(
        self,
        path: str | Path | None = None,
        *,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.path = Path(path) if path is not None else None
        self._clock = clock
        self._lock = threading.Lock()
        self._serials: set[int] = set()
        self._loaded = False

    def _load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        if self.path is None or not self.path.is_file():
            return
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError as error:
            LOG.warning("cannot read rate audit %s: %s", self.path, error)
            return
        for line in lines:
            if not line.strip():
                continue
            try:
                record = RateRecord.from_dict(json.loads(line))
            except (ValueError, json.JSONDecodeError):
                continue
            self._serials.add(record.serial)

    def new_serial(self) -> int:
        with self._lock:
            self._load()
            while True:
                serial = (
                    secrets.randbits(30) | RATE_SERIAL_MASK
                ) & 0xFFFFFFFF
                if serial not in self._serials:
                    self._serials.add(serial)
                    return serial

    def record(
        self,
        *,
        kind: str,
        account: str,
        character: str,
        count: int,
        limit: int,
    ) -> RateRecord:
        record = RateRecord(
            serial=self.new_serial(),
            audit_id=uuid.uuid4().hex,
            account=account,
            character=character,
            kind=kind,
            count=count,
            limit=limit,
            timestamp=self._clock(),
        )
        if self.path is not None:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                with self.path.open("a", encoding="utf-8") as file:
                    file.write(
                        json.dumps(record.to_dict(), ensure_ascii=False)
                        + "\n"
                    )
            except OSError as error:
                LOG.warning(
                    "cannot write rate audit %s: %s", self.path, error
                )
        return record


@dataclass(frozen=True)
class MovementRecord:
    serial: int
    audit_id: str
    account: str
    character: str
    level: int
    area: int
    start: tuple[int, int, int]
    end: tuple[int, int, int]
    distance: float
    elapsed: float
    speed: float
    timestamp: float
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "serial": self.serial,
            "audit_id": self.audit_id,
            "account": self.account,
            "character": self.character,
            "level": self.level,
            "area": self.area,
            "start": list(self.start),
            "end": list(self.end),
            "distance": round(self.distance, 3),
            "elapsed": round(self.elapsed, 6),
            "speed": round(self.speed, 3),
            "timestamp": self.timestamp,
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, data: object) -> MovementRecord:
        if not isinstance(data, dict):
            raise ValueError("movement record must be an object")

        def point(key: str) -> tuple[int, int, int]:
            value = data.get(key)
            if (
                not isinstance(value, (list, tuple))
                or len(value) != 3
                or any(
                    isinstance(entry, bool) or not isinstance(entry, int)
                    for entry in value
                )
            ):
                raise ValueError(f"{key} must be three integers")
            return (value[0], value[1], value[2])

        warnings = data.get("warnings", [])
        if not isinstance(warnings, (list, tuple)) or any(
            not isinstance(value, str) for value in warnings
        ):
            raise ValueError("movement warnings must be strings")
        return cls(
            serial=_int_field(data, "serial", 0, minimum=1),
            audit_id=str(data.get("audit_id", "")),
            account=str(data.get("account", "")),
            character=str(data.get("character", "")),
            level=_int_field(data, "level", 0),
            area=int(data.get("area", 0)),
            start=point("start"),
            end=point("end"),
            distance=float(data.get("distance", 0)),
            elapsed=float(data.get("elapsed", 0)),
            speed=float(data.get("speed", 0)),
            timestamp=float(data.get("timestamp", 0)),
            warnings=tuple(warnings),
        )


class MovementLedger:
    def __init__(
        self,
        path: str | Path | None = None,
        *,
        config: AnticheatConfig | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.path = Path(path) if path is not None else None
        self.config = config or AnticheatConfig()
        self._clock = clock
        self._lock = threading.Lock()
        self._serials: set[int] = set()
        self._loaded = False

    def _load(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        if self.path is None or not self.path.is_file():
            return
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError as error:
            LOG.warning("cannot read movement audit %s: %s", self.path, error)
            return
        for line in lines:
            if not line.strip():
                continue
            try:
                record = MovementRecord.from_dict(json.loads(line))
            except (ValueError, json.JSONDecodeError):
                continue
            self._serials.add(record.serial)

    def new_serial(self) -> int:
        with self._lock:
            self._load()
            while True:
                serial = (
                    secrets.randbits(30) | SERIAL_MASK
                ) & 0xFFFFFFFF
                if serial not in self._serials:
                    self._serials.add(serial)
                    return serial

    def _append(self, record: MovementRecord) -> None:
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as file:
                file.write(
                    json.dumps(record.to_dict(), ensure_ascii=False) + "\n"
                )
        except OSError as error:
            LOG.warning(
                "cannot write movement audit %s: %s", self.path, error
            )

    def check(
        self,
        *,
        account: str,
        character: str,
        level: int,
        area: int,
        start: tuple[int, int, int],
        end: tuple[int, int, int],
        elapsed: float,
    ) -> MovementRecord | None:
        if elapsed <= 0:
            return None
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        dz = end[2] - start[2]
        distance = math.sqrt(dx * dx + dy * dy + dz * dz)
        speed = distance / elapsed
        limit = self.config.max_player_speed + (
            max(0, level) * self.config.player_speed_per_level
        )
        warnings = []
        if speed > limit:
            warnings.append(
                f"velocidade acima do limite ({speed:.1f}/{limit})"
            )
        if distance > self.config.max_teleport_distance:
            warnings.append(
                "deslocamento grande (teletransporte?) "
                f"({distance:.1f}/{self.config.max_teleport_distance})"
            )
        if elapsed < self.config.min_position_interval:
            warnings.append(
                "intervalo mínimo entre posições "
                f"({elapsed:.6f}/{self.config.min_position_interval})"
            )
        if not warnings:
            return None
        record = MovementRecord(
            serial=self.new_serial(),
            audit_id=uuid.uuid4().hex,
            account=account,
            character=character,
            level=level,
            area=area,
            start=start,
            end=end,
            distance=distance,
            elapsed=elapsed,
            speed=speed,
            timestamp=self._clock(),
            warnings=tuple(warnings),
        )
        self._append(record)
        LOG.warning(
            "anticheat movement account=%s character=%s area=0x%08x "
            "serial=0x%08x: %s",
            account,
            character,
            area,
            record.serial,
            "; ".join(warnings),
        )
        return record


__all__ = [
    "AnticheatConfig",
    "MovementLedger",
    "MovementRecord",
    "RateAuditLog",
    "RateRecord",
    "RateTracker",
    "SERIAL_MASK",
    "ShadowEntry",
    "ShadowTracker",
    "load_anticheat_config",
]
