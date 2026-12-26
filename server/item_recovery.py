"""Log separado de itens perdidos para restauração em falha crítica.

Registra itens descartados no chão e perdas por aging/erros, com snapshot
suficiente para recuperação manual. Nunca apaga nem pune: apenas audita.
"""

from __future__ import annotations

import json
import logging
import secrets
import threading
import time
from collections import deque
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable

LOG = logging.getLogger("priston.recovery")

SERIAL_MASK = 0x30000000
SOURCES = ("thrown", "aging", "critical")


def _int_field(
    data: dict[str, Any], key: str, default: int, *, minimum: int = 0
) -> int:
    value = data.get(key, default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{key} must be an integer")
    if value < minimum:
        raise ValueError(f"{key} must be >= {minimum}")
    return value


@dataclass(frozen=True)
class ItemSnapshot:
    code: int
    head: int = 0
    checksum: int = 0
    count: int = 1
    name: str = ""
    price: int = 0
    weight: int = 0
    position: int = 0
    info: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "code": self.code,
            "head": self.head,
            "checksum": self.checksum,
            "count": self.count,
            "name": self.name,
            "price": self.price,
            "weight": self.weight,
            "position": self.position,
            "info": self.info,
        }

    @classmethod
    def from_dict(cls, data: object) -> ItemSnapshot:
        if not isinstance(data, dict):
            raise ValueError("item snapshot must be an object")
        return cls(
            code=_int_field(data, "code", 0),
            head=_int_field(data, "head", 0),
            checksum=_int_field(data, "checksum", 0),
            count=_int_field(data, "count", 1, minimum=1),
            name=str(data.get("name", "")),
            price=_int_field(data, "price", 0),
            weight=_int_field(data, "weight", 0),
            position=_int_field(data, "position", 0),
            info=str(data.get("info", "")),
        )


@dataclass(frozen=True)
class RecoveryConfig:
    window_seconds: int = 86400
    max_items_per_window: int = 50
    max_same_item_per_window: int = 10

    def to_dict(self) -> dict[str, int]:
        return {
            "window_seconds": self.window_seconds,
            "max_items_per_window": self.max_items_per_window,
            "max_same_item_per_window": self.max_same_item_per_window,
        }

    @classmethod
    def from_dict(cls, data: object) -> RecoveryConfig:
        if not isinstance(data, dict):
            raise ValueError("recovery config must be an object")
        return cls(
            window_seconds=_int_field(
                data, "window_seconds", 86400, minimum=1
            ),
            max_items_per_window=_int_field(
                data, "max_items_per_window", 50
            ),
            max_same_item_per_window=_int_field(
                data, "max_same_item_per_window", 10
            ),
        )


def load_recovery_config(path: str | Path) -> RecoveryConfig:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return RecoveryConfig.from_dict(data)


@dataclass(frozen=True)
class RecoveryRecord:
    serial: int
    audit_id: str
    source: str
    item: ItemSnapshot
    account: str = ""
    character: str = ""
    timestamp: int = 0
    spot: tuple[int, int, int] = (0, 0, 0)
    area: int = 0
    npc_name: str = ""
    reason: str = ""
    warnings: tuple[str, ...] = ()

    def identity(self) -> tuple[str, int, int, int]:
        return (
            self.source,
            self.item.code,
            self.item.head,
            self.item.checksum,
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "serial": self.serial,
            "audit_id": self.audit_id,
            "source": self.source,
            "item": self.item.to_dict(),
            "account": self.account,
            "character": self.character,
            "timestamp": self.timestamp,
            "spot": list(self.spot),
            "area": self.area,
            "npc_name": self.npc_name,
            "reason": self.reason,
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, data: object) -> RecoveryRecord:
        if not isinstance(data, dict):
            raise ValueError("recovery record must be an object")
        spot = data.get("spot", [0, 0, 0])
        if (
            not isinstance(spot, (list, tuple))
            or len(spot) != 3
            or any(
                isinstance(value, bool) or not isinstance(value, int)
                for value in spot
            )
        ):
            raise ValueError("recovery spot must be three integers")
        warnings = data.get("warnings", [])
        if not isinstance(warnings, (list, tuple)) or any(
            not isinstance(value, str) for value in warnings
        ):
            raise ValueError("recovery warnings must be strings")
        return cls(
            serial=_int_field(data, "serial", 0, minimum=1),
            audit_id=str(data.get("audit_id", "")),
            source=str(data.get("source", "")),
            item=ItemSnapshot.from_dict(data.get("item")),
            account=str(data.get("account", "")),
            character=str(data.get("character", "")),
            timestamp=_int_field(data, "timestamp", 0),
            spot=(spot[0], spot[1], spot[2]),
            area=_int_field(data, "area", 0),
            npc_name=str(data.get("npc_name", "")),
            reason=str(data.get("reason", "")),
            warnings=tuple(warnings),
        )


