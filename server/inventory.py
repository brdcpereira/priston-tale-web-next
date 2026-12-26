from __future__ import annotations

from dataclasses import dataclass
from typing import Sequence
from collections.abc import Iterable

from .protocol import UsingItem

ITEM_FAMILY_MASK = 0xFFFF0000
POSITION_FLAG_MASK = 0xFFFF
TEMP_POSITION_FLAG = 0x100

SLOT_NAMES = {
    1: "right_hand",
    2: "left_hand",
    3: "armor",
    4: "amulet",
    5: "right_ring",
    6: "left_ring",
    7: "sheltom",
    8: "armlet",
    9: "gloves",
    10: "boots",
    11: "potion_1",
    12: "potion_2",
    13: "potion_3",
    14: "costume",
    15: "premium_ring_1",
    16: "premium_ring_2",
}
HAND_SLOTS = frozenset({1, 2})
POTION_SLOTS = frozenset({11, 12, 13})
EQUIPMENT_SLOTS = frozenset(SLOT_NAMES) - POTION_SLOTS
STAT_NAMES = ("damage", "defence", "block", "absorb", "attack_rating")


def item_family(code: int) -> int:
    return code & ITEM_FAMILY_MASK


def item_category(code: int) -> str:
    family = item_family(code)
    high = family & 0xFF000000
    if high == 0x04000000:
        return "potion"
    if family == 0x05010000:
        return "money"
    if family == 0x07010000:
        return "quest"
    if high == 0x01000000:
        return "weapon"
    if high == 0x02000000:
        return "armor"
    if high == 0x03000000:
        return "accessory"
    if high == 0x08000000:
        return "event"
    if high == 0x09000000:
        return "craft"
    if high == 0x0A000000:
        return "recipe"
    return "unknown"


def is_equipment(code: int) -> bool:
    return item_category(code) in ("weapon", "armor", "accessory")


def slot_name(position: int) -> str:
    slot = position & 0xFF
    return SLOT_NAMES.get(slot, f"slot_{slot}")


@dataclass(frozen=True)
class InventoryItem:
    code: int
    position: int
    performance: tuple[int, ...]
    source: str

    @property
    def slot(self) -> int:
        return self.position & 0xFF

    @property
    def slot_name(self) -> str:
        return slot_name(self.position)

    @property
    def category(self) -> str:
        return item_category(self.code)

    @property
    def equipment(self) -> bool:
        return is_equipment(self.code)

    @property
    def stats(self) -> dict[str, int]:
        result = {name: 0 for name in STAT_NAMES}
        for index, name in enumerate(STAT_NAMES, start=1):
            if index < len(self.performance):
                result[name] = int(self.performance[index])
        return result


@dataclass(frozen=True)
class InventoryUpdate:
    source: str
    added: tuple[InventoryItem, ...]
    removed: tuple[InventoryItem, ...]
    duplicates: tuple[int, ...]
    issues: tuple[str, ...]
    revision: int


def stats_from(items: Iterable[InventoryItem]) -> dict[str, int]:
    result = {name: 0 for name in STAT_NAMES}
    for item in items:
        for name, value in item.stats.items():
            result[name] += value
    return result


class InventoryState:
    def __init__(self) -> None:
        self._items: dict[tuple[str, int], InventoryItem] = {}
        self._revision = 0

    @property
    def revision(self) -> int:
        return self._revision

    def apply_using_items(
        self, items: Sequence[UsingItem], source: str
    ) -> InventoryUpdate:
        if not source:
            raise ValueError("source is required")
        incoming: dict[int, InventoryItem] = {}
        duplicates = []
        for item in items:
            position = (
                item.performance[0] if item.performance else 0
            ) & POSITION_FLAG_MASK
            if position in incoming:
                duplicates.append(position)
                continue
            incoming[position] = InventoryItem(
                item.code & 0xFFFFFFFF,
                position,
                tuple(item.performance),
                source,
            )
        previous = {
            position: value
            for (item_source, position), value in self._items.items()
            if item_source == source
        }
        removed = tuple(
            previous[position]
            for position in sorted(previous)
            if position not in incoming
        )
        added = tuple(
            incoming[position]
            for position in sorted(incoming)
            if position not in previous or previous[position] != incoming[position]
        )
        for position in previous:
            if position not in incoming:
                del self._items[(source, position)]
        for position, item in incoming.items():
            self._items[(source, position)] = item
        self._revision += 1
        return InventoryUpdate(
            source,
            added,
            removed,
            tuple(duplicates),
            self.issues(source),
            self._revision,
        )

    def snapshot(self, source: str | None = None) -> tuple[InventoryItem, ...]:
        return tuple(
            sorted(
                (
                    item
                    for (item_source, _), item in self._items.items()
                    if source is None or item_source == source
                ),
                key=lambda item: (item.source, item.position),
            )
        )

    def equipped(self) -> tuple[InventoryItem, ...]:
        return self.snapshot("equipped")

    def temp(self) -> tuple[InventoryItem, ...]:
        return self.snapshot("temp")

    def effective_equipped(self) -> tuple[InventoryItem, ...]:
        result = []
        hand_codes: set[int] = set()
        for item in self.equipped():
            if item.slot in HAND_SLOTS:
                if item.code in hand_codes:
                    continue
                hand_codes.add(item.code)
            result.append(item)
        return tuple(result)

    def count(self, source: str | None = None) -> int:
        return len(self.snapshot(source))

    def summary(self, source: str | None = None) -> dict[str, int]:
        result: dict[str, int] = {}
        for item in self.snapshot(source):
            result[item.category] = result.get(item.category, 0) + 1
        return result

    def slot_layout(self, source: str = "equipped") -> dict[str, tuple[int, ...]]:
        result: dict[str, list[int]] = {}
        for item in self.snapshot(source):
            result.setdefault(item.slot_name, []).append(item.code)
        return {
            name: tuple(codes)
            for name, codes in sorted(result.items())
        }

    def stats(self, source: str = "equipped") -> dict[str, int]:
        items = (
            self.effective_equipped()
            if source == "equipped"
            else self.snapshot(source)
        )
        return stats_from(items)

    def issues(self, source: str = "equipped") -> tuple[str, ...]:
        result = []
        for item in self.snapshot(source):
            slot = item.slot
            if slot not in SLOT_NAMES:
                result.append(
                    f"unknown_slot:{slot}:0x{item.code:08x}"
                )
            elif item.equipment and slot in POTION_SLOTS:
                result.append(
                    f"equipment_in_potion_slot:{slot}:0x{item.code:08x}"
                )
        return tuple(result)

    def consume(self, code: int) -> InventoryItem | None:
        code &= 0xFFFFFFFF
        for key, item in sorted(
            self._items.items(),
            key=lambda pair: (pair[1].source != "equipped", pair[1].position),
        ):
            if item.code == code:
                del self._items[key]
                self._revision += 1
                return item
        return None

    def has(self, item: InventoryItem) -> bool:
        return self._items.get((item.source, item.position)) == item

    def remove(self, item: InventoryItem) -> bool:
        key = (item.source, item.position)
        if self._items.get(key) != item:
            return False
        del self._items[key]
        self._revision += 1
        return True

    def reset(self) -> None:
        self._items.clear()
        self._revision = 0


__all__ = [
    "EQUIPMENT_SLOTS",
    "HAND_SLOTS",
    "InventoryItem",
    "InventoryState",
    "InventoryUpdate",
    "POTION_SLOTS",
    "SLOT_NAMES",
    "STAT_NAMES",
    "is_equipment",
    "item_category",
    "item_family",
    "slot_name",
    "stats_from",
]
