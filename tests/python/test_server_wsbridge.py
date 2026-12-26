import asyncio
import base64
import hashlib
import os
import socket
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from server import protocol as p  # noqa: E402
from server.app import PristonServer  # noqa: E402
from server.config import ServerConfig  # noqa: E402
from server.storage import GameStorage  # noqa: E402
from server.wsbridge import (  # noqa: E402
    BufferedFrameReader,
    WebSocketBridge,
    WebSocketError,
    close_frame,
    encode_frame,
    websocket_accept,
)


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def client_frame(opcode: int, payload: bytes = b"") -> bytes:
    mask = b"\x11\x22\x33\x44"
    length = len(payload)
    header = bytearray([0x80 | opcode])
    if length < 126:
        header.append(0x80 | length)
    elif length < 65536:
        header.append(0x80 | 126)
        header.extend(struct.pack(">H", length))
    else:
        header.append(0x80 | 127)
        header.extend(struct.pack(">Q", length))
    masked = bytes(value ^ mask[i & 3] for i, value in enumerate(payload))
    return bytes(header) + mask + masked


async def ws_handshake(port: int, path="/ws.ashx?port=10007", key=None):
    key = key or base64.b64encode(os.urandom(16)).decode()
    reader, writer = await asyncio.open_connection("127.0.0.1", port)
    request = (
        f"GET {path} HTTP/1.1\r\n"
        "Host: localhost\r\n"
        "Upgrade: websocket\r\n"
        "Connection: Upgrade\r\n"
        f"Sec-WebSocket-Key: {key}\r\n"
        "Sec-WebSocket-Version: 13\r\n\r\n"
    ).encode("ascii")
    writer.write(request)
    await writer.drain()
    head = await reader.readuntil(b"\r\n\r\n")
    return reader, writer, head, key


async def read_frames_until(
    frame_reader: BufferedFrameReader, predicate, timeout=2.0
):
    frames = []

    async def loop():
        while True:
            frame = await frame_reader.read_frame()
            if frame is None:
                return
            frames.append(frame)
            if predicate(frames):
                return

    await asyncio.wait_for(loop(), timeout)
    return frames


async def collect_packets(frame_reader, buffer, expected_count, timeout=2.0):
    packets = []

    async def loop():
        nonlocal buffer
        while len(packets) < expected_count:
            frame = await frame_reader.read_frame()
            if frame is None:
                break
            opcode, payload = frame
            if opcode != 0x2:
                continue
            buffer += payload
            new_packets, buffer = p.split_packets(buffer)
            packets.extend(new_packets)

    await asyncio.wait_for(loop(), timeout)
    return packets, buffer


class WebSocketFrameUnitTests(unittest.TestCase):
    def test_accept_key_rfc_vector(self):
        self.assertEqual(
            websocket_accept("dGhlIHNhbXBsZSBub25jZQ=="),
            "s3pPLMBiTxaQ9kYGzzhZRbK+xOo=",
        )

    def test_encode_frame_lengths(self):
        self.assertEqual(encode_frame(0x2, b""), b"\x82\x00")
        self.assertEqual(encode_frame(0x2, b"a" * 125)[:2], b"\x82\x7d")
        self.assertEqual(
            encode_frame(0x2, b"a" * 126)[:4], b"\x82\x7e\x00\x7e"
        )
        big = encode_frame(0x2, b"a" * 65536)
        self.assertEqual(big[:10], b"\x82\x7f" + struct.pack(">Q", 65536))
        self.assertEqual(close_frame(1000), b"\x88\x02\x03\xe8")