class ItemRecoveryLog:
    def __init__(
        self,
        path: str | Path | None = None,
        *,
        config: RecoveryConfig | None = None,
        clock: Callable[[], float] = time.time,
    ) -> None:
        self.path = Path(path) if path is not None else None
        self.config = config or RecoveryConfig()
        self._clock = clock
        self._lock = threading.Lock()
        self._entries: deque[RecoveryRecord] = deque()
        self._identities: set[tuple[str, int, int, int]] = set()
        self._serials: set[int] = set()
        self._loaded = False

    def new_serial(self) -> int:
        with self._lock:
            if not self._loaded:
                self._load(int(self._clock()))
            while True:
                serial = (
                    secrets.randbits(30) | SERIAL_MASK
                ) & 0xFFFFFFFF
                if serial not in self._serials:
                    self._serials.add(serial)
                    return serial

    def _load(self, now: int) -> None:
        if self._loaded:
            return
        self._loaded = True
        if self.path is None or not self.path.is_file():
            return
        cutoff = now - self.config.window_seconds
        try:
            lines = self.path.read_text(encoding="utf-8").splitlines()
        except OSError as error:
            LOG.warning("cannot read recovery log %s: %s", self.path, error)
            return
        for line in lines:
            if not line.strip():
                continue
            try:
                record = RecoveryRecord.from_dict(json.loads(line))
            except (ValueError, json.JSONDecodeError):
                continue
            self._serials.add(record.serial)
            if record.timestamp >= cutoff:
                self._entries.append(record)
                self._identities.add(record.identity())

    def _prune(self, now: int) -> None:
        cutoff = now - self.config.window_seconds
        while self._entries and self._entries[0].timestamp < cutoff:
            self._entries.popleft()

    def _warnings(self, record: RecoveryRecord) -> list[str]:
        warnings = []
        same = [
            entry
            for entry in self._entries
            if entry.item.code == record.item.code
        ]
        if len(same) + 1 > self.config.max_same_item_per_window:
            warnings.append(
                "mesmo item acima do limite "
                f"({len(same) + 1}/{self.config.max_same_item_per_window})"
            )
        if len(self._entries) + 1 > self.config.max_items_per_window:
            warnings.append(
                "itens perdidos acima do limite "
                f"({len(self._entries) + 1}/"
                f"{self.config.max_items_per_window})"
            )
        if record.item.head == 0:
            warnings.append("item sem serial")
        return warnings

    def _append(self, record: RecoveryRecord) -> None:
        if self.path is None:
            return
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as file:
                file.write(
                    json.dumps(
                        record.to_dict(), ensure_ascii=False
                    )
                    + "\n"
                )
        except OSError as error:
            LOG.warning("cannot write recovery log %s: %s", self.path, error)

    def known(self, identity: tuple[str, int, int, int]) -> bool:
        with self._lock:
            if not self._loaded:
                self._load(int(self._clock()))
            return identity in self._identities

    def record(self, record: RecoveryRecord) -> RecoveryRecord | None:
        with self._lock:
            self._load(record.timestamp)
            self._prune(record.timestamp)
            if record.identity() in self._identities:
                return None
            warnings = self._warnings(record)
            final = replace(record, warnings=tuple(warnings))
            self._entries.append(final)
            self._identities.add(final.identity())
            self._serials.add(final.serial)
            self._append(final)
        if warnings:
            LOG.warning(
                "item recovery account=%s character=%s source=%s "
                "code=0x%08x head=%d: %s",
                final.account,
                final.character,
                final.source,
                final.item.code,
                final.item.head,
                "; ".join(warnings),
            )
        return final

    def entries(self) -> tuple[RecoveryRecord, ...]:
        with self._lock:
            return tuple(self._entries)


__all__ = [
    "ItemRecoveryLog",
    "ItemSnapshot",
    "RecoveryConfig",
    "RecoveryRecord",
    "SERIAL_MASK",
    "SOURCES",
    "load_recovery_config",
]
