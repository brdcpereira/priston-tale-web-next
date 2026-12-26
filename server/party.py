from __future__ import annotations

from dataclasses import dataclass, field

PARTY_PLAYER_MAX = 6


@dataclass(frozen=True)
class PartyMember:
    serial: int
    name: str
    model_name: str = ""
    model_name2: str = ""
    level: int = 0
    life: int = 0
    life_max: int = 0
    x: int = 0
    z: int = 0


@dataclass
class Party:
    master: int
    members: list[int] = field(default_factory=list)

    def add(self, serial: int) -> bool:
        if serial in self.members:
            return False
        if len(self.members) >= PARTY_PLAYER_MAX:
            return False
        self.members.append(serial)
        return True

    def remove(self, serial: int) -> bool:
        if serial not in self.members:
            return False
        self.members.remove(serial)
        return True


@dataclass
class PartyRegistry:
    _by_serial: dict[int, Party] = field(default_factory=dict)
    _invites: set[tuple[int, int]] = field(default_factory=set)

    def party_of(self, serial: int) -> Party | None:
        return self._by_serial.get(serial & 0xFFFFFFFF)

    def has_invite(self, inviter: int, target: int) -> bool:
        return (
            inviter & 0xFFFFFFFF,
            target & 0xFFFFFFFF,
        ) in self._invites

    def cancel_invites(self, serial: int) -> None:
        serial &= 0xFFFFFFFF
        self._invites = {
            pair for pair in self._invites if serial not in pair
        }

    def invite(self, inviter: int, target: int) -> bool:
        inviter &= 0xFFFFFFFF
        target &= 0xFFFFFFFF
        if inviter == target:
            return False
        party = self._by_serial.get(inviter)
        if party is not None and len(party.members) >= PARTY_PLAYER_MAX:
            return False
        if target in self._by_serial:
            return False
        key = (inviter, target)
        if key in self._invites:
            return False
        self._invites.add(key)
        return True

    def accept(self, inviter: int, target: int) -> Party | None:
        inviter &= 0xFFFFFFFF
        target &= 0xFFFFFFFF
        key = (inviter, target)
        if key not in self._invites:
            return None
        self._invites.discard(key)
        if target in self._by_serial:
            return None
        party = self._by_serial.get(inviter)
        if party is None:
            party = Party(inviter, [inviter])
            self._by_serial[inviter] = party
        if not party.add(target):
            return None
        self._by_serial[target] = party
        return party

    def leave(self, serial: int) -> tuple[Party | None, bool]:
        serial &= 0xFFFFFFFF
        party = self._by_serial.get(serial)
        if party is None:
            return None, False
        party.remove(serial)
        del self._by_serial[serial]
        if serial == party.master:
            for member in party.members:
                self._by_serial.pop(member, None)
            return party, True
        return party, False

    def kick(self, master: int, target: int) -> Party | None:
        party = self.party_of(master)
        target &= 0xFFFFFFFF
        if party is None or party.master != (master & 0xFFFFFFFF):
            return None
        if target == party.master or not party.remove(target):
            return None
        self._by_serial.pop(target, None)
        return party

    def transfer(self, master: int, target: int) -> Party | None:
        party = self.party_of(master)
        target &= 0xFFFFFFFF
        if party is None or party.master != (master & 0xFFFFFFFF):
            return None
        if target not in party.members or target == party.master:
            return None
        party.master = target
        return party

    def clear(self) -> None:
        self._by_serial.clear()
        self._invites.clear()


__all__ = [
    "PARTY_PLAYER_MAX",
    "Party",
    "PartyMember",
    "PartyRegistry",
]
