from __future__ import annotations

import struct

DEFAULT_DEST_SIZE = 0x7FFFF


def decode_compress(data: bytes, count: int = DEFAULT_DEST_SIZE) -> tuple[bytes, int]:
    if len(data) < 4:
        raise ValueError("compressed data too short")
    size = struct.unpack_from("<i", data, 0)[0]
    if size < 4 or size > len(data):
        raise ValueError("invalid compressed size")
    counter = 4
    output = bytearray()
    while counter < size:
        token = data[counter]
        counter += 1
        length = token & 0x7F
        if token & 0x80:
            for _ in range(length):
                if len(output) >= count:
                    return bytes(output), counter
                output.append(0)
        else:
            for _ in range(length):
                if len(output) >= count:
                    return bytes(output), counter
                if counter >= size:
                    raise ValueError("compressed data truncated")
                output.append(data[counter])
                counter += 1
    return bytes(output), counter


def encode_compress(
    data: bytes, dest_size: int = DEFAULT_DEST_SIZE
) -> bytes:
    output = bytearray(4)
    counter = 0
    size = len(data)
    last = size - 1
    while counter < size and len(output) < dest_size:
        first = data[counter]
        second = data[counter + 1] if counter < last else first
        if first == 0 and second == 0:
            run = 0
            while (
                run < 0x7F
                and counter < size
                and data[counter] == 0
            ):
                counter += 1
                run += 1
            if len(output) >= dest_size:
                break
            output.append(run | 0x80)
        else:
            slot = len(output)
            output.append(0)
            run = 0
            while run < 0x7F:
                if counter >= size or len(output) >= dest_size:
                    break
                first = data[counter]
                second = data[counter + 1] if counter < last else first
                if first == 0 and second == 0:
                    break
                output.append(data[counter])
                counter += 1
                run += 1
            output[slot] = run
    struct.pack_into("<i", output, 0, len(output))
    return bytes(output)


__all__ = [
    "DEFAULT_DEST_SIZE",
    "decode_compress",
    "encode_compress",
]