class BufferedFrameReaderTests(unittest.IsolatedAsyncioTestCase):
    async def read_one(self, data: bytes, **kwargs):
        reader = asyncio.StreamReader()
        reader.feed_data(data)
        reader.feed_eof()
        frame_reader = BufferedFrameReader(reader, **kwargs)
        return await frame_reader.read_frame()

    async def test_read_unmasked_and_masked_frames(self):
        self.assertEqual(
            await self.read_one(encode_frame(0x2, b"hello")), (0x2, b"hello")
        )
        self.assertEqual(
            await self.read_one(client_frame(0x2, b"hello")), (0x2, b"hello")
        )
        payload = b"x" * 200
        self.assertEqual(
            await self.read_one(client_frame(0x2, payload)), (0x2, payload)
        )
        big = b"y" * 65536
        self.assertEqual(
            await self.read_one(client_frame(0x2, big)), (0x2, big)
        )

    async def test_initial_buffer_and_multiple_frames(self):
        reader = asyncio.StreamReader()
        data = client_frame(0x2, b"one") + client_frame(0x9, b"two")
        reader.feed_data(data)
        reader.feed_eof()
        frame_reader = BufferedFrameReader(reader)
        self.assertEqual(await frame_reader.read_frame(), (0x2, b"one"))
        self.assertEqual(await frame_reader.read_frame(), (0x9, b"two"))
        self.assertIsNone(await frame_reader.read_frame())

    async def test_frame_errors(self):
        reader = asyncio.StreamReader()
        reader.feed_data(b"\x82")
        reader.feed_eof()
        with self.assertRaises(WebSocketError) as ctx:
            await BufferedFrameReader(reader).read_frame()
        self.assertEqual(ctx.exception.close_code, 1002)

        oversized = encode_frame(0x2, b"x" * 101)
        reader = asyncio.StreamReader()
        reader.feed_data(oversized)
        reader.feed_eof()
        frame_reader = BufferedFrameReader(reader)
        frame_reader.max_frame_size = 100
        with self.assertRaises(WebSocketError) as ctx:
            await frame_reader.read_frame()
        self.assertEqual(ctx.exception.close_code, 1009)

        control = encode_frame(0x9, b"x" * 126)
        reader = asyncio.StreamReader()
        reader.feed_data(control)
        reader.feed_eof()
        with self.assertRaises(WebSocketError) as ctx:
            await BufferedFrameReader(reader).read_frame()
        self.assertEqual(ctx.exception.close_code, 1002)


class WebSocketBridgeTests(unittest.IsolatedAsyncioTestCase):
    async def test_bridge_http_errors(self):
        target_port = free_port()
        bridge = WebSocketBridge("127.0.0.1", target_port, port=0)
        await bridge.start()
        try:
            reader, writer = await asyncio.open_connection(
                "127.0.0.1", bridge.bound_port
            )
            writer.write(b"GET /ws.ashx HTTP/1.1\r\nHost: x\r\n\r\n")
            await writer.drain()
            response = await asyncio.wait_for(reader.read(), 2)
            self.assertTrue(response.startswith(b"HTTP/1.1 400 Bad Request"))
            self.assertIn(b"WebSocket connections only", response)
            writer.close()
            await writer.wait_closed()

            reader, writer = await asyncio.open_connection(
                "127.0.0.1", bridge.bound_port
            )
            writer.write(b"GET / HTTP/1.1\r\nX-Large: " + b"a" * 9000)
            await writer.drain()
            response = await asyncio.wait_for(reader.read(), 2)
            self.assertTrue(
                response.startswith(
                    b"HTTP/1.1 431 Request Header Fields Too Large"
                )
            )
            writer.close()
            await writer.wait_closed()
        finally:
            await bridge.close()
            self.assertFalse(bridge.is_serving)

    async def test_bridge_target_unavailable_sends_close_1011(self):
        bridge = WebSocketBridge("127.0.0.1", free_port(), port=0)
        await bridge.start()
        try:
            reader, writer, head, _ = await ws_handshake(bridge.bound_port)
            self.assertTrue(head.startswith(b"HTTP/1.1 101"))
            frame_reader = BufferedFrameReader(reader)
            frame = await asyncio.wait_for(frame_reader.read_frame(), 2)
            self.assertIsNotNone(frame)
            opcode, payload = frame
            self.assertEqual(opcode, 0x8)
            self.assertEqual(struct.unpack(">H", payload[:2])[0], 1011)
            self.assertEqual(payload[2:], b"game server not running")
            writer.close()
            await writer.wait_closed()
        finally:
            await bridge.close()

    async def test_bridge_frame_too_large_closes(self):
        class Dummy:
            def __init__(self):
                self.server = None
                self.clients = []

            async def handler(self, reader, writer):
                self.clients.append(writer)
                try:
                    while await reader.read(1024):
                        pass
                finally:
                    writer.close()

        dummy = Dummy()
        dummy.server = await asyncio.start_server(
            dummy.handler, "127.0.0.1", 0
        )
        target_port = dummy.server.sockets[0].getsockname()[1]
        bridge = WebSocketBridge(
            "127.0.0.1", target_port, port=0, max_frame_size=100
        )
        await bridge.start()
        try:
            reader, writer, _, _ = await ws_handshake(bridge.bound_port)
            writer.write(client_frame(0x2, b"x" * 101))
            await writer.drain()
            frame_reader = BufferedFrameReader(reader)
            frame = await asyncio.wait_for(frame_reader.read_frame(), 2)
            self.assertEqual(frame, (0x8, struct.pack(">H", 1009)))
            writer.close()
            await writer.wait_closed()
        finally:
            await bridge.close()
            dummy.server.close()
            await dummy.server.wait_closed()
            for writer in dummy.clients:
                writer.close()

    async def test_bridge_ping_pong_and_forwarding(self):
        received = []

        async def echo(reader, writer):
            data = await reader.read(1024)
            received.append(data)
            if data:
                writer.write(data)
                await writer.drain()
            writer.close()

        server = await asyncio.start_server(echo, "127.0.0.1", 0)
        target_port = server.sockets[0].getsockname()[1]
        bridge = WebSocketBridge("127.0.0.1", target_port, port=0)
        await bridge.start()
        try:
            reader, writer, head, _ = await ws_handshake(bridge.bound_port)
            self.assertTrue(head.startswith(b"HTTP/1.1 101"))
            frame_reader = BufferedFrameReader(reader)
            writer.write(client_frame(0x9, b"ping"))
            await writer.drain()
            pong = await asyncio.wait_for(frame_reader.read_frame(), 2)
            self.assertEqual(pong, (0x0A, b"ping"))

            writer.write(client_frame(0x2, b"hello"))
            await writer.drain()
            data_frame = await asyncio.wait_for(frame_reader.read_frame(), 2)
            self.assertEqual(data_frame, (0x2, b"hello"))
            self.assertEqual(received, [b"hello"])
            writer.write(client_frame(0x8, struct.pack(">H", 1000)))
            await writer.drain()
            close = await asyncio.wait_for(frame_reader.read_frame(), 2)
            self.assertEqual(close, (0x8, struct.pack(">H", 1000)))
            writer.close()
            await writer.wait_closed()
        finally:
            await bridge.close()
            server.close()
            await server.wait_closed()


class BridgeWithPristonServerTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.storage = GameStorage(self.root)
        self.config = ServerConfig()
        self.config.offline_mode = True
        self.config.offline_passwords = True
        self.server = PristonServer(
            self.config,
            self.storage,
            host="127.0.0.1",
            port=0,
            bridge_port=0,
            clock=lambda: 4242,
        )
        await self.server.start()

    async def asyncTearDown(self):
        await self.server.close()
        self._tmp.cleanup()

    async def test_properties_and_close(self):
        self.assertTrue(self.server.is_serving)
        self.assertTrue(self.server.is_bridge_serving)
        self.assertGreater(self.server.bridge_bound_port, 0)
        await self.server.close()
        self.assertFalse(self.server.is_serving)
        self.assertFalse(self.server.is_bridge_serving)
        await self.server.close()

    async def test_client_login_save_flow_through_bridge(self):
        port = self.server.bridge_bound_port
        assert port is not None
        reader, writer, head, key = await ws_handshake(port)
        self.assertTrue(head.startswith(b"HTTP/1.1 101"))
        expected_accept = websocket_accept(key).encode("ascii")
        self.assertIn(b"Sec-WebSocket-Accept: " + expected_accept, head)
        frame_reader = BufferedFrameReader(reader)
        greeting_packets, buffer = await collect_packets(
            frame_reader, b"", 1
        )
        self.assertEqual(len(greeting_packets), 1)
        greeting = p.unpack_command(greeting_packets[0])
        self.assertEqual(greeting.code, p.SM_TRANSCODE_VERSION)
        self.assertEqual(greeting.wparam, p.SERVER_LIMIT_VERSION)

        login = p.pack_char_command2(
            p.SM_TRANSCODE_ID_GETUSERINFO,
            user_id="player",
            name="secret",
        )
        # Split the login packet across two binary messages/frames.
        writer.write(
            client_frame(0x2, login[:10]) + client_frame(0x2, login[10:])
        )
        await writer.drain()
        packets, buffer = await collect_packets(frame_reader, buffer, 1)
        self.assertEqual(len(packets), 1)
        info = p.unpack_user_char_info(packets[0])
        self.assertEqual(info.user_id, "player")
        self.assertTrue(self.storage.account_path("player").exists())
        self.assertEqual(
            self.storage.password_dir.joinpath("player.pw").read_bytes(),
            b"8881CF923F7CDE7C",
        )

        insert = p.pack_char_command2(
            p.SM_TRANSCODE_INSRECORDDATA, name="Hero"
        )
        writer.write(client_frame(0x2, insert))
        await writer.drain()
        packets, buffer = await collect_packets(frame_reader, buffer, 1)
        command = p.unpack_char_command2(packets[0])
        self.assertEqual(command.wparam, 1)

        record = p.build_record(
            size=16384,
            name="Hero",
            level=15,
            money=321,
        )
        chunks = p.record_chunks(record)
        for index, chunk in enumerate(chunks):
            writer.write(client_frame(0x2, chunk.to_bytes()))
            if index == 0:
                writer.write(client_frame(0x9, b"still-here"))
            await writer.drain()
            if index == 0:
                frames = await read_frames_until(
                    frame_reader, lambda fs: any(op == 0x0A for op, _ in fs)
                )
                self.assertIn((0x0A, b"still-here"), frames)
        packets, buffer = await collect_packets(frame_reader, buffer, 1)
        self.assertEqual(len(packets), 1)
        result = p.unpack_command(packets[0])
        self.assertEqual(result.code, p.SM_TRANSCODE_RECORDRESULT)
        self.assertEqual(result.wparam, 1)
        stored_path = self.storage.record_path("Hero")
        header = p.parse_record_header(stored_path.read_bytes())
        self.assertEqual(header.level, 15)
        self.assertEqual(header.money, 321)
        self.assertEqual(header.save_time, 4242)

        writer.write(client_frame(0x8, struct.pack(">H", 1000)))
        await writer.drain()
        frame = await asyncio.wait_for(frame_reader.read_frame(), 2)
        self.assertEqual(frame, (0x8, struct.pack(">H", 1000)))
        writer.close()
        await writer.wait_closed()


