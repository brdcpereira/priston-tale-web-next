from __future__ import annotations

import struct
from dataclasses import dataclass

from .compression import decode_compress, encode_compress
from .protocol import ProtocolError

WAREHOUSE_ITEM_MAX = 100
WAREHOUSE_ITEM_SIZE = 788
WAREHOUSE_SIZE = 78816
WAREHOUSE_PACKET_HEADER_SIZE = 48
WAREHOUSE_PACKET_SIZE = 79104
WAREHOUSE_DATA_MAX = WAREHOUSE_PACKET_SIZE - WAREHOUSE_PACKET_HEADER_SIZE
WAREHOUSE_MONEY_OFFSET = WAREHOUSE_ITEM_MAX * WAREHOUSE_ITEM_SIZE
WAREHOUSE_WEIGHT_OFFSET = WAREHOUSE_MONEY_OFFSET + 4
WAREHOUSE_BUY_AREA_OFFSET = WAREHOUSE_WEIGHT_OFFSET + 4
WAREHOUSE_FAKE_MONEY_OFFSET = WAREHOUSE_BUY_AREA_OFFSET + 4
WAREHOUSE_BASE_MONEY = 2023
WAREHOUSE_VERSION = 1
SM_TRANSCODE_WAREHOUSE = 0x48470047
SM_TRANSCODE_OPEN_WAREHOUSE = 0x48470048

ITEM_FLAG_OFFSET = 204
ITEM_HEAD_OFFSET = 260
ITEM_CHECKSUM_OFFSET = 272
ITEM_CODE_OFFSET = 280
ITEM_NAME_OFFSET = 284
ITEM_NAME_SIZE = 32
ITEM_WEIGHT_OFFSET = 316
ITEM_PRICE_OFFSET = 320

_PACKET = struct.Struct("<2iI2H2i5Ii")


@dataclass(frozen=True)
class WarehouseItem:
    index: int
    code: int
    head: int
    checksum: int
    name: str
    weight: int
    price: int


def empty_warehouse() -> bytes:
    return b"\x00" * WAREHOUSE_SIZE


def warehouse_checksum(data: bytes) -> int:
    total = 0
    for index, value in enumerate(data[:WAREHOUSE_SIZE]):
        signed = value if value < 0x80 else value - 0x100
        total = (total + signed * (index + 1)) & 0xFFFFFFFF
    return total


def warehouse_money(data: bytes) -> int:
    if len(data) < WAREHOUSE_MONEY_OFFSET + 4:
        raise ProtocolError("warehouse too short")
    return struct.unpack_from("<i", data, WAREHOUSE_MONEY_OFFSET)[0]


def find_free_warehouse_slot(data: bytes) -> int | None:
    if len(data) < WAREHOUSE_SIZE:
        raise ProtocolError("warehouse too short")
    for index in range(WAREHOUSE_ITEM_MAX):
        offset = index * WAREHOUSE_ITEM_SIZE
        if not struct.unpack_from("<i", data, offset + ITEM_FLAG_OFFSET)[0]:
            return index
    return None


def add_warehouse_item(
    data: bytes,
    *,
    code: int,
    head: int,
    checksum: int,
    name: str,
    weight: int,
    price: int,
) -> tuple[bytes, int] | None:
    index = find_free_warehouse_slot(data)
    if index is None:
        return None
    result = bytearray(data)
    offset = index * WAREHOUSE_ITEM_SIZE
    result[offset : offset + WAREHOUSE_ITEM_SIZE] = b"\x00" * WAREHOUSE_ITEM_SIZE
    struct.pack_into("<i", result, offset + ITEM_FLAG_OFFSET, 1)
    struct.pack_into("<I", result, offset + ITEM_HEAD_OFFSET, head & 0xFFFFFFFF)
    struct.pack_into(
        "<I", result, offset + ITEM_CHECKSUM_OFFSET, checksum & 0xFFFFFFFF
    )
    struct.pack_into("<I", result, offset + ITEM_CODE_OFFSET, code & 0xFFFFFFFF)
    raw_name = (name or "").encode("utf-8")[: ITEM_NAME_SIZE - 1]
    result[
        offset + ITEM_NAME_OFFSET : offset + ITEM_NAME_OFFSET + ITEM_NAME_SIZE
    ] = b"\x00" * ITEM_NAME_SIZE
    result[
        offset + ITEM_NAME_OFFSET : offset + ITEM_NAME_OFFSET + len(raw_name)
    ] = raw_name
    struct.pack_into("<i", result, offset + ITEM_WEIGHT_OFFSET, int(weight))
    struct.pack_into("<i", result, offset + ITEM_PRICE_OFFSET, int(price))
    return bytes(result), index


def remove_warehouse_item(
    data: bytes, index: int
) -> tuple[bytes, WarehouseItem] | None:
    if len(data) < WAREHOUSE_SIZE:
        raise ProtocolError("warehouse too short")
    if not 0 <= index < WAREHOUSE_ITEM_MAX:
        return None
    for item in parse_warehouse_items(data):
        if item.index != index:
            continue
        result = bytearray(data)
        offset = index * WAREHOUSE_ITEM_SIZE
        result[offset : offset + WAREHOUSE_ITEM_SIZE] = (
            b"\x00" * WAREHOUSE_ITEM_SIZE
        )
        return bytes(result), item
    return None


def set_warehouse_money(data: bytes, amount: int) -> bytes:
    if len(data) < WAREHOUSE_SIZE:
        raise ProtocolError("warehouse too short")
    result = bytearray(data)
    struct.pack_into("<i", result, WAREHOUSE_MONEY_OFFSET, int(amount))
    return bytes(result)


