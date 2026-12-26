"""Autorização de administradores por conta, personagem, IP e nível.

O reconhecimento normal exige os três: ID de login da conta, nome do
personagem e IP de origem (exato ou CIDR). O login por chat (``/login admin``
e depois ``/password 123``) libera a conta quando conta e personagem batem
com uma entrada, ignorando o IP (útil pelo bridge WebSocket, que chega como
``127.0.0.1``), com nível mínimo 4. O nível de acesso vai de 1 a 5:

- 1: todos os jogadores (comandos básicos de ajuda);
- 2: logs/advertências e depuração (posição, informações);
- 3: moderador (lista de jogadores, avisos globais);
- 4: GM (dinheiro, experiência);
- 5: administrador (tudo).

Configurado em ``DataServer/admins.json``::

    {"admins": [{"account": "gm", "character": "GMHero",
                 "ip": "10.0.0.0/24", "level": 4}]}

Conexões pelo bridge WebSocket chegam ao servidor via localhost; nesse caso o
IP visto é ``127.0.0.1`` e a autorização por IP só vale para essa origem.
"""

from __future__ import annotations

import ipaddress
import json
from dataclasses import dataclass
from pathlib import Path

Address = ipaddress.IPv4Address | ipaddress.IPv6Address
Network = ipaddress.IPv4Network | ipaddress.IPv6Network

ACCESS_LEVEL_MIN = 1
ACCESS_LEVEL_MAX = 5
ACCESS_LEVEL_PLAYER = ACCESS_LEVEL_MIN
ADMIN_LOGIN_NAME = "admin"
ADMIN_LOGIN_PASSWORD = "123"
ADMIN_LOGIN_LEVEL = 4
ACCESS_LEVEL_NAMES = {
    1: "player",
    2: "debug",
    3: "moderator",
    4: "gm",
    5: "administrator",
}


def parse_address(value: str) -> Address | None:
    try:
        address = ipaddress.ip_address(value.strip())
    except ValueError:
        return None
    if (
        isinstance(address, ipaddress.IPv6Address)
        and address.ipv4_mapped is not None
    ):
        return address.ipv4_mapped
    return address


def parse_network(value: str) -> Network | None:
    try:
        return ipaddress.ip_network(value.strip(), strict=False)
    except ValueError:
        return None


def address_in_network(address: Address, network: Network) -> bool:
    if isinstance(network, ipaddress.IPv4Network) and isinstance(
        address, ipaddress.IPv6Address
    ):
        mapped = address.ipv4_mapped
        return mapped is not None and mapped in network
    if isinstance(network, ipaddress.IPv6Network) and isinstance(
        address, ipaddress.IPv4Address
    ):
        return ipaddress.IPv6Address(
            f"::ffff:{address}"
        ) in network
    return address in network


@dataclass(frozen=True)
class AdminEntry:
    account: str
    character: str
    network: Network
    level: int = ACCESS_LEVEL_PLAYER

    def __post_init__(self) -> None:
        if not ACCESS_LEVEL_MIN <= self.level <= ACCESS_LEVEL_MAX:
            raise ValueError("admin level must be 1..5")

    def matches_identity(self, account: str, character: str) -> bool:
        return (
            bool(account)
            and bool(character)
            and self.account.casefold() == account.casefold()
            and self.character.casefold() == character.casefold()
        )

    def matches(
        self, account: str, character: str, address: Address
    ) -> bool:
        return self.matches_identity(account, character) and address_in_network(
            address, self.network
        )

    def to_dict(self) -> dict[str, str | int]:
        return {
            "account": self.account,
            "character": self.character,
            "ip": str(self.network),
            "level": self.level,
        }


@dataclass(frozen=True)
class AdminPolicy:
    entries: tuple[AdminEntry, ...] = ()

    def __bool__(self) -> bool:
        return bool(self.entries)

    def level(
        self, account: str, character: str, remote_ip: str
    ) -> int:
        """Nível efetivo: 1 (todos) quando nada corresponde."""
        if not account or not character or not remote_ip:
            return ACCESS_LEVEL_PLAYER
        address = parse_address(remote_ip)
        if address is None:
            return ACCESS_LEVEL_PLAYER
        best = ACCESS_LEVEL_PLAYER
        for entry in self.entries:
            if entry.matches(account, character, address):
                best = max(best, entry.level)
        return best

    def identity_level(
        self, account: str, character: str
    ) -> int | None:
        """Maior level entre as entradas da conta+personagem, ignorando IP."""
        if not account or not character:
            return None
        best: int | None = None
        for entry in self.entries:
            if entry.matches_identity(account, character):
                best = entry.level if best is None else max(best, entry.level)
        return best

    def is_admin(
        self, account: str, character: str, remote_ip: str
    ) -> bool:
        return self.level(account, character, remote_ip) > (
            ACCESS_LEVEL_PLAYER
        )

    def to_dict(self) -> dict[str, object]:
        return {"admins": [entry.to_dict() for entry in self.entries]}

    @classmethod
    def from_dict(cls, data: object) -> AdminPolicy:
        if not isinstance(data, dict):
            raise ValueError("admin config must be an object")
        entries = data.get("admins", [])
        if not isinstance(entries, list):
            raise ValueError("admins must be a list")
        parsed: list[AdminEntry] = []
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                raise ValueError(f"admin[{index}] must be an object")
            account = entry.get("account")
            character = entry.get("character")
            network_value = entry.get("ip")
            level = entry.get("level")
            if not isinstance(account, str) or not account.strip():
                raise ValueError(f"admin[{index}] requires account")
            if not isinstance(character, str) or not character.strip():
                raise ValueError(f"admin[{index}] requires character")
            if not isinstance(network_value, str):
                raise ValueError(f"admin[{index}] requires ip")
            network = parse_network(network_value)
            if network is None:
                raise ValueError(f"admin[{index}] invalid ip")
            if (
                isinstance(level, bool)
                or not isinstance(level, int)
                or not ACCESS_LEVEL_MIN <= level <= ACCESS_LEVEL_MAX
            ):
                raise ValueError(f"admin[{index}] level must be 1..5")
            parsed.append(
                AdminEntry(
                    account=account.strip(),
                    character=character.strip(),
                    network=network,
                    level=level,
                )
            )
        return cls(tuple(parsed))


def load_admin_policy(path: str | Path) -> AdminPolicy:
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    return AdminPolicy.from_dict(data)


__all__ = [
    "ACCESS_LEVEL_MAX",
    "ACCESS_LEVEL_MIN",
    "ACCESS_LEVEL_NAMES",
    "ACCESS_LEVEL_PLAYER",
    "ADMIN_LOGIN_LEVEL",
    "ADMIN_LOGIN_NAME",
    "ADMIN_LOGIN_PASSWORD",
    "AdminEntry",
    "AdminPolicy",
    "address_in_network",
    "load_admin_policy",
    "parse_address",
    "parse_network",
]
