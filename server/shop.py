from __future__ import annotations

from dataclasses import dataclass, field

from .inventory import item_category

SHOP_SLOT_MAX = 100


@dataclass(frozen=True)
class ShopPurchase:
    code: int
    count: int
    total: int


@dataclass
class ShopEntry:
    code: int
    count: int
    head: int = 0
    checksum: int = 0


@dataclass
class ShopLedger:
    max_slots: int = SHOP_SLOT_MAX
    entries: list[ShopEntry] = field(default_factory=list)

    @property
    def slots(self) -> int:
        return len(self.entries)

    @property
    def total_items(self) -> int:
        return sum(entry.count for entry in self.entries)

    @property
    def potion_total(self) -> int:
        return sum(
            entry.count
            for entry in self.entries
            if item_category(entry.code) == "potion"
        )

    def count(self, code: int) -> int:
        return sum(
            entry.count for entry in self.entries if entry.code == code
        )

    def can_add(self, code: int, count: int) -> bool:
        if count <= 0:
            return False
        if item_category(code) == "potion":
            return True
        if count != 1:
            return False
        return self.slots < self.max_slots

    def add(
        self,
        code: int,
        count: int,
        unit_price: int,
        head: int = 0,
        checksum: int = 0,
    ) -> ShopPurchase | None:
        if not self.can_add(code, count):
            return None
        if item_category(code) == "potion":
            for entry in self.entries:
                if entry.code == code:
                    entry.count += count
                    if head:
                        entry.head = head
                        entry.checksum = checksum
                    break
            else:
                self.entries.append(
                    ShopEntry(code, count, head, checksum)
                )
        else:
            self.entries.append(ShopEntry(code, count, head, checksum))
        return ShopPurchase(code, count, count * unit_price)

    def remove(self, code: int) -> bool:
        for index, entry in enumerate(self.entries):
            if entry.code != code:
                continue
            if entry.count > 1:
                entry.count -= 1
            else:
                del self.entries[index]
            return True
        return False

    def remove_matching(
        self, code: int, head: int, checksum: int
    ) -> bool:
        code &= 0xFFFFFFFF
        head &= 0xFFFFFFFF
        checksum &= 0xFFFFFFFF
        for index, entry in enumerate(self.entries):
            if entry.code != code:
                continue
            if entry.head and entry.head != head:
                continue
            if entry.checksum and entry.checksum != checksum:
                continue
            if entry.count > 1:
                entry.count -= 1
            else:
                del self.entries[index]
            return True
        return False

    def remove_count(self, code: int, count: int) -> int:
        """Remove up to count units of code and return how many were removed."""
        code &= 0xFFFFFFFF
        if count <= 0:
            return 0
        total_removed = 0
        for entry in self.entries[:]:
            if entry.code == code:
                remove_amount = min(entry.count, count)
                entry.count -= remove_amount
                total_removed += remove_amount
                count -= remove_amount
                if entry.count == 0:
                    self.entries.remove(entry)
            if count == 0:
                break
        return total_removed

    def reset(self) -> None:
        self.entries.clear()


__all__ = [
    "SHOP_SLOT_MAX",
    "ShopEntry",
    "ShopLedger",
    "ShopPurchase",
]