def parse_warehouse_items(data: bytes) -> tuple[WarehouseItem, ...]:
    if len(data) < WAREHOUSE_SIZE:
        raise ProtocolError("warehouse too short")
    items = []
    for index in range(WAREHOUSE_ITEM_MAX):
        offset = index * WAREHOUSE_ITEM_SIZE
        if not struct.unpack_from("<i", data, offset + ITEM_FLAG_OFFSET)[0]:
            continue
        name = data[
            offset + ITEM_NAME_OFFSET : offset + ITEM_NAME_OFFSET + ITEM_NAME_SIZE
        ].split(b"\x00", 1)[0]
        items.append(
            WarehouseItem(
                index=index,
                code=struct.unpack_from("<I", data, offset + ITEM_CODE_OFFSET)[0],
                head=struct.unpack_from("<I", data, offset + ITEM_HEAD_OFFSET)[0],
                checksum=struct.unpack_from(
                    "<I", data, offset + ITEM_CHECKSUM_OFFSET
                )[0],
                name=name.decode("utf-8", "replace"),
                weight=struct.unpack_from("<i", data, offset + ITEM_WEIGHT_OFFSET)[0],
                price=struct.unpack_from("<i", data, offset + ITEM_PRICE_OFFSET)[0],
            )
        )
    return tuple(items)


def pack_new_warehouse_packet() -> bytes:
    """A character with no warehouse yet: DataSize 0 makes the client start one.

    It keeps money + 2023 and weight + 197 and subtracts them when drawing, so
    a zero-filled warehouse showed negative gold and weight.
    """
    return _PACKET.pack(
        WAREHOUSE_PACKET_HEADER_SIZE, SM_TRANSCODE_WAREHOUSE, 0,
        WAREHOUSE_VERSION, 0, 0, 0, 0, 0, 0, 0, 0, 0,
    )


def pack_warehouse_packet(
    data: bytes,
    *,
    warehouse_money: int = 0,
    user_money: int = 0,
    version: int = WAREHOUSE_VERSION,
) -> bytes:
    if len(data) != WAREHOUSE_SIZE:
        raise ValueError("invalid warehouse size")
    compressed = encode_compress(data, dest_size=WAREHOUSE_DATA_MAX)
    checksum = warehouse_checksum(data)
    return (
        _PACKET.pack(
            WAREHOUSE_PACKET_HEADER_SIZE + len(compressed),
            SM_TRANSCODE_WAREHOUSE,
            checksum,
            version,
            0,
            warehouse_money,
            user_money,
            0,
            0,
            0,
            0,
            0,
            len(compressed),
        )
        + compressed
    )


@dataclass(frozen=True)
class WarehousePacket:
    data: bytes
    checksum: int
    warehouse_money: int
    user_money: int
    version: int

    def summary(self) -> dict[str, int]:
        """Return item and money totals for this warehouse packet."""
        items = parse_warehouse_items(self.data)
        return {
            "items": len(items),
            "weight": sum(item.weight for item in items),
            "price": sum(item.price for item in items),
            "warehouse_money": self.warehouse_money,
            "user_money": self.user_money,
            "total_money": self.warehouse_money + self.user_money,
        }


def unpack_warehouse_packet(packet: bytes) -> WarehousePacket:
    if len(packet) < WAREHOUSE_PACKET_HEADER_SIZE:
        raise ProtocolError("warehouse packet too short")
    (
        size,
        code,
        checksum,
        version,
        _,
        warehouse_money,
        user_money,
        *_temp,
        data_size,
    ) = _PACKET.unpack_from(packet, 0)
    if code != SM_TRANSCODE_WAREHOUSE:
        raise ProtocolError("warehouse packet invalid code")
    if data_size < 0 or WAREHOUSE_PACKET_HEADER_SIZE + data_size > len(packet):
        raise ProtocolError("warehouse packet invalid data size")
    if size != WAREHOUSE_PACKET_HEADER_SIZE + data_size:
        raise ProtocolError("warehouse packet invalid size")
    try:
        data, _ = decode_compress(
            packet[
                WAREHOUSE_PACKET_HEADER_SIZE : WAREHOUSE_PACKET_HEADER_SIZE
                + data_size
            ],
            WAREHOUSE_SIZE,
        )
    except ValueError as error:
        raise ProtocolError("warehouse data invalid") from error
    if len(data) != WAREHOUSE_SIZE:
        raise ProtocolError("warehouse data too short")
    if warehouse_checksum(data) != checksum:
        raise ProtocolError("warehouse checksum mismatch")
    return WarehousePacket(
        data, checksum, warehouse_money, user_money, version
    )


__all__ = [
    "SM_TRANSCODE_OPEN_WAREHOUSE",
    "SM_TRANSCODE_WAREHOUSE",
    "WAREHOUSE_DATA_MAX",
    "WAREHOUSE_ITEM_MAX",
    "WAREHOUSE_ITEM_SIZE",
    "WAREHOUSE_PACKET_HEADER_SIZE",
    "WAREHOUSE_SIZE",
    "WarehouseItem",
    "WarehousePacket",
    "add_warehouse_item",
    "empty_warehouse",
    "find_free_warehouse_slot",
    "pack_warehouse_packet",
    "parse_warehouse_items",
    "remove_warehouse_item",
    "set_warehouse_money",
    "unpack_warehouse_packet",
    "warehouse_checksum",
    "warehouse_money",
]