class ServePyBridgeTests(unittest.IsolatedAsyncioTestCase):
    async def test_serve_py_websocket_handshake_and_proxy(self):
        serve_py = ROOT / "[project]" / "src" / "web" / "serve.py"
        if not serve_py.is_file():
            self.skipTest("serve.py not present")
        echo_writers = []

        async def echo(reader, writer):
            echo_writers.append(writer)
            try:
                while True:
                    data = await reader.read(1024)
                    if not data:
                        break
                    writer.write(data)
                    await writer.drain()
            finally:
                writer.close()

        tcp_server = await asyncio.start_server(echo, "127.0.0.1", 0)
        target_port = tcp_server.sockets[0].getsockname()[1]
        http_port = free_port()
        with tempfile.TemporaryDirectory() as tmp:
            env = dict(os.environ, PT_GAME_PORTS=str(target_port))
            process = subprocess.Popen(
                [sys.executable, str(serve_py), str(http_port), tmp],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=env,
            )
            try:
                deadline = asyncio.get_running_loop().time() + 5
                while True:
                    try:
                        reader, writer, head, key = await ws_handshake(
                            http_port, f"/ws.ashx?port={target_port}"
                        )
                        break
                    except (OSError, asyncio.IncompleteReadError):
                        if asyncio.get_running_loop().time() > deadline:
                            raise
                        await asyncio.sleep(0.05)
                self.assertTrue(head.startswith(b"HTTP/1.1 101"))
                self.assertIn(
                    b"Sec-WebSocket-Accept: "
                    + websocket_accept(key).encode("ascii"),
                    head,
                )
                frame_reader = BufferedFrameReader(reader)
                writer.write(client_frame(0x2, b"echo-me"))
                await writer.drain()
                frame = await asyncio.wait_for(
                    frame_reader.read_frame(), 2
                )
                self.assertEqual(frame, (0x2, b"echo-me"))
                writer.write(client_frame(0x8, struct.pack(">H", 1000)))
                await writer.drain()
                writer.close()
                await writer.wait_closed()

                # A port not allowed by PT_GAME_PORTS is refused with 403.
                reader, writer = await asyncio.open_connection(
                    "127.0.0.1", http_port
                )
                writer.write(
                    (
                        "GET /ws.ashx?port=1 HTTP/1.1\r\n"
                        "Host: localhost\r\n"
                        "Upgrade: websocket\r\n"
                        "Connection: Upgrade\r\n"
                        "Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\n"
                        "Sec-WebSocket-Version: 13\r\n\r\n"
                    ).encode("ascii")
                )
                await writer.drain()
                response = await asyncio.wait_for(reader.read(), 2)
                self.assertTrue(response.startswith(b"HTTP/1.1 403"))
                writer.close()
                await writer.wait_closed()
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)
                for writer in echo_writers:
                    writer.close()
                tcp_server.close()
                await tcp_server.wait_closed()


if __name__ == "__main__":
    unittest.main()
