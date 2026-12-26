"""WebSocket-to-TCP bridge matching the legacy ``ptwsbridge.cpp`` listener."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import logging
import struct

LOG = logging.getLogger("priston.server.wsbridge")

WS_GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
MAX_HEADER_SIZE = 8192
MAX_FRAME_SIZE = 16 * 1024 * 1024
READ_CHUNK = 65536


class WebSocketError(ValueError):
    def __init__(self, message: str, close_code: int = 1002) -> None:
        super().__init__(message)
        self.close_code = close_code


def websocket_accept(key: str) -> str:
    digest = hashlib.sha1(
        (key + WS_GUID).encode("ascii"), usedforsecurity=False
    ).digest()
    return base64.b64encode(digest).decode("ascii")


def encode_frame(opcode: int, payload: bytes = b"") -> bytes:
    length = len(payload)
    header = bytearray([0x80 | (opcode & 0x0F)])
    if length < 126:
        header.append(length)
    elif length < 65536:
        header.append(126)
        header.extend(struct.pack(">H", length))
    else:
        header.append(127)
        header.extend(struct.pack(">Q", length))
    return bytes(header) + bytes(payload)


def close_frame(code: int = 1000, reason: str = "") -> bytes:
    return encode_frame(0x8, struct.pack(">H", code) + reason.encode("utf-8"))


def _parse_headers(data: bytes) -> tuple[str, dict[str, str]] | None:
    try:
        text = data.decode("latin-1")
    except UnicodeDecodeError:
        return None
    lines = text.split("\r\n")
    if not lines:
        return None
    headers: dict[str, str] = {}
    for line in lines[1:]:
        if not line or ":" not in line:
            continue
        name, value = line.split(":", 1)
        headers[name.strip().lower()] = value.strip()
    return lines[0], headers


class BufferedFrameReader:
    """Read masked/unmasked WebSocket frames from an asyncio stream."""

    def __init__(self, reader: asyncio.StreamReader, initial: bytes = b"") -> None:
        self.reader = reader
        self.buffer = bytearray(initial)
        self.max_frame_size = MAX_FRAME_SIZE

    async def _read_exact(self, size: int) -> bytes | None:
        while len(self.buffer) < size:
            chunk = await self.reader.read(max(READ_CHUNK, size - len(self.buffer)))
            if not chunk:
                if not self.buffer:
                    return None
                raise WebSocketError("truncated WebSocket frame", close_code=1002)
            self.buffer.extend(chunk)
        data = bytes(self.buffer[:size])
        del self.buffer[:size]
        return data

    async def read_frame(self) -> tuple[int, bytes] | None:
        raw = await self._read_exact(2)
        if raw is None:
            return None
        first, second = raw[0], raw[1]
        opcode = first & 0x0F
        masked = bool(second & 0x80)
        length = second & 0x7F
        if length == 126:
            ext = await self._read_exact(2)
            if ext is None:
                raise WebSocketError("truncated WebSocket length", close_code=1002)
            length = struct.unpack(">H", ext)[0]
        elif length == 127:
            ext = await self._read_exact(8)
            if ext is None:
                raise WebSocketError("truncated WebSocket length", close_code=1002)
            length = struct.unpack(">Q", ext)[0]
        if length > self.max_frame_size:
            raise WebSocketError("WebSocket frame too large", close_code=1009)
        if opcode >= 0x8 and length > 125:
            raise WebSocketError("invalid WebSocket control frame", close_code=1002)
        mask = b""
        if masked:
            mask = await self._read_exact(4)
            if mask is None:
                raise WebSocketError("truncated WebSocket mask", close_code=1002)
        payload = b""
        if length:
            payload = await self._read_exact(length)
            if payload is None:
                raise WebSocketError("truncated WebSocket payload", close_code=1002)
        if masked:
            unmasked = bytearray(payload)
            for index in range(len(unmasked)):
                unmasked[index] ^= mask[index & 3]
            payload = bytes(unmasked)
        return opcode, payload


class WebSocketBridge:
    """Loopback WebSocket listener forwarding binary messages to a TCP port."""

    def __init__(
        self,
        target_host: str,
        target_port: int,
        *,
        host: str = "127.0.0.1",
        port: int = 0,
        connect_timeout: float = 5.0,
        max_frame_size: int = MAX_FRAME_SIZE,
    ) -> None:
        self.target_host = target_host
        self.target_port = target_port
        self.host = host
        self.port = port
        self.bound_port = port
        self.connect_timeout = connect_timeout
        self.max_frame_size = max_frame_size
        self._server: asyncio.AbstractServer | None = None
        self._connections = 0

    @property
    def connections(self) -> int:
        return self._connections

    @property
    def is_serving(self) -> bool:
        return self._server is not None and self._server.is_serving()

    async def start(self) -> asyncio.AbstractServer:
        self._server = await asyncio.start_server(
            self._handle_client, self.host, self.port
        )
        sockets = self._server.sockets or []
        if sockets:
            self.bound_port = sockets[0].getsockname()[1]
            self.port = self.bound_port
        LOG.info(
            "WebSocket bridge listening on %s:%s -> %s:%s",
            self.host,
            self.bound_port,
            self.target_host,
            self.target_port,
        )
        return self._server

    async def close(self) -> None:
        if self._server is None:
            return
        self._server.close()
        await self._server.wait_closed()
        self._server = None

    async def _http_error(
        self, writer: asyncio.StreamWriter, status: str, text: str
    ) -> None:
        body = text.encode("utf-8")
        response = (
            f"HTTP/1.1 {status}\r\n"
            "Content-Type: text/plain\r\n"
            f"Content-Length: {len(body)}\r\n"
            "Connection: close\r\n\r\n"
        ).encode("ascii") + body
        writer.write(response)
        try:
            await writer.drain()
        except (ConnectionError, OSError):
            pass

    async def _read_request(
        self, reader: asyncio.StreamReader
    ) -> tuple[bytes, bytes] | None:
        data = bytearray()
        while b"\r\n\r\n" not in data:
            chunk = await reader.read(4096)
            if not chunk:
                return None
            data.extend(chunk)
            if len(data) > MAX_HEADER_SIZE:
                return None
        head, _, extra = bytes(data).partition(b"\r\n\r\n")
        return head, extra

    async def _handle_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        self._connections += 1
        tcp_writer: asyncio.StreamWriter | None = None
        try:
            request = await self._read_request(reader)
            if request is None:
                await self._http_error(
                    writer,
                    "431 Request Header Fields Too Large",
                    "Too large.",
                )
                return
            head, extra = request
            parsed = _parse_headers(head)
            if parsed is None:
                await self._http_error(writer, "400 Bad Request", "Bad Request")
                return
            _, headers = parsed
            upgrade = headers.get("upgrade", "").lower()
            key = headers.get("sec-websocket-key", "")
            if "websocket" not in upgrade or not key:
                await self._http_error(
                    writer,
                    "400 Bad Request",
                    "Priston Tale game server bridge: WebSocket connections only.",
                )
                return
            accept = websocket_accept(key)
            writer.write(
                (
                    "HTTP/1.1 101 Switching Protocols\r\n"
                    "Upgrade: websocket\r\n"
                    "Connection: Upgrade\r\n"
                    f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
                ).encode("ascii")
            )
            await writer.drain()

            try:
                tcp_reader, tcp_writer = await asyncio.wait_for(
                    asyncio.open_connection(self.target_host, self.target_port),
                    timeout=self.connect_timeout,
                )
            except (OSError, asyncio.TimeoutError):
                writer.write(close_frame(1011, "game server not running"))
                try:
                    await writer.drain()
                except (ConnectionError, OSError):
                    pass
                return
            try:
                sock = tcp_writer.get_extra_info("socket")
                if sock is not None:
                    import socket

                    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            except OSError:
                pass

            frame_reader = BufferedFrameReader(reader, extra)
            frame_reader.max_frame_size = self.max_frame_size

            async def client_to_tcp() -> None:
                while True:
                    frame = await frame_reader.read_frame()
                    if frame is None:
                        return
                    opcode, payload = frame
                    if opcode in (0x0, 0x1, 0x2):
                        if payload:
                            assert tcp_writer is not None
                            tcp_writer.write(payload)
                            await tcp_writer.drain()
                    elif opcode == 0x8:
                        writer.write(close_frame(1000))
                        try:
                            await writer.drain()
                        except (ConnectionError, OSError):
                            pass
                        return
                    elif opcode == 0x9:
                        writer.write(encode_frame(0x0A, payload))
                        await writer.drain()
                    elif opcode == 0x0A:
                        continue
                    else:
                        raise WebSocketError("unsupported WebSocket opcode")

            async def tcp_to_client() -> None:
                while True:
                    data = await tcp_reader.read(READ_CHUNK)
                    if not data:
                        writer.write(close_frame(1000))
                        try:
                            await writer.drain()
                        except (ConnectionError, OSError):
                            pass
                        return
                    writer.write(encode_frame(0x2, data))
                    await writer.drain()

            client_task = asyncio.create_task(client_to_tcp())
            tcp_task = asyncio.create_task(tcp_to_client())
            done, pending = await asyncio.wait(
                {client_task, tcp_task}, return_when=asyncio.FIRST_COMPLETED
            )
            for task in pending:
                task.cancel()
            if pending:
                await asyncio.gather(*pending, return_exceptions=True)
            for task in done:
                exc = task.exception()
                if exc is not None and not isinstance(exc, (ConnectionError, OSError)):
                    if isinstance(exc, WebSocketError):
                        try:
                            writer.write(close_frame(exc.close_code))
                            await writer.drain()
                        except (ConnectionError, OSError):
                            pass
                    elif not isinstance(exc, asyncio.CancelledError):
                        LOG.debug("bridge task failed: %s", exc)
        except WebSocketError as exc:
            try:
                writer.write(close_frame(exc.close_code))
                await writer.drain()
            except (ConnectionError, OSError):
                pass
        except (ConnectionError, OSError, asyncio.IncompleteReadError):
            pass
        finally:
            if tcp_writer is not None:
                tcp_writer.close()
                try:
                    await tcp_writer.wait_closed()
                except (ConnectionError, OSError):
                    pass
            writer.close()
            try:
                await writer.wait_closed()
            except (ConnectionError, OSError):
                pass
            self._connections -= 1


__all__ = [
    "BufferedFrameReader",
    "MAX_FRAME_SIZE",
    "MAX_HEADER_SIZE",
    "WS_GUID",
    "WebSocketBridge",
    "WebSocketError",
    "close_frame",
    "encode_frame",
    "websocket_accept",
]
