"""Carteira com denominações: quando uma moeda enche, vira a próxima.

Cada unidade de uma denominação vale ``CURRENCY_UNIT`` da anterior. A menor
denominação (ouro) nunca passa de ``CURRENCY_UNIT - 1`` depois de normalizada;
a maior acumula sem limite.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

CURRENCY_UNIT = 1_000_000_000
DEFAULT_NAMES = ("gold", "platinum", "mythril", "orichalcum")


def _count(value: object, name: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer")
    if value < 0:
        raise ValueError(f"{name} must be >= 0")
    return value


@dataclass
class CurrencyWallet:
    names: tuple[str, ...] = DEFAULT_NAMES
    unit: int = CURRENCY_UNIT
    counts: list[int] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.names or len(set(self.names)) != len(self.names):
            raise ValueError("currency names must be unique and non-empty")
        if self.unit <= 1:
            raise ValueError("currency unit must be > 1")
        if not self.counts:
            self.counts = [0 for _ in self.names]
        if len(self.counts) != len(self.names):
            raise ValueError("counts must match names")
        self.counts = [
            _count(value, f"count[{index}]")
            for index, value in enumerate(self.counts)
        ]
        self._normalize(self.counts)

    def _normalize(self, counts: list[int]) -> None:
        for index in range(len(counts) - 1):
            carry, counts[index] = divmod(counts[index], self.unit)
            if carry:
                counts[index + 1] += carry

    def reset(self) -> None:
        self.counts = [0 for _ in self.names]

    def total(self) -> int:
        total = 0
        for count in reversed(self.counts):
            total = total * self.unit + count
        return total

    def add(self, amount: int) -> tuple[tuple[str, str, int], ...]:
        if amount < 0:
            raise ValueError("amount must be >= 0")
        if amount == 0:
            return ()
        counts = list(self.counts)
        counts[0] += amount
        before = list(counts)
        self._normalize(counts)
        exchanges = []
        for index in range(len(counts) - 1):
            if counts[index + 1] != before[index + 1]:
                exchanges.append(
                    (
                        self.names[index],
                        self.names[index + 1],
                        counts[index + 1] - before[index + 1],
                    )
                )
        self.counts = counts
        return tuple(exchanges)

    def spend(self, amount: int) -> bool:
        if amount < 0:
            raise ValueError("amount must be >= 0")
        if amount == 0:
            return True
        counts = list(self.counts)
        while counts[0] < amount:
            index = next(
                (
                    position
                    for position in range(1, len(counts))
                    if counts[position] > 0
                ),
                None,
            )
            if index is None:
                return False
            counts[index] -= 1
            counts[index - 1] += self.unit
        counts[0] -= amount
        self._normalize(counts)
        self.counts = counts
        return True

    def display(self) -> str:
        parts = [
            f"{count} {name}"
            for name, count in zip(self.names, self.counts)
            if count
        ]
        return ", ".join(parts) if parts else f"0 {self.names[0]}"

    def to_dict(self) -> dict[str, Any]:
        return {
            "names": list(self.names),
            "unit": self.unit,
            "counts": list(self.counts),
        }

    @classmethod
    def from_dict(cls, data: object) -> CurrencyWallet:
        if not isinstance(data, dict):
            raise ValueError("currency wallet must be an object")
        names = data.get("names", list(DEFAULT_NAMES))
        counts = data.get("counts", [])
        if not isinstance(names, list) or not all(
            isinstance(name, str) for name in names
        ):
            raise ValueError("currency names must be strings")
        if not isinstance(counts, list):
            raise ValueError("currency counts must be a list")
        return cls(
            names=tuple(names),
            unit=_count(data.get("unit", CURRENCY_UNIT), "unit"),
            counts=[_count(value, "count") for value in counts],
        )


__all__ = ["CURRENCY_UNIT", "DEFAULT_NAMES", "CurrencyWallet"]
