"""Itens caídos no chão, visíveis por proximidade e retirados ao apanhados.

O cliente exibe uma lista de itens recebida por smTRANSCODE_PLAYITEM e a
esquece após alguns segundos sem atualização; por isso a lista é reenviada
periodicamente. Cada item guarda o sITEMINFO completo para a entrega
posterior (PUTITEM) quando o jogador tenta pegá-lo.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass

GROUND_ITEM_MAX = 200
GROUND_ITEM_LIMIT = 16
GROUND_POSITION_STEP = 8


@dataclass(frozen=True)
class GroundItem:
    serial: int
    item: bytes
    code: int
    name: str
    x: int
    y: int
    z: int
    owner: str = ""
    money: int = 0


class GroundItems:
    """Registro thread-safe de itens no chão."""

    def __init__(self, max_items: int = GROUND_ITEM_MAX) -> None:
        if max_items <= 0:
            raise ValueError("max_items must be positive")
        self.max_items = max_items
        self._lock = threading.Lock()
        self._items: dict[int, GroundItem] = {}
        self._next_serial = 1

    def __len__(self) -> int:
        with self._lock:
            return len(self._items)

    def add(
        self,
        item: bytes,
        code: int,
        name: str,
        x: int,
        y: int,
        z: int,
        *,
        owner: str = "",
        money: int = 0,
    ) -> GroundItem:
        if len(item) != 532:
            raise ValueError("invalid sITEMINFO size")
        with self._lock:
            while any(
                (ground.x, ground.y, ground.z) == (x, y, z)
                for ground in self._items.values()
            ):
                x += GROUND_POSITION_STEP
            if len(self._items) >= self.max_items:
                self._items.pop(min(self._items))
            ground = GroundItem(
                serial=self._next_serial,
                item=bytes(item),
                code=code & 0xFFFFFFFF,
                name=name,
                x=x,
                y=y,
                z=z,
                owner=owner,
                money=money,
            )
            self._next_serial += 1
            self._items[ground.serial] = ground
            return ground

    def remove(self, serial: int) -> GroundItem | None:
        with self._lock:
            return self._items.pop(serial, None)

    def find(self, x: int, y: int, z: int) -> GroundItem | None:
        with self._lock:
            for ground in self._items.values():
                if (ground.x, ground.y, ground.z) == (x, y, z):
                    return ground
        return None

    def snapshot(
        self,
        center: tuple[int, int, int],
        radius: int,
        limit: int = GROUND_ITEM_LIMIT,
    ) -> tuple[GroundItem, ...]:
        if radius < 0 or limit < 0:
            raise ValueError("invalid snapshot range")
        cx, cy, cz = center
        limit_sq = radius * radius
        with self._lock:
            items = [
                (
                    (ground.x - cx) ** 2
                    + (ground.y - cy) ** 2
                    + (ground.z - cz) ** 2,
                    ground,
                )
                for ground in self._items.values()
            ]
        items = [entry for entry in items if entry[0] <= limit_sq]
        items.sort(key=lambda entry: entry[0])
        return tuple(ground for _distance, ground in items[:limit])


__all__ = [
    "GROUND_ITEM_LIMIT",
    "GROUND_ITEM_MAX",
    "GROUND_POSITION_STEP",
    "GroundItem",
    "GroundItems",
]
