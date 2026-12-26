from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TradePair:
    first: int
    second: int


@dataclass(frozen=True)
class TradeCreditItem:
    code: int
    head: int
    checksum: int
    count: int


@dataclass
class TradeCredit:
    money: int = 0
    items: list[TradeCreditItem] = field(default_factory=list)


@dataclass
class TradeTransfer:
    sender: int
    receiver: int
    money: int
    items: list[TradeCreditItem]
    claimed: bool = False


@dataclass
class TradeRegistry:
    partners: dict[int, int] = field(default_factory=dict)
    pending: dict[int, int] = field(default_factory=dict)
    credits: dict[int, TradeCredit] = field(default_factory=dict)
    transfers: dict[int, TradeTransfer] = field(default_factory=dict)
    last_keys: dict[int, object] = field(default_factory=dict)

    def partner(self, serial: int) -> int | None:
        return self.partners.get(serial & 0xFFFFFFFF)

    def request(self, sender: int, target: int) -> bool:
        sender &= 0xFFFFFFFF
        target &= 0xFFFFFFFF
        if not sender or not target or sender == target:
            return False
        if self.partners.get(sender) or self.partners.get(target):
            return False
        if self.pending.get(target, sender) != sender:
            return False
        self.pending[target] = sender
        return True

    def accept(self, sender: int, target: int) -> bool:
        sender &= 0xFFFFFFFF
        target &= 0xFFFFFFFF
        if self.pending.get(sender) != target:
            return False
        if self.partners.get(sender) or self.partners.get(target):
            return False
        del self.pending[sender]
        self.partners[sender] = target
        self.partners[target] = sender
        self.last_keys.pop(sender, None)
        self.last_keys.pop(target, None)
        return True

    def cancel(self, serial: int) -> TradePair | None:
        serial &= 0xFFFFFFFF
        for target, requester in list(self.pending.items()):
            if requester == serial or target == serial:
                del self.pending[target]
        partner = self.partners.pop(serial, None)
        self.last_keys.pop(serial, None)
        if partner is None:
            return None
        self.partners.pop(partner, None)
        self.last_keys.pop(partner, None)
        self._rollback_pair(serial, partner)
        return TradePair(serial, partner)

    def reset(self) -> None:
        self.partners.clear()
        self.pending.clear()
        self.credits.clear()
        self.transfers.clear()
        self.last_keys.clear()

    def mark_key(self, serial: int, signature: object) -> bool:
        serial &= 0xFFFFFFFF
        if self.last_keys.get(serial) == signature:
            return False
        self.last_keys[serial] = signature
        return True

    def key_seen(self, serial: int, signature: object) -> bool:
        return self.last_keys.get(serial & 0xFFFFFFFF) == signature

    def _add_credit(
        self, serial: int, money: int, items: list[TradeCreditItem]
    ) -> None:
        credit = self.credits.setdefault(serial, TradeCredit())
        credit.money += money
        credit.items.extend(items)

    def _remove_credit(
        self, serial: int, money: int, items: list[TradeCreditItem]
    ) -> bool:
        credit = self.credits.get(serial)
        if credit is None or credit.money < money:
            return False
        remaining = list(credit.items)
        for item in items:
            try:
                remaining.remove(item)
            except ValueError:
                return False
        credit.money -= money
        credit.items = remaining
        if not credit.money and not credit.items:
            del self.credits[serial]
        return True

    def _rollback_pair(self, first: int, second: int) -> None:
        for sender, receiver in ((first, second), (second, first)):
            transfer = self.transfers.get(receiver)
            if transfer is None:
                continue
            if transfer.sender == sender and not transfer.claimed:
                if self._remove_credit(
                    receiver, transfer.money, transfer.items
                ):
                    self._add_credit(
                        sender, transfer.money, transfer.items
                    )
            del self.transfers[receiver]

    def record_transfer(
        self,
        sender: int,
        receiver: int,
        money: int,
        items: list[TradeCreditItem],
    ) -> None:
        sender &= 0xFFFFFFFF
        receiver &= 0xFFFFFFFF
        self._add_credit(receiver, money, items)
        transfer = self.transfers.get(receiver)
        if transfer is not None and not transfer.claimed:
            transfer.money += money
            transfer.items.extend(items)
        else:
            self.transfers[receiver] = TradeTransfer(
                sender, receiver, money, list(items)
            )

    def claim(self, serial: int) -> TradeCredit:
        serial &= 0xFFFFFFFF
        transfer = self.transfers.get(serial)
        if transfer is not None:
            transfer.claimed = True
        return self.credits.pop(serial, TradeCredit())

    def sender_of(self, serial: int) -> int | None:
        transfer = self.transfers.get(serial & 0xFFFFFFFF)
        return transfer.sender if transfer is not None else None

    def return_items(
        self, serial: int, items: list[TradeCreditItem]
    ) -> None:
        if items:
            self._add_credit(serial & 0xFFFFFFFF, 0, list(items))

    def pairs(self) -> tuple[TradePair, ...]:
        seen: set[int] = set()
        result = []
        for serial, partner in sorted(self.partners.items()):
            if serial in seen:
                continue
            seen.update((serial, partner))
            result.append(TradePair(serial, partner))
        return tuple(result)

    def pending_pairs(self) -> tuple[TradePair, ...]:
        return tuple(
            TradePair(requester, target)
            for target, requester in sorted(
                self.pending.items(), key=lambda pair: (pair[1], pair[0])
            )
        )


__all__ = [
    "TradeCredit",
    "TradeCreditItem",
    "TradePair",
    "TradeRegistry",
    "TradeTransfer",
]
