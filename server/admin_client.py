"""Loopback admin client for the local game server.

The web monitor uses this to run admin chat commands "as" an admin
character. It performs the same handshake the game client performs: connect,
log in with the admin account, enter the world as the admin character and
then send a single chat command, collecting the server's replies for a short
window. The connection is closed right afterwards.

Credentials are resolved from (first match wins):

1. an explicit ``credentials`` argument (used by tests);
2. the ``PT_ADMIN_USER`` / ``PT_ADMIN_PASSWORD`` / ``PT_ADMIN_CHARACTER``
   environment variables;
3. a JSON file (``admin_client.json`` next to the server's data root, or the
   path in ``PT_ADMIN_CLIENT`` / ``--admin-client``) with
   ``{"account": str, "password": str, "character": str}``.

If no credentials are configured the monitor reports a clear error instead of
silently failing. Keep the credentials file readable only by the user running
the monitor; it grants the same admin powers as the in-game admin character.
"""

from __future__ import annotations

import json
import os
import random
import socket
import struct
import time
from dataclasses import dataclass
from pathlib import Path

from .protocol import (
    SM_TRANSCODE_CHATMESSAGE,
    SM_TRANSCODE_CONNECTED,
    SM_TRANSCODE_ID_GETUSERINFO,
    SM_TRANSCODE_ID_SETUSERINFO,
    pack_chat_message,
    pack_char_command2,
    pack_player_info,
    split_packets,
)

MAX_BUFFER = 4 << 20
MAX_PACKET = 1 << 20


class AdminClientError(Exception):
    """Raised when the admin command could not be delivered or read back."""


@dataclass(frozen=True)
class AdminCredentials:
    account: str
    password: str
    character: str


def default_credentials_path(data_root: Path | None) -> Path | None:
    """Conventional location: ``admin_client.json`` next to the server data root."""
    if data_root is None:
        return None
    return Path(data_root) / "admin_client.json"


