"""Procedência de itens (drops, loja e troca) com advertências de anticheat.

Cada evento recebe um serial único de 32 bits e um registro de auditoria com
conta, personagem, origem, item, spot, área e timestamp. Limites por janela de
tempo geram apenas advertências (log), nunca punição.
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
from .anticheat import AnticheatConfig, load_anticheat_config
from typing import Any, Callable

LOG = logging.getLogger("priston.drops")

SERIAL_MASK = 0x40000000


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
class DropEntry:
    code: int
    chance: int = 100
    min_count: int = 1
    max_count: int = 1

    def __post_init__(self) -> None:
        if self.code <= 0:
            raise ValueError("drop code must be positive")
        if not 0 <= self.chance <= 100:
            raise ValueError("drop chance must be 0..100")
        if self.min_count <= 0 or self.max_count < self.min_count:
            raise ValueError("invalid drop count range")

    def roll(self, rng: Any) -> int:
        if self.chance <= 0:
            return 0
        if self.chance < 100 and rng.randrange(100) >= self.chance:
            return 0
        return rng.randint(self.min_count, self.max_count)

    def to_dict(self) -> dict[str, int]:
        return {
            "code": self.code,
            "chance": self.chance,
            "min_count": self.min_count,
            "max_count": self.max_count,
        }

    @classmethod
    def from_dict(cls, data: object) -> DropEntry:
        if not isinstance(data, dict):
            raise ValueError("drop entry must be an object")
        return cls(
            code=_int_field(data, "code", 0, minimum=1),
            chance=_int_field(data, "chance", 100),
            min_count=_int_field(data, "min_count", 1, minimum=1),
            max_count=_int_field(data, "max_count", 1, minimum=1),
        )


def parse_drop_entries(data: object) -> tuple[DropEntry, ...]:
    if data is None:
        return ()
    if not isinstance(data, (list, tuple)):
        raise ValueError("drops must be a list")
    return tuple(DropEntry.from_dict(entry) for entry in data)


CHANCE_MAX = 10000


@dataclass(frozen=True)
class Drop:
    code: int = 0
    money: int = 0


@dataclass(frozen=True)
class DropGroup:
    """Grupo de drop do .inf: um sorteio decide item OU dinheiro."""

    chance: int = 0
    items: tuple[int, ...] = ()
    money_min: int = 0
    money_max: int = 0

    def __post_init__(self) -> None:
        if not 0 <= self.chance <= CHANCE_MAX:
            raise ValueError("drop group chance must be 0..10000")
        if any(code <= 0 for code in self.items):
            raise ValueError("drop group items must be positive")
        if self.money_min < 0 or self.money_max < self.money_min:
            raise ValueError("invalid drop group money range")
        if self.items and self.money_max > 0:
            raise ValueError("drop group cannot mix items and money")
        if not self.items and self.money_max <= 0:
            raise ValueError("drop group needs items or money")

    @property
    def is_money(self) -> bool:
        return self.money_max > 0

    def roll(self, rng: Any) -> Drop | None:
        if self.chance <= 0:
            return None
        if (
            self.chance < CHANCE_MAX
            and rng.randrange(CHANCE_MAX) >= self.chance
        ):
            return None
        if self.is_money:
            return Drop(money=rng.randint(self.money_min, self.money_max))
        return Drop(code=rng.choice(self.items))

    def to_dict(self) -> dict[str, object]:
        return {
            "chance": self.chance,
            "items": list(self.items),
            "money_min": self.money_min,
            "money_max": self.money_max,
        }

    @classmethod
    def from_dict(cls, data: object) -> DropGroup:
        if not isinstance(data, dict):
            raise ValueError("drop group must be an object")
        items = data.get("items", [])
        if not isinstance(items, (list, tuple)) or any(
            isinstance(value, bool) or not isinstance(value, int)
            for value in items
        ):
            raise ValueError("drop group items must be integers")
        return cls(
            chance=_int_field(data, "chance", 0),
            items=tuple(items),
            money_min=_int_field(data, "money_min", 0),
            money_max=_int_field(data, "money_max", 0),
        )


def parse_drop_groups(data: object) -> tuple[DropGroup, ...]:
    if data is None:
        return ()
    if not isinstance(data, (list, tuple)):
        raise ValueError("drop groups must be a list")
    return tuple(DropGroup.from_dict(entry) for entry in data)


@dataclass(frozen=True)
class DropRecord:
    serial: int
    audit_id: str
    source: str = "drop"
    account: str = ""
    character: str = ""
    level: int = 0
    item_code: int = 0
    item_name: str = ""
    item_head: int = 0
    count: int = 1
    mob_name: str = ""
    mob_serial: int = 0
    npc_name: str = ""
    npc_serial: int = 0
    counterparty: str = ""
    spot: tuple[int, int, int] = (0, 0, 0)
    area: int = 0
    timestamp: int = 0
    value: int = 0
    delivered: bool = True
    warnings: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "serial": self.serial,
            "audit_id": self.audit_id,
            "source": self.source,
            "account": self.account,
            "character": self.character,
            "level": self.level,
            "item_code": self.item_code,
            "item_name": self.item_name,
            "item_head": self.item_head,
            "count": self.count,
            "mob_name": self.mob_name,
            "mob_serial": self.mob_serial,
            "npc_name": self.npc_name,
            "npc_serial": self.npc_serial,
            "counterparty": self.counterparty,
            "spot": list(self.spot),
            "area": self.area,
            "timestamp": self.timestamp,
            "value": self.value,
            "delivered": self.delivered,
            "warnings": list(self.warnings),
        }

    @classmethod
    def from_dict(cls, data: object) -> DropRecord:
        if not isinstance(data, dict):
            raise ValueError("drop record must be an object")
        spot = data.get("spot", [0, 0, 0])
        if (
            not isinstance(spot, (list, tuple))
            or len(spot) != 3
            or any(
                isinstance(value, bool) or not isinstance(value, int)
                for value in spot
            )
        ):
            raise ValueError("drop record spot must be three integers")
        warnings = data.get("warnings", [])
        if not isinstance(warnings, (list, tuple)) or any(
            not isinstance(value, str) for value in warnings
        ):
            raise ValueError("drop record warnings must be strings")
        return cls(
            serial=_int_field(data, "serial", 0, minimum=1),
            audit_id=str(data.get("audit_id", "")),
            source=str(data.get("source", "drop")),
            account=str(data.get("account", "")),
            character=str(data.get("character", "")),
            level=_int_field(data, "level", 0),
            item_code=_int_field(data, "item_code", 0),
            item_name=str(data.get("item_name", "")),
            item_head=_int_field(data, "item_head", 0),
            count=_int_field(data, "count", 0, minimum=1),
            mob_name=str(data.get("mob_name", "")),
            mob_serial=_int_field(data, "mob_serial", 0),
            npc_name=str(data.get("npc_name", "")),
            npc_serial=_int_field(data, "npc_serial", 0),
            counterparty=str(data.get("counterparty", "")),
            spot=(spot[0], spot[1], spot[2]),
            area=_int_field(data, "area", 0),
            timestamp=_int_field(data, "timestamp", 0),
            value=_int_field(data, "value", 0),
            delivered=bool(data.get("delivered", True)),
            warnings=tuple(warnings),
        )


class DropLedger:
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
        self._entries: deque[DropRecord] = deque()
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
            LOG.warning("cannot read drop audit %s: %s", self.path, error)
            return
        for line in lines:
            if not line.strip():
                continue
            try:
                record = DropRecord.from_dict(json.loads(line))
            except (ValueError, json.JSONDecodeError):
                continue
            self._serials.add(record.serial)
            if record.timestamp >= cutoff:
                self._entries.append(record)

    def _prune(self, now: int) -> None:
        cutoff = now - self.config.window_seconds
        while self._entries and self._entries[0].timestamp < cutoff:
            self._entries.popleft()

    def _warnings(self, record: DropRecord) -> list[str]:
        config = self.config
        recent = [
            entry
            for entry in self._entries
            if entry.account == record.account
        ]
        warnings = []
        if record.item_code != 0x05010000 and record.item_head == 0:
            warnings.append("item sem serial")
        if record.source == "drop":
            cap = config.max_drops_per_window + (
                max(0, record.level) * config.per_level_bonus
            )
            if len(recent) + 1 > cap:
                warnings.append(
                    f"drops na janela acima do cap ({len(recent) + 1}/{cap})"
                )
        elif record.source in ("shop", "shop_sell"):
            shop = [
                entry
                for entry in recent
                if entry.source in ("shop", "shop_sell")
            ]
            cap = config.max_shop_purchases_per_window + (
                max(0, record.level) * config.per_level_bonus
            )
            if len(shop) + 1 > cap:
                warnings.append(
                    "compras na janela acima do cap "
                    f"({len(shop) + 1}/{cap})"
                )
        elif record.source == "trade":
            trade = [entry for entry in recent if entry.source == "trade"]
            if len(trade) + 1 > config.max_trade_items_per_window:
                warnings.append(
                    "itens trocados acima do limite "
                    f"({len(trade) + 1}/"
                    f"{config.max_trade_items_per_window})"
                )
            trade_value = (
                sum(entry.value for entry in trade) + record.value
            )
            if trade_value > config.max_trade_value_per_window:
                warnings.append(
                    "valor trocado acima do limite "
                    f"({trade_value}/"
                    f"{config.max_trade_value_per_window})"
                )
        elif record.source in ("warehouse", "warehouse_withdraw"):
            operations = [
                entry
                for entry in recent
                if entry.source in ("warehouse", "warehouse_withdraw")
            ]
            cap = config.max_warehouse_operations_per_window + (
                max(0, record.level) * config.per_level_bonus
            )
            if len(operations) + 1 > cap:
                warnings.append(
                    "operações de armazém acima do cap "
                    f"({len(operations) + 1}/{cap})"
                )
        value = sum(entry.value for entry in recent) + record.value
        if value > config.max_value_per_window:
            warnings.append(
                "valor dos drops acima do limite "
                f"({value}/{config.max_value_per_window})"
            )
        same_item = sum(
            entry.count
            for entry in recent
            if entry.item_code == record.item_code
        )
        if same_item + record.count > config.max_same_item_per_window:
            warnings.append(
                "mesmo item acima do limite "
                f"({same_item + record.count}/"
                f"{config.max_same_item_per_window})"
            )
        same_mob = sum(
            1 for entry in recent if entry.mob_name == record.mob_name
        )
        if (
            record.mob_name
            and same_mob + 1 > config.max_same_mob_per_window
        ):
            warnings.append(
                "mesmo monstro acima do limite "
                f"({same_mob + 1}/{config.max_same_mob_per_window})"
            )
        if recent:
            last = max(entry.timestamp for entry in recent)
            if record.timestamp - last < config.min_interval_seconds:
                warnings.append(
                    "intervalo entre drops abaixo do mínimo "
                    f"({record.timestamp - last}s)"
                )
        if (
            record.level > 0
            and record.value
            > record.level * config.max_value_per_level
        ):
            warnings.append(
                "valor alto para o nível "
                f"({record.value}/{record.level * config.max_value_per_level})"
            )
        return warnings

    def _append(self, record: DropRecord) -> None:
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
            LOG.warning("cannot write drop audit %s: %s", self.path, error)

    def record(self, record: DropRecord) -> DropRecord:
        with self._lock:
            self._load(record.timestamp)
            self._prune(record.timestamp)
            warnings = self._warnings(record)
            final = replace(record, warnings=tuple(warnings))
            self._entries.append(final)
            self._serials.add(final.serial)
            self._append(final)
        if warnings:
            LOG.warning(
                "anticheat %s account=%s character=%s mob=%s npc=%s "
                "counterparty=%s serial=0x%08x: %s",
                final.source,
                final.account,
                final.character,
                final.mob_name,
                final.npc_name,
                final.counterparty,
                final.serial,
                "; ".join(warnings),
            )
        return final

    def entries(self) -> tuple[DropRecord, ...]:
        with self._lock:
            return tuple(self._entries)

    def known_serial(self, serial: int) -> bool:
        with self._lock:
            if not self._loaded:
                self._load(int(self._clock()))
            return serial in self._serials


__all__ = [
    "AnticheatConfig",
    "DropEntry",
    "DropLedger",
    "DropRecord",
    "SERIAL_MASK",
    "load_anticheat_config",
    "parse_drop_entries",
]