def load_admin_credentials(
    env: dict[str, str] | None = None,
    file_path: Path | str | None = None,
    data_root: Path | str | None = None,
):
    """Resolve admin credentials from argv-like env vars and/or a JSON file."""
    env = os.environ if env is None else env
    user = (env.get("PT_ADMIN_USER") or "").strip()
    password = env.get("PT_ADMIN_PASSWORD") or ""
    character = (env.get("PT_ADMIN_CHARACTER") or "").strip()
    if user and password and character:
        return AdminCredentials(user, password, character)
    candidates: list[Path] = []
    explicit = file_path or env.get("PT_ADMIN_CLIENT")
    if explicit:
        candidates.append(Path(explicit))
    default = default_credentials_path(Path(data_root) if data_root else None)
    if default is not None:
        candidates.append(default)
    for candidate in candidates:
        try:
            data = json.loads(candidate.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        account = str(data.get("account") or "").strip()
        passwd = str(data.get("password") or "")
        char = str(data.get("character") or "").strip()
        if account and passwd and char:
            return AdminCredentials(account, passwd, char)
    return None


def _packet_code(packet: bytes) -> int:
    return struct.unpack_from("<i", packet, 4)[0] & 0xFFFFFFFF


def _recv_until(sock, *, want, timeout, collect):
    """Read packets until ``want`` arrives (or the timeout expires).

    With ``want=None`` this returns as soon as the first packet arrives
    (used for the server greeting).
    """
    deadline = time.monotonic() + timeout
    buffer = bytearray()
    found = want is None
    while time.monotonic() < deadline:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        sock.settimeout(min(0.2, remaining))
        try:
            chunk = sock.recv(65536)
        except socket.timeout:
            continue
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > MAX_BUFFER:
            raise AdminClientError("server sent too much data")
        packets, rest = split_packets(bytes(buffer), max_packet_size=MAX_PACKET)
        buffer = bytearray(rest)
        for packet in packets:
            try:
                collect(packet)
            except Exception:  # noqa: BLE001 - keep reading the stream
                pass
            if want is None or _packet_code(packet) == want:
                return True
    return found


def _drain(sock, seconds: float, collect) -> None:
    """Read whatever arrives for ``seconds`` seconds, feeding ``collect``."""
    deadline = time.monotonic() + seconds
    buffer = bytearray()
    while time.monotonic() < deadline:
        remaining = deadline - time.monotonic()
        sock.settimeout(min(0.1, remaining))
        try:
            chunk = sock.recv(65536)
        except socket.timeout:
            continue
        if not chunk:
            break
        buffer.extend(chunk)
        if len(buffer) > MAX_BUFFER:
            break
        packets, rest = split_packets(bytes(buffer), max_packet_size=MAX_PACKET)
        buffer = bytearray(rest)
        for packet in packets:
            collect(packet)


def _server_chat_text(packet: bytes):
    if len(packet) < 13:
        return None
    size, code, _dw_ip = struct.unpack_from("<iii", packet, 0)
    if code & 0xFFFFFFFF != SM_TRANSCODE_CHATMESSAGE:
        return None
    end = min(size, len(packet))
    return packet[12:end].split(b"\x00", 1)[0].decode("utf-8", errors="replace")



def run_admin_command(
    host: str,
    port: int,
    command: str,
    credentials: AdminCredentials,
    *,
    timeout: float = 3.0,
    settle: float = 0.8,
) -> dict:
    """Log in as the admin character, send ``command`` and return the replies.

    Returns ``{"ok": True, "lines": [...]}``; raises :class:`AdminClientError`
    with a human-readable message when the server cannot be reached or the
    command cannot be delivered.
    """
    command = command.strip()
    if not command:
        raise AdminClientError("empty command")
    # Commands without a leading slash would be broadcast to every player as
    # ordinary chat; force command semantics unless it is an admin directive.
    first = command.split(maxsplit=1)[0].casefold()
    if not command.startswith("/") and first not in ("admin", "gm"):
        command = "/" + command
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
    except OSError as exc:
        raise AdminClientError(
            f"cannot reach the game server at {host}:{port}: {exc}"
        ) from exc
    try:
        sock.settimeout(timeout)
        # 1) Server greeting.
        _recv_until(sock, want=None, timeout=min(1.0, timeout), collect=lambda packet: None)
        # 2) Log in with the admin account.
        sock.sendall(
            pack_char_command2(
                SM_TRANSCODE_ID_GETUSERINFO,
                user_id=credentials.account,
                name=credentials.password,
            )
        )
        logged_in = _recv_until(
            sock,
            want=SM_TRANSCODE_ID_SETUSERINFO,
            timeout=timeout,
            collect=lambda packet: None,
        )
        if not logged_in:
            raise AdminClientError(
                "login rejected: check the admin account credentials"
            )
        # 3) Enter the world as the admin character.
        # A high, otherwise unused serial keeps the session independent of any
        # real player; the server releases it on disconnect.
        serial = random.SystemRandom().randrange(0x10000000, 0x6FFFFFFF)
        sock.sendall(
            pack_player_info(
                name=credentials.character,
                serial=serial,
                level=1,
            )
        )
        connected = _recv_until(
            sock,
            want=SM_TRANSCODE_CONNECTED,
            timeout=timeout,
            collect=lambda packet: None,
        )
        if not connected:
            raise AdminClientError(
                f"character '{credentials.character}' was rejected "
                "(it must belong to the admin account)"
            )
        # 4) Send the command and collect the server's chat replies.
        lines: list[str] = []

        def collect(packet: bytes) -> None:
            text = _server_chat_text(packet)
            if text:
                lines.append(text)

        sock.sendall(pack_chat_message(SM_TRANSCODE_CHATMESSAGE, command))
        _drain(sock, settle, collect)
        return {"ok": True, "lines": lines, "command": command}
    except socket.timeout as exc:
        raise AdminClientError(f"timed out talking to the game server: {exc}") from exc
    finally:
        try:
            sock.close()
        except OSError:
            pass
