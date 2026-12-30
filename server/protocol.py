"""Binary protocol codecs compatible with the legacy Priston Tale client.

The legacy client/server use packed 32-bit structures.  All multi-byte
integers are little-endian.  Field order is the legacy ``LParam, WParam,
SParam, EParam`` order and is preserved deliberately.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field, replace
from typing import Iterable, Sequence

from .compression import decode_compress, encode_compress
from .party import PartyMember

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

TCP_SERVPORT = 10007
TRANS_SERVER_MAX = 8
SOCKET_BUFFER_SIZE = 8192
RECORD_CHUNK_SIZE = SOCKET_BUFFER_SIZE - 32  # TRANS_RECORD_LEN = 8160
SR_RECORD_DEFAULT_SIZE = 16384
SR_RECORD_MEMORY_SIZE = 24576
TRANS_RECORD_DATA_SIZE = 111376
SM_CHAR_INFO_SIZE = 464
CHAR_NAME_MAXLEN = 18
PLAY_CHAR_MAX = 6

# Character list packet sizes.
SM_TRANS_COMMAND_SIZE = 24
SM_TRANS_CHAR_COMMAND_SIZE = 52
SM_TRANS_CHAR_COMMAND2_SIZE = 84
SM_TRNAS_PLAYERINFO_SIZE = 504
TRANS_USINGITEM_SIZE = 332
TRANS_USINGITEM_MAX = 16
TRANS_USINGITEM_ENTRY_SIZE = 20
TRANS_USERCHAR_INFO_SIZE = 1484
TRANS_PLAYDATA_SIZE = 44
SM_PLAYDATA_SIZE = 40
SM_PLAYDATA_GROUP_HEADER_SIZE = 16
TRANS_PLAYBUFF_SIZE = 40
TRANS_PLAYDATA_MAX_BUFFS = 32
TRANS_PLAY_POS_SIZE = 28
TRANS_ATTACK_DAMAGE_SIZE = 92
TRANS_CHATMESSAGE_SIZE = 272
CHAT_MESSAGE_HEADER_SIZE = 8
CHAT_MESSAGE_MAX = 255
TRANS_TOTAL_EXPMONEY_SIZE = 44
TRANS_CLAN_WEB_HEADER_SIZE = 24
CLAN_WEB_DATA_MAX = 4000
TRANS_CLAN_WEB_SIZE = TRANS_CLAN_WEB_HEADER_SIZE + CLAN_WEB_DATA_MAX
TRANS_CLAN_MARK_HEADER_SIZE = 12
CLAN_MARK_FILE_SIZE = 3126
CLAN_MARK_DATA_MAX = CLAN_MARK_FILE_SIZE + 2
TRANS_CLAN_MARK_SIZE = TRANS_CLAN_MARK_HEADER_SIZE + CLAN_MARK_DATA_MAX

RECORD_CODE_OFFSET = 4
RECORD_HEADER_OFFSET = 8
RECORD_CHAR_INFO_OFFSET = 16
RECORD_GAME_SAVE_OFFSET = RECORD_CHAR_INFO_OFFSET + SM_CHAR_INFO_SIZE
RECORD_HEADER = b"RC 1.50"

# smCHAR_INFO offsets relative to the beginning of TRANS_RECORD_DATA.
CHAR_NAME_OFFSET = RECORD_CHAR_INFO_OFFSET + 0
CHAR_MODEL_OFFSET = RECORD_CHAR_INFO_OFFSET + 32
CHAR_MODEL2_OFFSET = RECORD_CHAR_INFO_OFFSET + 96
CHAR_OBJECT_SERIAL_OFFSET = RECORD_CHAR_INFO_OFFSET + 160
CHAR_JOB_OFFSET = RECORD_CHAR_INFO_OFFSET + 180
CHAR_LEVEL_OFFSET = RECORD_CHAR_INFO_OFFSET + 184
CHAR_EXP_OFFSET = RECORD_CHAR_INFO_OFFSET + 316
CHAR_NEXT_EXP_OFFSET = RECORD_CHAR_INFO_OFFSET + 320
CHAR_EXP_HIGH_OFFSET = RECORD_CHAR_INFO_OFFSET + 388
CHAR_STRENGTH_OFFSET = RECORD_CHAR_INFO_OFFSET + 188
CHAR_SPIRIT_OFFSET = RECORD_CHAR_INFO_OFFSET + 192
CHAR_TALENT_OFFSET = RECORD_CHAR_INFO_OFFSET + 196
CHAR_DEXTERITY_OFFSET = RECORD_CHAR_INFO_OFFSET + 200
CHAR_HEALTH_OFFSET = RECORD_CHAR_INFO_OFFSET + 204
CHAR_LIFE_OFFSET = RECORD_CHAR_INFO_OFFSET + 292
CHAR_MANA_OFFSET = RECORD_CHAR_INFO_OFFSET + 296
CHAR_STAMINA_OFFSET = RECORD_CHAR_INFO_OFFSET + 300
CHAR_WEIGHT_OFFSET = RECORD_CHAR_INFO_OFFSET + 256
CHAR_MONEY_OFFSET = RECORD_CHAR_INFO_OFFSET + 324
CHAR_POTION_SPACE_OFFSET = RECORD_CHAR_INFO_OFFSET + 348
CHAR_BROOD_OFFSET = RECORD_CHAR_INFO_OFFSET + 332
CHAR_STATE_POINT_OFFSET = RECORD_CHAR_INFO_OFFSET + 336
CHAR_CHKSUM_OFFSET = RECORD_GAME_SAVE_OFFSET + 24
CHAR_CLASS_CLAN_OFFSET = RECORD_CHAR_INFO_OFFSET + 164

# sGAME_SAVE_INFO offsets relative to the beginning of TRANS_RECORD_DATA.
SAVE_PLAY_STAGE_OFFSET = RECORD_GAME_SAVE_OFFSET + 4
SAVE_POS_X_OFFSET = RECORD_GAME_SAVE_OFFSET + 12
SAVE_POS_Z_OFFSET = RECORD_GAME_SAVE_OFFSET + 16
SAVE_LAST_MONEY_OFFSET = RECORD_GAME_SAVE_OFFSET + 20
SAVE_SAVE_TIME_OFFSET = RECORD_GAME_SAVE_OFFSET + 96
SAVE_SKILL_OFFSET = RECORD_GAME_SAVE_OFFSET + 28
RECORD_SKILL_COUNT = 16
SAVE_SKILL5_OFFSET = RECORD_GAME_SAVE_OFFSET + 376
RECORD_SKILL5_COUNT = 4
SAVE_BEGINNER_BUFF_OFFSET = RECORD_GAME_SAVE_OFFSET + 392
SAVE_XMAS_HAT_OFFSET = RECORD_GAME_SAVE_OFFSET + 412
SAVE_LEVEL_QUEST_LOG_OFFSET = RECORD_GAME_SAVE_OFFSET + 144
SKILL_POINT_MAX = 10

RECORD_ITEM_MAX = 200
RECORD_ITEM_SIZE = 548
RECORD_THROW_ITEMS_OFFSET = RECORD_GAME_SAVE_OFFSET + 512
THROW_ITEM_INFO_SIZE = 12
THROW_ITEM_INFO_MAX = 64
RECORD_THROW_ITEM_COUNT_OFFSET = (
    RECORD_THROW_ITEMS_OFFSET + THROW_ITEM_INFO_SIZE * THROW_ITEM_INFO_MAX
)
RECORD_ITEM_COUNT_OFFSET = RECORD_THROW_ITEM_COUNT_OFFSET + 4
RECORD_ITEM_SUB_START_OFFSET = RECORD_ITEM_COUNT_OFFSET + 4
RECORD_ITEM_DATA_SIZE_OFFSET = RECORD_ITEM_COUNT_OFFSET + 8
RECORD_ITEM_DATA_OFFSET = RECORD_ITEM_COUNT_OFFSET + 12

# smTRANSCODE_* values.
SM_TRANSCODE_SYSTEM = 0x48400000
SM_TRANSCODE_FAILCONNECT = 0x48470023
SM_TRANSCODE_PLAYERINFO = 0x48470020
SM_TRANSCODE_GETPLAYERINFO = 0x48470021
SM_TRANSCODE_CONNECTED = 0x48470080
SM_TRANSCODE_SET_BLACKLIST = 0x48470033
SM_TRANSCODE_USEITEM_CODE = 0x4847005B
SM_TRANSCODE_SHOP_ITEMLIST = 0x48470054
SM_TRANSCODE_SKILL_MENU = 0x48470045
SM_TRANSCODE_OPEN_CLANMENU = 0x48478A00
SM_TRANSCODE_PLAYITEM = 0x48470050
SM_TRANSCODE_PUTITEM = 0x48470052
SM_TRANSCODE_ITEM_EXPRESS = 0x48478A80
SM_TRANSCODE_THROWITEM = 0x48470053
SM_TRANSCODE_SAVETHROWITEM2 = 0x48470057
SM_TRANSCODE_GETITEM = 0x4847005A
SM_TRANSCODE_SAVETHROWMONEY = 0x48470056
SM_TRANSCODE_SHOPTITEM = 0x50320210
SM_TRANSCODE_SHOP_SELLITEM = 0x50320212
SM_TRANSCODE_ATTACK_DAMAGE = 0x50322000
SM_TRANSCODE_RANGE_DAMAGE = 0x50322010
SM_TRANSCODE_PROCESS_SKILL2 = 0x50320A30
SKILL_PLAY_ENERGY_SHIELD = 0x89
TRANS_RANGE_DAMAGE_HEAD = 96  # TRANS_SKIL_ATTACKDATA2 before its serials
SKILL_ATTACK_CHAR_MAX = 42
SM_TRANSCODE_DAMAGE_ENCODE_MEM = 0x50322F00
SM_TRANSCODE_DAMAGE_ENCODE_MEM2 = 0x50322EC0
SM_TRANSCODE_TRADEITEMS = 0x48470041
SM_TRANSCODE_TRADE_REQUST = 0x48470042
SM_TRANSCODE_TRADE_ITEMKEY = 0x48470043
SM_TRANSCODE_TRADE_READYITEM = 0x48470044
SM_TRANSCODE_PREMIUMITEM_INIT = 0x50326004
SM_TRANSCODE_GM_DECKOUT = 0x50326012
SM_TRANSCODE_BEGINNER_BUFF = 0x50326014
SM_TRANSCODE_XMAS_HAT = 0x50326015
SM_TRANSCODE_PARTY_POTION = 0x484700D0
SM_TRANSCODE_PARTY_UPDATE = 0x484700A0
SM_TRANSCODE_PARTY_REQUEST = 0x484700A1
SM_TRANSCODE_PARTY_JOIN = 0x484700A2
SM_TRANSCODE_PARTY_PLAYUPDATE = 0x484700A3
SM_TRANSCODE_PARTY_RELEASE = 0x484700A4
SM_TRANSCODE_PARTY_COMMAND = 0x484700A5
SM_TRANSCODE_ADDEXP = 0x48470031
SM_TRANSCODE_ADDEXP_PARTY = 0x48470029
SM_TRANSCODE_HEALING = 0x484700D2
SM_TRANSCODE_DEAD_PLAYER = 0x48478800
SM_TRANSCODE_PARTY_CHATMSG = 0x48471015
SM_TRANSCODE_CHATMESSAGE = 0x48471001
SM_TRANSCODE_WHISPERMESSAGE = 0x48471005
SM_TRANSCODE_POSITION = 0x48471002
SM_TRANSCODE_PLAYDATA1 = 0x48470010
SM_TRANSCODE_PLAYDATAGROUP = 0x48470014
SM_TRANSCODE_TRANSPLAYDATA = 0x48470013
SM_TRANSCODE_NETWORK_QUALITY = 0x484700E0
SM_TRANSCODE_CONT_OBJSERIAL = 0x48478010
SM_TRANSCODE_CHECK_EXPMONEY = 0x50320010
SM_TRANSCODE_RECORDDATA = 0x48470081
SM_TRANSCODE_GETRECORDDATA = 0x48470082
SM_TRANSCODE_FAILRECORDDATA = 0x48470083
SM_TRANSCODE_RECORDRESULT = 0x48470084
SM_TRANSCODE_ID_GETUSERINFO = 0x48470085
SM_TRANSCODE_ID_SETUSERINFO = 0x48470086
SM_TRANSCODE_DELRECORDDATA = 0x48470087
SM_TRANSCODE_INSRECORDDATA = 0x48470088
SM_TRANSCODE_ISRECORDDATA = 0x48470089
SM_TRANSCODE_VERSION = 0x4847008A
SM_TRANSCODE_CHECK_NETSTATE = 0x4847008B
SM_TRANSCODE_SET_OBJSERIAL = 0x4847008D
SM_TRANSCODE_CHECK_NETSTATE2 = 0x4847008E
SM_TRANSCODE_CHECK_NETSTATE3 = 0x4847008F
SM_TRANSCODE_CHECK_NETSTATE4 = 0x48470090
SM_TRANSCODE_CHECK_NETSTATE5 = 0x48470091
SM_TRANSCODE_SERVER_INFO = 0x484700C0
SM_TRANSCODE_PROCESSINFO = 0x484700E4
SM_TRANSCODE_INVEN_POSITION = 0x48478930
SM_TRANSCODE_INVEN_POSITION2 = 0x48478931
SM_TRANSCODE_PROCESS_TIMEMAX = 0x50320500
SM_TRANSCODE_PT_EVENTS = 0x50326013
SM_TRANSCODE_CLAN_WEBREQ = 0x50320C20
SM_TRANSCODE_CLAN_WEBREPLY = 0x50320C21
SM_TRANSCODE_CLAN_MARKUP = 0x50320C22
SM_TRANSCODE_CLAN_UIREQ = 0x50320C23
SM_TRANSCODE_CLAN_UIREPLY = 0x50320C24
SM_TRANSCODE_CLAN_UPDATE = 0x50320C10
SERVER_LIMIT_VERSION = 167

# Client-side packet encryption (smwsock.cpp / language.h).
SM_TRANSCODE_ENCODE_PACKET = 0x80010000
SM_TRANSCODE_ENCODE_PACKET2 = 0x90010000
SM_TRANSCODE_ENCODE_MASK = 0xFFFF0000
PACKET_PASS_XOR = 0x5E
ENCODE_HEADER_SIZE = 8

# English client login safe-key constants (record.cpp).
LOGIN_SERVER_KEY = 0x512234A5
LOGIN_SERVER_SHIFT = 6


class ProtocolError(ValueError):
    """Raised when a packet or record is malformed."""


# ---------------------------------------------------------------------------
# C string helpers
# ---------------------------------------------------------------------------

ENCODING = "utf-8"


def encode_cstr(value: str | bytes, size: int) -> bytes:
    """Encode a value into a fixed-size, NUL-padded C string field."""
    if size <= 0:
        raise ValueError("field size must be positive")
    raw = value if isinstance(value, bytes) else str(value).encode(ENCODING)
    if len(raw) >= size:
        raw = raw[: size - 1]
    return raw + b"\x00" * (size - len(raw))


def decode_cstr(raw: bytes) -> str:
    """Decode a fixed-size C string field."""
    raw = raw.split(b"\x00", 1)[0]
    return raw.decode(ENCODING, errors="replace")


# ---------------------------------------------------------------------------
# smTRANS_COMMAND
# ---------------------------------------------------------------------------

_COMMAND = struct.Struct("<6i")


@dataclass(frozen=True)
class TransCommand:
    size: int
    code: int
    lparam: int
    wparam: int
    sparam: int
    eparam: int


def pack_command(
    code: int,
    *,
    lparam: int = 0,
    wparam: int = 0,
    sparam: int = 0,
    eparam: int = 0,
) -> bytes:
    return _COMMAND.pack(
        SM_TRANS_COMMAND_SIZE, code, lparam, wparam, sparam, eparam
    )


def unpack_command(data: bytes) -> TransCommand:
    if len(data) < SM_TRANS_COMMAND_SIZE:
        raise ProtocolError("smTRANS_COMMAND too short")
    return TransCommand(*_COMMAND.unpack_from(data, 0))


# ---------------------------------------------------------------------------
# smTRANS_COMMAND_EX
# ---------------------------------------------------------------------------

_COMMAND_EX = struct.Struct("<10i")


@dataclass(frozen=True)
class CommandEx:
    size: int
    code: int
    lparam: int
    wparam: int
    sparam: int
    eparam: int
    lxparam: int
    wxparam: int
    sxparam: int
    exparam: int


def unpack_command_ex(data: bytes) -> CommandEx:
    if len(data) < _COMMAND_EX.size:
        raise ProtocolError("smTRANS_COMMAND_EX too short")
    return CommandEx(*_COMMAND_EX.unpack_from(data, 0))


def pack_version_packet(
    limit_version: int = SERVER_LIMIT_VERSION, *, player_count: int = 0
) -> bytes:
    """Server greeting checked by CheckServerInfo (netplay.cpp)."""
    return pack_command(
        SM_TRANSCODE_VERSION, lparam=player_count, wparam=limit_version
    )


# ---------------------------------------------------------------------------
# smTRANS_CHAR_COMMAND / smTRANS_CHAR_COMMAND2
# ---------------------------------------------------------------------------

_CHAR_COMMAND = struct.Struct("<5i32s")
_CHAR_COMMAND2 = struct.Struct("<5i32s32s")


@dataclass(frozen=True)
class CharCommand:
    size: int
    code: int
    lparam: int
    wparam: int
    sparam: int
    name: str


@dataclass(frozen=True)
class CharCommand2:
    size: int
    code: int
    lparam: int
    wparam: int
    sparam: int
    user_id: str
    name: str


def pack_char_command(
    code: int,
    *,
    lparam: int = 0,
    wparam: int = 0,
    sparam: int = 0,
    name: str = "",
) -> bytes:
    return _CHAR_COMMAND.pack(
        SM_TRANS_CHAR_COMMAND_SIZE,
        code,
        to_signed32(lparam),
        to_signed32(wparam),
        to_signed32(sparam),
        encode_cstr(name, 32),
    )


def unpack_char_command(data: bytes) -> CharCommand:
    if len(data) < SM_TRANS_CHAR_COMMAND_SIZE:
        raise ProtocolError("smTRANS_CHAR_COMMAND too short")
    size, code, lparam, wparam, sparam, name = _CHAR_COMMAND.unpack_from(data, 0)
    return CharCommand(size, code, lparam, wparam, sparam, decode_cstr(name))


def pack_char_command2(
    code: int,
    *,
    lparam: int = 0,
    wparam: int = 0,
    sparam: int = 0,
    user_id: str = "",
    name: str = "",
) -> bytes:
    return _CHAR_COMMAND2.pack(
        SM_TRANS_CHAR_COMMAND2_SIZE,
        code,
        to_signed32(lparam),
        to_signed32(wparam),
        to_signed32(sparam),
        encode_cstr(user_id, 32),
        encode_cstr(name, 32),
    )


def unpack_char_command2(data: bytes) -> CharCommand2:
    if len(data) < SM_TRANS_CHAR_COMMAND2_SIZE:
        raise ProtocolError("smTRANS_CHAR_COMMAND2 too short")
    size, code, lparam, wparam, sparam, user_id, name = _CHAR_COMMAND2.unpack_from(
        data, 0
    )
    return CharCommand2(
        size,
        code,
        lparam,
        wparam,
        sparam,
        decode_cstr(user_id),
        decode_cstr(name),
    )


# ---------------------------------------------------------------------------
# Character list: TRANS_USERCHAR_INFO
# ---------------------------------------------------------------------------

_CHAR_INFO_ITEM = struct.Struct("<32s64s64sIiIIiii13I")
_USERCHAR_HEADER = struct.Struct("<2i32si")


@dataclass(frozen=True)
class CharacterSummary:
    name: str
    model_name: str
    model_name2: str
    job_code: int
    level: int
    brood: int
    armor_code: int
    start_field: int
    pos_x: int
    pos_z: int
    temp: tuple[int, ...] = field(default_factory=lambda: (0,) * 13)

    def to_bytes(self) -> bytes:
        temp = tuple(self.temp)
        if len(temp) != 13:
            raise ValueError("CharacterSummary.temp must contain 13 values")
        return _CHAR_INFO_ITEM.pack(
            encode_cstr(self.name, 32),
            encode_cstr(self.model_name, 64),
            encode_cstr(self.model_name2, 64),
            self.job_code & 0xFFFFFFFF,
            self.level,
            self.brood & 0xFFFFFFFF,
            self.armor_code & 0xFFFFFFFF,
            self.start_field,
            self.pos_x,
            self.pos_z,
            *[v & 0xFFFFFFFF for v in temp],
        )

    @classmethod
    def from_bytes(cls, data: bytes) -> "CharacterSummary":
        if len(data) < _CHAR_INFO_ITEM.size:
            raise ProtocolError("_TRANS_CHAR_INFO too short")
        (
            name,
            model_name,
            model_name2,
            job_code,
            level,
            brood,
            armor_code,
            start_field,
            pos_x,
            pos_z,
            *temp,
        ) = _CHAR_INFO_ITEM.unpack_from(data, 0)
        return cls(
            decode_cstr(name),
            decode_cstr(model_name),
            decode_cstr(model_name2),
            job_code,
            level,
            brood,
            armor_code,
            start_field,
            pos_x,
            pos_z,
            tuple(temp),
        )


@dataclass(frozen=True)
class UserCharInfo:
    size: int
    code: int
    user_id: str
    play_user_count: int
    characters: tuple[CharacterSummary, ...]


def pack_user_char_info(
    user_id: str, characters: Sequence[CharacterSummary]
) -> bytes:
    if len(characters) > PLAY_CHAR_MAX:
        raise ValueError(f"at most {PLAY_CHAR_MAX} characters fit in the packet")
    header = _USERCHAR_HEADER.pack(
        TRANS_USERCHAR_INFO_SIZE,
        SM_TRANSCODE_ID_SETUSERINFO,
        encode_cstr(user_id, 32),
        len(characters),
    )
    body = b"".join(c.to_bytes() for c in characters)
    body += b"\x00" * (_CHAR_INFO_ITEM.size * (PLAY_CHAR_MAX - len(characters)))
    packet = header + body
    assert len(packet) == TRANS_USERCHAR_INFO_SIZE
    return packet


def unpack_user_char_info(data: bytes) -> UserCharInfo:
    if len(data) < TRANS_USERCHAR_INFO_SIZE:
        raise ProtocolError("TRANS_USERCHAR_INFO too short")
    size, code, user_id, count = _USERCHAR_HEADER.unpack_from(data, 0)
    if count < 0 or count > PLAY_CHAR_MAX:
        raise ProtocolError("invalid character count")
    offset = _USERCHAR_HEADER.size
    characters = []
    for _ in range(count):
        characters.append(
            CharacterSummary.from_bytes(data[offset : offset + _CHAR_INFO_ITEM.size])
        )
        offset += _CHAR_INFO_ITEM.size
    return UserCharInfo(size, code, decode_cstr(user_id), count, tuple(characters))


# ---------------------------------------------------------------------------
# Server list: TRANS_SERVER_LIST
# ---------------------------------------------------------------------------

_SERVER_LIST_HEADER = struct.Struct("<2i16sIiiii")
_SERVER_INFO = struct.Struct("<32s20s20s20sIIII")
SERVER_INFO_SIZE = 108
TRANS_SERVER_LIST_SIZE = 44 + TRANS_SERVER_MAX * SERVER_INFO_SIZE


@dataclass(frozen=True)
class ServerEndpoint:
    name: str
    ip1: str
    ip2: str
    ip3: str
    port1: int = TCP_SERVPORT
    port2: int = TCP_SERVPORT
    port3: int = TCP_SERVPORT
    conn_state: int = 0

    def to_bytes(self) -> bytes:
        return _SERVER_INFO.pack(
            encode_cstr(self.name, 32),
            encode_cstr(self.ip1, 20),
            encode_cstr(self.ip2, 20),
            encode_cstr(self.ip3, 20),
            self.port1 & 0xFFFFFFFF,
            self.port2 & 0xFFFFFFFF,
            self.port3 & 0xFFFFFFFF,
            self.conn_state & 0xFFFFFFFF,
        )

    @classmethod
    def from_bytes(cls, data: bytes) -> "ServerEndpoint":
        if len(data) < SERVER_INFO_SIZE:
            raise ProtocolError("_TRANS_SERVER_INFO too short")
        name, ip1, ip2, ip3, p1, p2, p3, conn = _SERVER_INFO.unpack_from(data, 0)
        return cls(
            decode_cstr(name),
            decode_cstr(ip1),
            decode_cstr(ip2),
            decode_cstr(ip3),
            p1,
            p2,
            p3,
            conn,
        )


@dataclass(frozen=True)
class ServerList:
    size: int
    code: int
    server_name: str
    server_time: int
    clan_ticket: int
    temp: int
    clan_server_count: int
    server_count: int
    servers: tuple[ServerEndpoint, ...]


def pack_server_list(
    server_name: str,
    game_servers: Sequence[ServerEndpoint],
    clan_servers: Sequence[ServerEndpoint],
    *,
    server_time: int = 0,
    clan_ticket: int = 0,
    temp: int = 0,
) -> bytes:
    servers = list(game_servers) + list(clan_servers)
    if len(servers) > TRANS_SERVER_MAX:
        raise ValueError(f"at most {TRANS_SERVER_MAX} servers fit in the list")
    size = _SERVER_LIST_HEADER.size + SERVER_INFO_SIZE * len(servers)
    header = _SERVER_LIST_HEADER.pack(
        size,
        SM_TRANSCODE_SERVER_INFO,
        encode_cstr(server_name, 16),
        server_time & 0xFFFFFFFF,
        clan_ticket,
        temp,
        len(clan_servers),
        len(game_servers),
    )
    return header + b"".join(server.to_bytes() for server in servers)


def unpack_server_list(data: bytes) -> ServerList:
    if len(data) < _SERVER_LIST_HEADER.size:
        raise ProtocolError("TRANS_SERVER_LIST too short")
    size, code, name, server_time, clan_ticket, temp, clan_count, server_count = (
        _SERVER_LIST_HEADER.unpack_from(data, 0)
    )
    if size < _SERVER_LIST_HEADER.size or len(data) < size:
        raise ProtocolError("TRANS_SERVER_LIST truncated")
    total = clan_count + server_count
    if total < 0 or total > TRANS_SERVER_MAX:
        raise ProtocolError("invalid server list counts")
    offset = _SERVER_LIST_HEADER.size
    servers = []
    for _ in range(total):
        servers.append(
            ServerEndpoint.from_bytes(data[offset : offset + SERVER_INFO_SIZE])
        )
        offset += SERVER_INFO_SIZE
    return ServerList(
        size,
        code,
        decode_cstr(name),
        server_time,
        clan_ticket,
        temp,
        clan_count,
        server_count,
        tuple(servers),
    )


def pack_events_packet(christmas: bool) -> bytes:
    return pack_command(SM_TRANSCODE_PT_EVENTS, wparam=1 if christmas else 0)




# ---------------------------------------------------------------------------
# In-game session packets
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class PlayerInfo:
    size: int
    code: int
    name: str
    model_name: str
    model_name2: str
    object_serial: int
    class_clan: int
    job_code: int
    level: int
    x: int
    y: int
    z: int
    ax: int
    ay: int
    az: int
    state: int
    outer_object_serial: int


def parse_player_info(data: bytes) -> PlayerInfo:
    """Parse smTRNAS_PLAYERINFO (client -> data server, 504 bytes)."""
    if len(data) < SM_TRNAS_PLAYERINFO_SIZE:
        raise ProtocolError("smTRNAS_PLAYERINFO too short")
    size, code = struct.unpack_from("<ii", data, 0)
    char_info = data[8 : 8 + SM_CHAR_INFO_SIZE]
    name = decode_cstr(char_info[0:32])
    model_name = decode_cstr(char_info[32:96])
    model_name2 = decode_cstr(char_info[96:156])
    serial = struct.unpack_from("<I", char_info, 160)[0]
    class_clan = struct.unpack_from("<i", char_info, 164)[0]
    job_code = struct.unpack_from("<I", char_info, 180)[0]
    level = struct.unpack_from("<i", char_info, 184)[0]
    (
        outer_serial,
        x,
        y,
        z,
        ax,
        ay,
        az,
        state,
    ) = struct.unpack_from("<I7i", data, 8 + SM_CHAR_INFO_SIZE)
    return PlayerInfo(
        size,
        code,
        name,
        model_name,
        model_name2,
        serial,
        class_clan,
        job_code,
        level,
        x,
        y,
        z,
        ax,
        ay,
        az,
        state,
        outer_serial,
    )


def pack_player_info(
    *,
    name: str,
    serial: int,
    model_name: str = "",
    model_name2: str = "",
    class_clan: int = 0,
    job_code: int = 0,
    level: int = 1,
    x: int = 0,
    y: int = 0,
    z: int = 0,
    ax: int = 0,
    ay: int = 0,
    az: int = 0,
    state: int = 0,
    outer_serial: int = 0,
) -> bytes:
    """Build the client's smTRNAS_PLAYERINFO packet (504 bytes)."""
    if not name:
        raise ValueError("player name must not be empty")
    data = bytearray(SM_TRNAS_PLAYERINFO_SIZE)
    struct.pack_into("<ii", data, 0, SM_TRNAS_PLAYERINFO_SIZE, SM_TRANSCODE_PLAYERINFO)
    data[8 : 8 + 32] = encode_cstr(name, 32)
    data[8 + 32 : 8 + 96] = encode_cstr(model_name, 64)
    data[8 + 96 : 8 + 156] = encode_cstr(model_name2, 60)
    struct.pack_into("<I", data, 8 + 160, serial & 0xFFFFFFFF)
    struct.pack_into("<i", data, 8 + 164, class_clan)
    struct.pack_into("<I", data, 8 + 180, job_code & 0xFFFFFFFF)
    struct.pack_into("<i", data, 8 + 184, level)
    struct.pack_into(
        "<I7i",
        data,
        8 + SM_CHAR_INFO_SIZE,
        outer_serial & 0xFFFFFFFF,
        x,
        y,
        z,
        ax,
        ay,
        az,
        state,
    )
    return bytes(data)


@dataclass(frozen=True)
class ProcessInfo:
    size: int
    code: int
    dw_ip: int
    object_serial: int
    message: str


def parse_process_info(data: bytes) -> ProcessInfo:
    """Parse the client's smTRANSCODE_PROCESSINFO packet."""
    if len(data) < 16:
        raise ProtocolError("TRANS_CHATMESSAGE too short")
    size, code, dw_ip, object_serial = struct.unpack_from("<iiII", data, 0)
    return ProcessInfo(
        size, code, dw_ip, object_serial, decode_cstr(data[16:])
    )


@dataclass(frozen=True)
class UsingItem:
    code: int
    performance: tuple[int, ...]

    def to_bytes(self) -> bytes:
        return _USING_ITEM.pack(
            self.code & 0xFFFFFFFF,
            *[int(value) for value in self.performance],
        )


_USING_ITEM = struct.Struct("<I8h")


@dataclass(frozen=True)
class UsingItemList:
    size: int
    code: int
    items: tuple[UsingItem, ...]


def parse_using_items(data: bytes) -> UsingItemList:
    """Parse TRANS_USINGITEM sent by smTRANSCODE_INVEN_POSITION*."""
    if len(data) < 12:
        raise ProtocolError("TRANS_USINGITEM too short")
    size, code, count = struct.unpack_from("<iii", data, 0)
    if count < 0 or count > TRANS_USINGITEM_MAX:
        raise ProtocolError("invalid TRANS_USINGITEM count")
    required = 12 + count * TRANS_USINGITEM_ENTRY_SIZE
    if len(data) < required:
        raise ProtocolError("TRANS_USINGITEM truncated")
    items = []
    offset = 12
    for _ in range(count):
        item_code, *performance = _USING_ITEM.unpack_from(data, offset)
        items.append(UsingItem(item_code, tuple(performance)))
        offset += TRANS_USINGITEM_ENTRY_SIZE
    return UsingItemList(size, code, tuple(items))


_PLAY_DATA_HEADER = struct.Struct("<iiIIii2hI2h4s4s")
_PLAY_BUFF = struct.Struct("<iiiiI4h4hI")
_TOTAL_EXPMONEY = struct.Struct("<11i")


@dataclass(frozen=True)
class PlayBuff:
    buff_count: int
    x: int
    y: int
    z: int
    frame: int
    angle: tuple[int, int, int, int]
    stick_items: tuple[int, int, int, int]
    target_serial: int


@dataclass(frozen=True)
class PlayData:
    size: int
    code: int
    object_serial: int
    target: int
    play_buff_count: int
    start_posi: int
    hp: tuple[int, int]
    auto_char_code: int
    area: tuple[int, int]
    update_info: bytes
    event_info: bytes
    buffs: tuple[PlayBuff, ...]
    extra: bytes


def parse_play_data(data: bytes) -> PlayData:
    """Parse smTRANS_PLAYDATA (TRANSPLAYDATA) with optional trailing data."""
    if len(data) < TRANS_PLAYDATA_SIZE:
        raise ProtocolError("smTRANS_PLAYDATA too short")
    (
        size,
        code,
        object_serial,
        target,
        play_buff_count,
        start_posi,
        hp0,
        hp1,
        auto_char_code,
        area0,
        area1,
        update_info,
        event_info,
    ) = _PLAY_DATA_HEADER.unpack_from(data, 0)
    if play_buff_count < 0 or play_buff_count >= TRANS_PLAYDATA_MAX_BUFFS:
        raise ProtocolError("invalid smTRANS_PLAYDATA buff count")
    required = TRANS_PLAYDATA_SIZE + play_buff_count * TRANS_PLAYBUFF_SIZE
    if len(data) < required:
        raise ProtocolError("smTRANS_PLAYDATA truncated")
    buffs = []
    offset = TRANS_PLAYDATA_SIZE
    for _ in range(play_buff_count):
        (
            buff_count,
            x,
            y,
            z,
            frame,
            angle0,
            angle1,
            angle2,
            angle3,
            stick0,
            stick1,
            stick2,
            stick3,
            target_serial,
        ) = _PLAY_BUFF.unpack_from(data, offset)
        buffs.append(
            PlayBuff(
                buff_count,
                x,
                y,
                z,
                frame,
                (angle0, angle1, angle2, angle3),
                (stick0, stick1, stick2, stick3),
                target_serial,
            )
        )
        offset += TRANS_PLAYBUFF_SIZE
    return PlayData(
        size,
        code,
        object_serial,
        target,
        play_buff_count,
        start_posi,
        (hp0, hp1),
        auto_char_code,
        (area0, area1),
        bytes(update_info),
        bytes(event_info),
        tuple(buffs),
        bytes(data[required:]),
    )


@dataclass(frozen=True)
class TotalExpMoney:
    size: int
    code: int
    input_money: int
    money_counter: int
    total_x: int
    total_y: int
    total_z: int
    exp_counter: int
    input_exp: int
    total1: int
    total2: int


def parse_total_exp_money(data: bytes) -> TotalExpMoney:
    """Parse TRANS_TOTAL_EXPMONEY sent by CHECK_EXPMONEY."""
    if len(data) < TRANS_TOTAL_EXPMONEY_SIZE:
        raise ProtocolError("TRANS_TOTAL_EXPMONEY too short")
    return TotalExpMoney(*_TOTAL_EXPMONEY.unpack_from(data, 0))


_CLAN_WEB_HEADER = struct.Struct("<6i")


@dataclass(frozen=True)
class ClanWebPacket:
    size: int
    code: int
    req_id: int
    total: int
    offset: int
    length: int
    data: bytes


def parse_clan_web(data: bytes) -> ClanWebPacket:
    """Parse a TRANS_CLAN_WEB request or reply part."""
    if len(data) < TRANS_CLAN_WEB_HEADER_SIZE:
        raise ProtocolError("TRANS_CLAN_WEB too short")
    size, code, req_id, total, offset, length = _CLAN_WEB_HEADER.unpack_from(
        data, 0
    )
    if size < TRANS_CLAN_WEB_HEADER_SIZE or size > TRANS_CLAN_WEB_SIZE:
        raise ProtocolError("invalid TRANS_CLAN_WEB size")
    if len(data) < size:
        raise ProtocolError("TRANS_CLAN_WEB truncated")
    if length < 0 or length > CLAN_WEB_DATA_MAX:
        raise ProtocolError("invalid TRANS_CLAN_WEB length")
    if length > size - TRANS_CLAN_WEB_HEADER_SIZE:
        raise ProtocolError("TRANS_CLAN_WEB data exceeds packet")
    if total < 0 or offset < 0:
        raise ProtocolError("invalid TRANS_CLAN_WEB range")
    end = TRANS_CLAN_WEB_HEADER_SIZE + length
    return ClanWebPacket(
        size,
        code,
        req_id,
        total,
        offset,
        length,
        bytes(data[TRANS_CLAN_WEB_HEADER_SIZE:end]),
    )


def pack_clan_web(
    code: int,
    req_id: int,
    data: bytes = b"",
    *,
    total: int = 0,
    offset: int = 0,
) -> bytes:
    data = bytes(data)
    if len(data) > CLAN_WEB_DATA_MAX:
        raise ValueError("TRANS_CLAN_WEB part too large")
    if total < 0 or offset < 0:
        raise ValueError("invalid TRANS_CLAN_WEB range")
    if total == 0:
        if offset != 0:
            raise ValueError("invalid TRANS_CLAN_WEB range")
    elif offset + len(data) > total:
        raise ValueError("invalid TRANS_CLAN_WEB range")
    padding = (-len(data)) % 4
    size = TRANS_CLAN_WEB_HEADER_SIZE + len(data) + padding
    return _CLAN_WEB_HEADER.pack(
        size, code, req_id, total, offset, len(data)
    ) + data + b"\x00" * padding


def pack_clan_web_parts(
    code: int, req_id: int, payload: bytes
) -> list[bytes]:
    payload = bytes(payload)
    total = len(payload)
    if total == 0:
        return [pack_clan_web(code, req_id, b"", total=0, offset=0)]
    parts = []
    offset = 0
    while offset < total:
        chunk = payload[offset : offset + CLAN_WEB_DATA_MAX]
        parts.append(
            pack_clan_web(code, req_id, chunk, total=total, offset=offset)
        )
        offset += len(chunk)
    return parts


def pack_clan_update(serial: int) -> bytes:
    """Ask the client to reload its clan data (smTRANSCODE_CLAN_UPDATE)."""
    return pack_command(
        SM_TRANSCODE_CLAN_UPDATE, wparam=to_signed32(serial)
    )


_CLAN_MARK_HEADER = struct.Struct("<3i")


@dataclass(frozen=True)
class ClanMarkPacket:
    size: int
    code: int
    length: int
    data: bytes


def parse_clan_mark(data: bytes) -> ClanMarkPacket:
    """Parse a TRANS_CLAN_MARK packet from the client."""
    if len(data) < TRANS_CLAN_MARK_HEADER_SIZE:
        raise ProtocolError("TRANS_CLAN_MARK too short")
    size, code, length = _CLAN_MARK_HEADER.unpack_from(data, 0)
    if size < TRANS_CLAN_MARK_HEADER_SIZE or size > TRANS_CLAN_MARK_SIZE:
        raise ProtocolError("invalid TRANS_CLAN_MARK size")
    if len(data) < size:
        raise ProtocolError("TRANS_CLAN_MARK truncated")
    if length < 0 or length > CLAN_MARK_DATA_MAX:
        raise ProtocolError("invalid TRANS_CLAN_MARK length")
    if length > size - TRANS_CLAN_MARK_HEADER_SIZE:
        raise ProtocolError("TRANS_CLAN_MARK data exceeds packet")
    end = TRANS_CLAN_MARK_HEADER_SIZE + length
    return ClanMarkPacket(
        size, code, length, bytes(data[TRANS_CLAN_MARK_HEADER_SIZE:end])
    )


def pack_clan_mark(code: int, data: bytes = b"") -> bytes:
    data = bytes(data)
    if len(data) > CLAN_MARK_DATA_MAX:
        raise ValueError("TRANS_CLAN_MARK payload too large")
    return _CLAN_MARK_HEADER.pack(
        TRANS_CLAN_MARK_HEADER_SIZE + len(data), code, len(data)
    ) + data


def is_valid_clan_mark_bmp(data: bytes) -> bool:
    """Mirror CheckMarkBmp: exactly a 32x32, 24-bit uncompressed BMP."""
    if len(data) != CLAN_MARK_FILE_SIZE or data[:2] != b"BM":
        return False
    try:
        pixel_offset = struct.unpack_from("<I", data, 10)[0]
        dib_size, width, height = struct.unpack_from("<Iii", data, 14)
        planes, bpp = struct.unpack_from("<HH", data, 26)
        compression = struct.unpack_from("<I", data, 30)[0]
    except struct.error:
        return False
    return (
        pixel_offset == 54
        and dib_size == 40
        and width == 32
        and height == 32
        and planes == 1
        and bpp == 24
        and compression == 0
    )


_PLAY_POSITION = struct.Struct("<iiIiii2h")
_CHAT_HEADER = struct.Struct("<ii")


@dataclass(frozen=True)
class PlayPosition:
    size: int
    code: int
    area: int
    x: int
    y: int
    z: int
    life: int
    life_max: int


def parse_play_position(data: bytes) -> PlayPosition:
    """Parse TRANS_PLAYPOS sent by smTRANSCODE_POSITION.

    Vida máxima/atual viajam como ``short``. Acima de 32767 o cliente
    aparece negativo, mas os 16 bits continuam na rede: lemos sem sinal
    (até 65535). Além disso o cliente precisaria alargar o campo.
    """
    if len(data) < TRANS_PLAY_POS_SIZE:
        raise ProtocolError("TRANS_PLAYPOS too short")
    values = _PLAY_POSITION.unpack_from(data, 0)
    if values[0] != TRANS_PLAY_POS_SIZE:
        raise ProtocolError("invalid TRANS_PLAYPOS size")
    return PlayPosition(
        *values[:6], values[6] & 0xFFFF, values[7] & 0xFFFF
    )


def pack_play_position(
    code: int,
    *,
    area: int = 0,
    x: int = 0,
    y: int = 0,
    z: int = 0,
    life: int = 0,
    life_max: int = 0,
) -> bytes:
    return _PLAY_POSITION.pack(
        TRANS_PLAY_POS_SIZE, code, area & 0xFFFFFFFF, x, y, z, life, life_max
    )


@dataclass(frozen=True)
class AttackDamage:
    size: int
    code: int
    checksum: int
    attacker: int
    target: int
    x: int
    y: int
    z: int
    attack_state: int
    attack_size: int
    power_low: int
    power_high: int
    critical_low: int
    critical_high: int
    skill_code: int
    attack_time: int
    attack_count: int
    weapon_code: int
    area: int
    power2_low: int = 0
    power2_high: int = 0
    motion_event: int = 0


@dataclass(frozen=True)
class RangeDamage:
    attacker: int
    skill_code: int
    attack_time: int
    attack_count: int
    spirit: int
    power_low: int
    power_high: int
    power2_low: int
    power2_high: int
    main_target: int
    targets: tuple[int, ...]
    critical: int = 0


def parse_range_damage(data: bytes) -> RangeDamage:
    """Parse TRANS_SKIL_ATTACKDATA2 (smTRANSCODE_RANGE_DAMAGE)."""
    if len(data) < TRANS_RANGE_DAMAGE_HEAD:
        raise ProtocolError("TRANS_SKIL_ATTACKDATA2 too short")
    size, code = struct.unpack_from("<2i", data, 0)
    if size != len(data) or code != SM_TRANSCODE_RANGE_DAMAGE:
        raise ProtocolError("TRANS_SKIL_ATTACKDATA2 invalid header")
    count = struct.unpack_from("<i", data, 92)[0]
    if not 0 <= count <= SKILL_ATTACK_CHAR_MAX or (
        TRANS_RANGE_DAMAGE_HEAD + 4 * count > size
    ):
        raise ProtocolError("TRANS_SKIL_ATTACKDATA2 invalid target count")
    attacker = struct.unpack_from("<I", data, 8)[0]
    power = struct.unpack_from("<4h", data, 36)
    critical, spirit = struct.unpack_from("<2h", data, 44)
    skill, time_, serial = struct.unpack_from("<iIi", data, 48)
    main = struct.unpack_from("<I", data, 88)[0]
    targets = struct.unpack_from(f"<{count}I", data, TRANS_RANGE_DAMAGE_HEAD)
    return RangeDamage(
        attacker, skill, time_, serial, spirit, *power, main, targets,
        critical,
    )


def pack_damage_modules() -> list[bytes]:
    """TRANS_FUNC_MEMORY packets that turn on the client's damage packet coding.

    The client sends no attack (and so no NPC click) before it has both. It
    reads its two keys from each module body; all zero here.
    """
    body = bytes(32 + 64)  # Param[8] + the start of szData
    return [
        struct.pack("<2i", 8 + len(body), code) + body
        for code in (
            SM_TRANSCODE_DAMAGE_ENCODE_MEM,
            SM_TRANSCODE_DAMAGE_ENCODE_MEM2,
        )
    ]


def decode_damage_packet(data: bytes) -> bytes:
    """Undo the client's Web_EncodeDamagePacket (Damage.cpp) with zero keys."""
    count = len(data) // 4
    words = list(struct.unpack_from(f"<{count}I", data))
    code = words[1]
    previous = (code ^ (code << 7)) & 0xFFFFFFFF
    mix = code & 0xF5ABCF
    step = mix & 0x3C
    for index in range(2, count):
        coded = words[index]
        words[index] = (coded ^ previous ^ (mix << 6)) & 0xFFFFFFFF
        previous = coded
        mix = (2 * mix + step) & 0xFFFFFFFF
    return struct.pack(f"<{count}I", *words) + data[count * 4 :]


SM_TRANSCODE_ENCODE_PACKET = 0x80010000
# The web client drops these unless they arrive wrapped (netplay.cpp).
WRAPPED_CODES = frozenset(
    (SM_TRANSCODE_ADDEXP, SM_TRANSCODE_ADDEXP_PARTY, SM_TRANSCODE_PUTITEM)
)


def wrap_packet(packet: bytes, count: int) -> bytes:
    """EncodePacket (smwsock.cpp) for the client's DecodePacket.

    ``count`` must grow on every wrapped packet of a connection, or the client
    takes it for a replay.
    """
    key = SM_TRANSCODE_ENCODE_PACKET
    sequence = ((key << 16) | (count & 0xFFFF)) & 0xFFFFFFFF
    length = len(packet)
    body = bytearray(packet[4:])
    rolling = (sequence >> 4) + length
    near = (count + key) & 0xFF
    total = 0
    for offset, plain in enumerate(packet[4:]):
        index = offset + 4
        total += plain
        coded = plain ^ (rolling & 0xFF) ^ near
        body[offset] = coded
        rolling += index * (index >> 1)
        near = coded ^ 0x5E  # _PACKET_PASS_XOR, English build
    return (
        struct.pack("<iII", length + 8, key | (total & 0xFFFF), sequence)
        + bytes(body)
    )


SM_TRANSCODE_ATTACKDATA = 0x48470030


def pack_monster_attack(
    monster_serial: int,
    player_serial: int,
    position: Sequence[int],
    power: int,
) -> bytes:
    """TRANS_ATTACKDATA, the only packet that takes HP off the client.

    The client rolls block, evasion and absorption itself and reports the life
    left in its next position packet. AttackState 0x80 applies the hit at once.
    """
    x, y, z = (int(value) for value in position)
    state, size = 0x80, 64 * 64  # size: squared world units around (x, z)
    chk = (power * 2002 + x * y * z) & 0xFFFFFFFF
    damage_chk = (SM_TRANSCODE_ATTACKDATA + (x ^ y ^ z)) & 0xFFFFFFFF
    damage_chk ^= state + size
    damage_chk ^= (power << 5) & 0xFFFFFFFF
    damage_chk ^= chk ^ 0x80516809
    return struct.pack(
        "<iIII3i3iI4xI",
        52,
        SM_TRANSCODE_ATTACKDATA,
        monster_serial & 0xFFFFFFFF,
        player_serial & 0xFFFFFFFF,
        x, y, z,
        state, size, power,
        chk,
        damage_chk,
    )


def parse_attack_damage(data: bytes) -> AttackDamage:
    """Parse TRANS_ATTACKDATA2 sent by smTRANSCODE_ATTACK_DAMAGE."""
    if len(data) < TRANS_ATTACK_DAMAGE_SIZE:
        raise ProtocolError("TRANS_ATTACKDATA2 too short")
    size, code = struct.unpack_from("<2i", data, 0)
    if size != TRANS_ATTACK_DAMAGE_SIZE:
        raise ProtocolError("TRANS_ATTACKDATA2 invalid size")
    if code != SM_TRANSCODE_ATTACK_DAMAGE:
        raise ProtocolError("TRANS_ATTACKDATA2 invalid code")
    checksum, attacker, target = struct.unpack_from("<3I", data, 8)
    x, y, z, attack_state, attack_size = struct.unpack_from(
        "<5i", data, 20
    )
    power_low, power_high = struct.unpack_from("<2h", data, 40)
    critical_low, critical_high = struct.unpack_from("<2h", data, 48)
    skill_code, attack_time, attack_count = struct.unpack_from(
        "<iIi", data, 52
    )
    weapon_code = struct.unpack_from("<I", data, 68)[0]
    area = struct.unpack_from("<h", data, 72)[0]
    power2_low, power2_high = struct.unpack_from("<2h", data, 44)
    return AttackDamage(
        size,
        code,
        checksum,
        attacker,
        target,
        x,
        y,
        z,
        attack_state,
        attack_size,
        power_low,
        power_high,
        critical_low,
        critical_high,
        skill_code,
        attack_time,
        attack_count,
        weapon_code,
        area,
        power2_low,
        power2_high,
        struct.unpack_from("<h", data, 64)[0],
    )


@dataclass(frozen=True)
class ChatMessagePacket:
    size: int
    code: int
    message: bytes


def parse_chat_message(data: bytes) -> ChatMessagePacket:
    """Parse the variable-length CHATMESSAGE packet sent by the client."""
    if len(data) < CHAT_MESSAGE_HEADER_SIZE:
        raise ProtocolError("CHATMESSAGE too short")
    size, code = _CHAT_HEADER.unpack_from(data, 0)
    if size < CHAT_MESSAGE_HEADER_SIZE or size > TRANS_CHATMESSAGE_SIZE:
        raise ProtocolError("invalid CHATMESSAGE size")
    if len(data) < size:
        raise ProtocolError("CHATMESSAGE truncated")
    message = data[CHAT_MESSAGE_HEADER_SIZE:size].split(b"\x00", 1)[0]
    if len(message) > CHAT_MESSAGE_MAX:
        raise ProtocolError("CHATMESSAGE too long")
    return ChatMessagePacket(size, code, bytes(message))


def pack_chat_message(code: int, message: str | bytes = b"") -> bytes:
    raw = message.encode(ENCODING) if isinstance(message, str) else bytes(message)
    if len(raw) > CHAT_MESSAGE_MAX:
        raise ValueError("CHATMESSAGE too long")
    return _CHAT_HEADER.pack(
        CHAT_MESSAGE_HEADER_SIZE + len(raw) + 1, code
    ) + raw + b"\x00"


def pack_server_chat_message(message: str | bytes, dw_ip: int = 0) -> bytes:
    raw = message.encode(ENCODING) if isinstance(message, str) else bytes(message)
    if len(raw) > CHAT_MESSAGE_MAX:
        raise ValueError("CHATMESSAGE too long")
    return (
        struct.pack(
            "<iii", 12 + len(raw) + 1, SM_TRANSCODE_CHATMESSAGE, dw_ip & 0xFFFFFFFF
        )
        + raw
        + b"\x00"
    )


def to_signed32(value: int) -> int:
    """Wrap an unsigned 32-bit protocol value for signed struct packing."""
    value &= 0xFFFFFFFF
    return value - 0x100000000 if value & 0x80000000 else value


_PARTY_REQUEST = struct.Struct("<5i32s")
_PARTY_UPDATE_HEADER = struct.Struct("<iiI8ii")
_PARTY_USER = struct.Struct("<32s64s64sII2hii")
_PARTY_PLAY_HEADER = struct.Struct("<iiIIi")
_PARTY_PLAYINFO = struct.Struct("<II2hii")


def pack_whisper_message(
    serial: int, message: str | bytes, dw_ip: int = 0
) -> bytes:
    raw = message.encode(ENCODING) if isinstance(message, str) else bytes(message)
    if len(raw) > 255:
        raise ValueError("whisper message too long")
    size = 16 + len(raw) + 1
    return (
        struct.pack(
            "<iiII",
            size,
            SM_TRANSCODE_WHISPERMESSAGE,
            dw_ip & 0xFFFFFFFF,
            serial & 0xFFFFFFFF,
        )
        + raw
        + b"\x00"
    )


def pack_party_request(inviter_serial: int, inviter_name: str) -> bytes:
    return _PARTY_REQUEST.pack(
        _PARTY_REQUEST.size,
        SM_TRANSCODE_PARTY_REQUEST,
        0,
        inviter_serial & 0xFFFFFFFF,
        0,
        encode_cstr(inviter_name, 32),
    )


def pack_party_update(
    master_serial: int, members: Sequence[PartyMember]
) -> bytes:
    size = _PARTY_UPDATE_HEADER.size + _PARTY_USER.size * len(members)
    packet = bytearray(
        _PARTY_UPDATE_HEADER.pack(
            size,
            SM_TRANSCODE_PARTY_UPDATE,
            master_serial & 0xFFFFFFFF,
            *([0] * 8),
            len(members),
        )
    )
    for member in members:
        packet += _PARTY_USER.pack(
            encode_cstr(member.name, 32),
            encode_cstr(member.model_name, 64),
            encode_cstr(member.model_name2, 64),
            member.serial & 0xFFFFFFFF,
            member.level & 0xFFFFFFFF,
            member.life,
            member.life_max,
            member.x,
            member.z,
        )
    return bytes(packet)


def pack_party_release() -> bytes:
    return pack_command(SM_TRANSCODE_PARTY_RELEASE)


_SHOP_ITEM_HEADER = struct.Struct("<8i")
BUY_SHOP_ITEM_SIZE = 800
BUY_SHOP_ITEM_ITEM_SIZE = 788
BUY_SHOP_ITEM_INFO_OFFSET = 264
BUY_SHOP_ITEM_COUNT_OFFSET = 796


@dataclass(frozen=True)
class BuyShopItem:
    size: int
    code: int
    s_item: bytes
    item_code: int
    item_head: int
    item_checksum: int
    item_price: int
    item_count: int


def parse_buy_shop_item(data: bytes) -> BuyShopItem:
    if len(data) < BUY_SHOP_ITEM_SIZE:
        raise ProtocolError("TRANS_BUY_SHOPITEM too short")
    size, code = struct.unpack_from("<2i", data, 0)
    if size != BUY_SHOP_ITEM_SIZE:
        raise ProtocolError("TRANS_BUY_SHOPITEM invalid size")
    if code != SM_TRANSCODE_SHOPTITEM:
        raise ProtocolError("TRANS_BUY_SHOPITEM invalid code")
    item_code = struct.unpack_from(
        "<I", data, BUY_SHOP_ITEM_INFO_OFFSET + 24
    )[0]
    item_head = struct.unpack_from(
        "<I", data, BUY_SHOP_ITEM_INFO_OFFSET + 4
    )[0]
    item_checksum = struct.unpack_from(
        "<I", data, BUY_SHOP_ITEM_INFO_OFFSET + 16
    )[0]
    item_price = struct.unpack_from(
        "<i", data, BUY_SHOP_ITEM_INFO_OFFSET + 64
    )[0]
    item_count = struct.unpack_from(
        "<i", data, BUY_SHOP_ITEM_COUNT_OFFSET
    )[0]
    return BuyShopItem(
        size,
        code,
        data[8 : 8 + BUY_SHOP_ITEM_ITEM_SIZE],
        item_code,
        item_head,
        item_checksum,
        item_price,
        item_count,
    )


def pack_buy_shop_item(s_item: bytes, item_count: int) -> bytes:
    if len(s_item) != BUY_SHOP_ITEM_ITEM_SIZE:
        raise ValueError("invalid sITEM size")
    return (
        struct.pack("<2i", BUY_SHOP_ITEM_SIZE, SM_TRANSCODE_SHOPTITEM)
        + s_item
        + struct.pack("<i", item_count)
    )


TRANS_ITEMINFO_SIZE = 568
TRANS_ITEMINFO_INFO_OFFSET = 8


@dataclass(frozen=True)
class TradePacket:
    size: int
    code: int
    sender: int
    receiver: int


def parse_trade_header(data: bytes) -> TradePacket:
    if len(data) < 16:
        raise ProtocolError("trade packet too short")
    size, code, sender, receiver = struct.unpack_from("<4i", data, 0)
    if size < 16 or size > len(data):
        raise ProtocolError("trade packet invalid size")
    return TradePacket(size, code, sender & 0xFFFFFFFF, receiver & 0xFFFFFFFF)


TRADE_ITEM_KEY_SIZE = 264
TRADE_MONEY_BASE = 193
TRADE_ITEM_MAX = 20


@dataclass(frozen=True)
class TradeItemKeyEntry:
    code: int
    key: int
    checksum: int


@dataclass(frozen=True)
class TradeItemKey:
    sender: int
    receiver: int
    money: int
    items: tuple[TradeItemKeyEntry, ...]


def parse_trade_item_key(data: bytes) -> TradeItemKey:
    packet = parse_trade_header(data)
    if packet.code != SM_TRANSCODE_TRADE_ITEMKEY:
        raise ProtocolError("not a trade item key")
    if packet.size != TRADE_ITEM_KEY_SIZE:
        raise ProtocolError("trade item key invalid size")
    codes = struct.unpack_from("<20I", data, 20)
    keys = struct.unpack_from("<20I", data, 100)
    sums = struct.unpack_from("<20I", data, 180)
    money = struct.unpack_from("<i", data, 260)[0]
    return TradeItemKey(
        packet.sender,
        packet.receiver,
        money,
        tuple(
            TradeItemKeyEntry(code, key, checksum)
            for code, key, checksum in zip(codes, keys, sums)
        ),
    )


@dataclass(frozen=True)
class SellShopItem:
    size: int
    code: int
    item: bytes
    item_code: int
    item_head: int
    item_checksum: int
    item_price: int
    item_durability: tuple[int, int]
    item_count: int
    money: int


def parse_sell_shop_item(data: bytes) -> SellShopItem:
    if len(data) < TRANS_ITEMINFO_SIZE:
        raise ProtocolError("TRANS_ITEMINFO too short")
    size, code = struct.unpack_from("<2i", data, 0)
    if size != TRANS_ITEMINFO_SIZE:
        raise ProtocolError("TRANS_ITEMINFO invalid size")
    if code != SM_TRANSCODE_SHOP_SELLITEM:
        raise ProtocolError("TRANS_ITEMINFO invalid code")
    offset = TRANS_ITEMINFO_INFO_OFFSET
    item_code = struct.unpack_from("<I", data, offset + 24)[0]
    item_head = struct.unpack_from("<I", data, offset + 4)[0]
    item_checksum = struct.unpack_from("<I", data, offset + 16)[0]
    item_price = struct.unpack_from("<i", data, offset + 64)[0]
    item_durability = struct.unpack_from("<2h", data, offset + 20)
    item_count, money, _ = struct.unpack_from("<3i", data, offset + 532)
    return SellShopItem(
        size,
        code,
        data[offset : offset + 532],
        item_code,
        item_head,
        item_checksum,
        item_price,
        item_durability,
        item_count,
        money,
    )


def pack_sell_shop_item(
    item: bytes, item_count: int = 1, money: int = 0
) -> bytes:
    if len(item) != 532:
        raise ValueError("invalid sITEMINFO size")
    return (
        struct.pack("<2i", TRANS_ITEMINFO_SIZE, SM_TRANSCODE_SHOP_SELLITEM)
        + item
        + struct.pack("<3i", item_count, money, 0)
        + b"\x00" * 16
    )


def pack_post_item(
    name: str,
    code: int,
    weight: int,
    message: str = "",
    item: bytes = b"",
    value: int = 0,
) -> bytes:
    """TRANS_POST_ITEM: an offer, or the delivery when ``item`` is given."""
    size = 200 + len(item)
    return (
        struct.pack(
            "<2i32s128s2I4I Ii",
            size, SM_TRANSCODE_ITEM_EXPRESS,
            name.encode("ascii", "replace")[:31],
            message.encode("ascii", "replace")[:127],
            0 if item else code, value, 0, 0, 0, 0, 1 if item else 0, weight,
        )
        + item
    )


def pack_put_item(
    item: bytes,
    x: int = 0,
    y: int = 0,
    z: int = 0,
    se_codes: Sequence[int] = (0, 0, 0, 0),
) -> bytes:
    """TRANS_ITEMINFO delivered to the client (smTRANSCODE_PUTITEM)."""
    if len(item) != 532:
        raise ValueError("invalid sITEMINFO size")
    if len(se_codes) != 4:
        raise ValueError("invalid security code count")
    return (
        struct.pack("<2i", TRANS_ITEMINFO_SIZE, SM_TRANSCODE_PUTITEM)
        + item
        + struct.pack("<7i", x, y, z, *(int(code) for code in se_codes))
    )


@dataclass(frozen=True)
class GetItemCommand:
    code: int
    head: int
    checksum: int
    money: int


def parse_get_item(data: bytes) -> GetItemCommand:
    """Parse the client's GETITEM ack for a delivered item."""
    command = unpack_command_ex(data)
    if command.code != SM_TRANSCODE_GETITEM:
        raise ProtocolError("GETITEM invalid code")
    checksum = command.sparam & 0xFFFFFFFF
    money = (
        command.eparam ^ SM_TRANSCODE_GETITEM ^ checksum
    ) & 0xFFFFFFFF
    return GetItemCommand(
        code=command.wparam & 0xFFFFFFFF,
        head=command.lparam & 0xFFFFFFFF,
        checksum=checksum,
        money=money,
    )


# ---------------------------------------------------------------------------
# Itens no chão: smTRANSCODE_PLAYITEM / PUTITEM (ação) / THROWITEM
# ---------------------------------------------------------------------------

TRANS_ITEM_SIZE = 92
TRANS_ITEM_MAX = 16
PLAY_ITEMS_HEADER_SIZE = 16
ACTION_ITEM_SIZE = 28


@dataclass(frozen=True)
class PlayItem:
    item_code: int
    x: int
    y: int
    z: int
    name: str = ""
    state: int = 1
    type: int = 0


def pack_play_items(items: Sequence[PlayItem]) -> bytes:
    """smTRANS_ITEMS: lista de itens exibidos no chão."""
    if len(items) > TRANS_ITEM_MAX:
        raise ValueError("too many play items")
    body = b"".join(
        struct.pack(
            "<6i",
            item.state,
            item.type,
            item.item_code,
            item.x,
            item.y,
            item.z,
        )
        + encode_cstr(item.name, 64)
        + struct.pack("<i", 0)
        for item in items
    )
    return (
        struct.pack(
            "<4i",
            PLAY_ITEMS_HEADER_SIZE + len(body),
            SM_TRANSCODE_PLAYITEM,
            1,
            len(items),
        )
        + body
    )


@dataclass(frozen=True)
class ActionItem:
    size: int
    code: int
    state: int
    x: int
    y: int
    z: int
    stage_area: int


def parse_action_item(data: bytes) -> ActionItem:
    """smTRANS_ACITON_ITEM: tentativa de pegar um item do chão."""
    if len(data) < ACTION_ITEM_SIZE:
        raise ProtocolError("smTRANS_ACITON_ITEM too short")
    item = ActionItem(*struct.unpack_from("<7i", data, 0))
    if item.size != ACTION_ITEM_SIZE:
        raise ProtocolError("smTRANS_ACITON_ITEM invalid size")
    if item.code != SM_TRANSCODE_PUTITEM:
        raise ProtocolError("smTRANS_ACITON_ITEM invalid code")
    return item


@dataclass(frozen=True)
class ThrownItemInfo:
    item: bytes
    item_code: int
    item_head: int
    item_checksum: int
    x: int
    y: int
    z: int
    se_codes: tuple[int, int, int, int]


def parse_throw_item(data: bytes) -> ThrownItemInfo:
    """TRANS_ITEMINFO enviado pelo cliente ao largar um item."""
    if len(data) < TRANS_ITEMINFO_SIZE:
        raise ProtocolError("TRANS_ITEMINFO too short")
    size, code = struct.unpack_from("<2i", data, 0)
    if size != TRANS_ITEMINFO_SIZE:
        raise ProtocolError("TRANS_ITEMINFO invalid size")
    if code != SM_TRANSCODE_THROWITEM:
        raise ProtocolError("TRANS_ITEMINFO invalid code")
    item = data[
        TRANS_ITEMINFO_INFO_OFFSET : TRANS_ITEMINFO_INFO_OFFSET + 532
    ]
    item_head = struct.unpack_from("<I", item, 4)[0]
    item_checksum = struct.unpack_from("<I", item, 16)[0]
    item_code = struct.unpack_from("<I", item, 24)[0]
    x, y, z = struct.unpack_from("<3i", data, 540)
    se_codes = struct.unpack_from("<4I", data, 552)
    return ThrownItemInfo(
        item=item,
        item_code=item_code,
        item_head=item_head,
        item_checksum=item_checksum,
        x=x,
        y=y,
        z=z,
        se_codes=se_codes,
    )


def pack_shop_item_list(
    items: Sequence[bytes], item_kind: int = 3
) -> bytes:
    body = b"".join(items)
    return (
        _SHOP_ITEM_HEADER.pack(
            _SHOP_ITEM_HEADER.size + len(body),
            SM_TRANSCODE_SHOP_ITEMLIST,
            item_kind,
            len(items),
            0,
            0,
            0,
            0,
        )
        + body
    )


def pack_party_playupdate(
    master_serial: int, members: Sequence[PartyMember]
) -> bytes:
    size = _PARTY_PLAY_HEADER.size + _PARTY_PLAYINFO.size * len(members)
    packet = bytearray(
        _PARTY_PLAY_HEADER.pack(
            size,
            SM_TRANSCODE_PARTY_PLAYUPDATE,
            master_serial & 0xFFFFFFFF,
            0,
            len(members),
        )
    )
    for member in members:
        packet += _PARTY_PLAYINFO.pack(
            member.serial & 0xFFFFFFFF,
            member.level & 0xFFFFFFFF,
            member.life,
            member.life_max,
            member.x,
            member.z,
        )
    return bytes(packet)


# ---------------------------------------------------------------------------
# Record chunking: TRANS_RECORD_DATAS
# ---------------------------------------------------------------------------

_CHUNK_HEADER = struct.Struct("<5i")
_CHUNK_TRAILER = b"\x00" * 12


@dataclass(frozen=True)
class RecordChunk:
    size: int
    code: int
    count: int
    total: int
    trans_size: int
    data: bytes

    def to_bytes(self) -> bytes:
        return (
            _CHUNK_HEADER.pack(
                self.size, self.code, self.count, self.total, self.trans_size
            )
            + self.data
            + _CHUNK_TRAILER
        )


def append_record_item(data: bytes, item: RecordItem) -> bytes:
    if len(data) < RECORD_ITEM_DATA_OFFSET:
        raise ProtocolError("record too short for items")
    count = struct.unpack_from("<i", data, RECORD_ITEM_COUNT_OFFSET)[0]
    data_size = struct.unpack_from(
        "<i", data, RECORD_ITEM_DATA_SIZE_OFFSET
    )[0]
    if count < 0 or count >= RECORD_ITEM_MAX:
        raise ProtocolError("record item list is full")
    if data_size < 0 or RECORD_ITEM_DATA_OFFSET + data_size > len(data):
        raise ProtocolError("invalid record item data size")
    if len(item.info) > RECORD_ITEM_SIZE - 16:
        raise ValueError("record item info too large")
    raw = bytearray(RECORD_ITEM_SIZE)
    struct.pack_into(
        "<4i", raw, 0, item.item_count, item.x, item.y, item.position
    )
    raw[16 : 16 + len(item.info)] = item.info
    blob = encode_compress(bytes(raw))
    end = RECORD_ITEM_DATA_OFFSET + data_size
    if end + len(blob) > len(data):
        raise ProtocolError("record has no room for another item")
    result = bytearray(data)
    result[end : end + len(blob)] = blob
    struct.pack_into("<i", result, RECORD_ITEM_COUNT_OFFSET, count + 1)
    struct.pack_into(
        "<i", result, RECORD_ITEM_DATA_SIZE_OFFSET, data_size + len(blob)
    )
    return bytes(result)


def replace_record_items(
    data: bytes, items: Sequence[RecordItem]
) -> bytes:
    """Rewrite the record item block with ``items`` (same slots/format)."""
    if len(data) < RECORD_ITEM_DATA_OFFSET:
        raise ProtocolError("record too short for items")
    count = struct.unpack_from("<i", data, RECORD_ITEM_COUNT_OFFSET)[0]
    data_size = struct.unpack_from("<i", data, RECORD_ITEM_DATA_SIZE_OFFSET)[0]
    if count < 0 or count > RECORD_ITEM_MAX:
        raise ProtocolError("invalid record item count")
    if data_size < 0 or RECORD_ITEM_DATA_OFFSET + data_size > len(data):
        raise ProtocolError("invalid record item data size")
    if len(items) > RECORD_ITEM_MAX:
        raise ValueError("too many record items")
    result = bytearray(data)
    start = RECORD_ITEM_DATA_OFFSET
    result[start : start + data_size] = b"\x00" * data_size
    struct.pack_into("<i", result, RECORD_ITEM_COUNT_OFFSET, 0)
    struct.pack_into("<i", result, RECORD_ITEM_DATA_SIZE_OFFSET, 0)
    rebuilt = bytes(result)
    for item in items:
        rebuilt = append_record_item(rebuilt, item)
    return rebuilt


def pack_record_chunk(
    code: int,
    *,
    count: int,
    total: int,
    data: bytes,
    max_data: int = RECORD_CHUNK_SIZE,
) -> bytes:
    if len(data) > max_data:
        raise ValueError("record chunk too large")
    return RecordChunk(
        len(data) + 32, code, count, total, len(data), bytes(data)
    ).to_bytes()


def unpack_record_chunk(data: bytes) -> RecordChunk:
    if len(data) < _CHUNK_HEADER.size:
        raise ProtocolError("TRANS_RECORD_DATAS too short")
    size, code, count, total, trans_size = _CHUNK_HEADER.unpack_from(data, 0)
    if trans_size < 0 or trans_size > RECORD_CHUNK_SIZE:
        raise ProtocolError("invalid record chunk size")
    payload_end = _CHUNK_HEADER.size + trans_size
    if len(data) < payload_end:
        raise ProtocolError("record chunk payload truncated")
    return RecordChunk(
        size, code, count, total, trans_size, bytes(data[_CHUNK_HEADER.size:payload_end])
    )


def record_chunks(record: bytes) -> list[RecordChunk]:
    """Split a TRANS_RECORD_DATA blob the same way the legacy client does."""
    if len(record) < 8:
        raise ProtocolError("record too short")
    size = struct.unpack_from("<i", record, 0)[0]
    if size <= 0 or size > len(record) or size > TRANS_RECORD_DATA_SIZE:
        raise ProtocolError("invalid record size")
    total = size // RECORD_CHUNK_SIZE
    if size % RECORD_CHUNK_SIZE != 0 and size > RECORD_CHUNK_SIZE:
        total += 1
    chunks = []
    offset = 0
    count = 0
    while True:
        length = min(size - offset, RECORD_CHUNK_SIZE)
        payload = record[offset : offset + length]
        chunks.append(
            RecordChunk(
                length + 32,
                SM_TRANSCODE_RECORDDATA,
                count,
                total,
                length,
                bytes(payload),
            )
        )
        offset += length
        count += 1
        if offset >= size:
            break
    return chunks


class RecordAssembler:
    """Reassemble TRANS_RECORD_DATAS chunks sent by the legacy client."""

    def __init__(self, max_size: int = TRANS_RECORD_DATA_SIZE) -> None:
        self.max_size = max_size
        self.reset()

    def reset(self) -> None:
        self._buffer = bytearray(self.max_size)
        self._last_part = 0
        self._started = False

    def feed(self, chunk: RecordChunk) -> bytes | None:
        if chunk.trans_size < 0 or chunk.trans_size > RECORD_CHUNK_SIZE:
            raise ProtocolError("invalid chunk payload size")
        if chunk.count < 0:
            raise ProtocolError("invalid chunk index")
        offset = chunk.count * RECORD_CHUNK_SIZE
        if offset + chunk.trans_size > self.max_size:
            raise ProtocolError("record exceeds maximum size")
        if chunk.count > 0:
            if not self._started or self._last_part != chunk.count - 1:
                raise ProtocolError("out-of-order record chunk")
        elif self._started and self._last_part != 0:
            raise ProtocolError("unexpected record restart")

        self._started = True
        self._buffer[offset : offset + chunk.trans_size] = chunk.data
        self._last_part = chunk.count

        if chunk.count >= max(chunk.total - 1, 0):
            if struct.unpack_from("<i", self._buffer, RECORD_CODE_OFFSET)[0] != (
                SM_TRANSCODE_RECORDDATA
            ):
                raise ProtocolError("record payload code mismatch")
            size = struct.unpack_from("<i", self._buffer, 0)[0]
            if size <= 0 or size > self.max_size:
                raise ProtocolError("invalid record size")
            result = bytes(self._buffer)
            self.reset()
            return result
        return None


# ---------------------------------------------------------------------------
# Client packet encryption (smwsock.cpp DecodePacket/EncodePacket2)
# ---------------------------------------------------------------------------

def encode_packet(
    packet: bytes,
    *,
    key: int = 0,
    packet_count: int = 0x10,
    pass_xor: int = PACKET_PASS_XOR,
) -> bytes:
    """Encode a size-prefixed packet the way the legacy client does.

    This mirrors ``smWINSOCK::Send2`` with the English client's
    ``_PACKET_PASS_XOR``.  It is primarily useful for protocol tests and
    capture/replay tools.
    """
    if len(packet) < 8:
        raise ProtocolError("packet too short")
    size = struct.unpack_from("<i", packet, 0)[0]
    if size != len(packet):
        raise ProtocolError("packet size mismatch")

    dw_key = ((key & 0xFFFF) | SM_TRANSCODE_ENCODE_PACKET) & 0xFFFFFFFF
    s_key = ((dw_key << 16) | (packet_count & 0xFFFF)) & 0xFFFFFFFF
    encoded = bytearray(size + ENCODE_HEADER_SIZE)
    struct.pack_into("<i", encoded, 0, size + ENCODE_HEADER_SIZE)
    struct.pack_into("<I", encoded, 8, s_key)

    r_key = ((s_key >> 4) + size) & 0xFFFFFFFF
    b_near = ((packet_count & 0xFFFF) + dw_key) & 0xFF
    total = 0
    for count in range(4, size):
        byte = packet[count]
        total = (total + byte) & 0xFFFF
        encoded_byte = (
            byte ^ (r_key & 0xFF) ^ b_near
        ) & 0xFF
        encoded[count + ENCODE_HEADER_SIZE] = encoded_byte
        r_key = (r_key + count * (count >> 1)) & 0xFFFFFFFF
        b_near = (encoded_byte ^ (pass_xor & 0xFF)) & 0xFF

    struct.pack_into(
        "<I", encoded, 4, (dw_key & 0xFFFF0000) | total
    )
    return bytes(encoded)


def decode_packet(
    packet: bytes, *, pass_xor: int = PACKET_PASS_XOR
) -> bytes:
    """Decrypt a packet produced by the legacy client's ``Send2``.

    The outer packet keeps the original size at offset 0, a checksum at
    offset 4 and the key/counter at offset 8.  The original packet bytes
    from offset 4 onward are encrypted and start at offset 12.
    """
    if len(packet) < 8 + 8:
        raise ProtocolError("encoded packet too short")
    outer_size = struct.unpack_from("<i", packet, 0)[0]
    if outer_size != len(packet):
        raise ProtocolError("encoded packet size mismatch")
    size = outer_size - ENCODE_HEADER_SIZE
    if size < 8:
        raise ProtocolError("encoded packet payload too short")

    checksum = struct.unpack_from("<I", packet, 4)[0]
    s_key = struct.unpack_from("<I", packet, 8)[0]
    dw_key = s_key >> 16
    packet_count = s_key & 0xFFFF

    r_key = ((s_key >> 4) + size) & 0xFFFFFFFF
    b_near = (packet_count + dw_key) & 0xFF
    decoded = bytearray(size)
    struct.pack_into("<i", decoded, 0, size)

    total = 0
    for count in range(4, size):
        encoded_byte = packet[count + ENCODE_HEADER_SIZE]
        byte = (encoded_byte ^ (r_key & 0xFF) ^ b_near) & 0xFF
        decoded[count] = byte
        r_key = (r_key + count * (count >> 1)) & 0xFFFFFFFF
        b_near = (encoded_byte ^ (pass_xor & 0xFF)) & 0xFF
        total = (total + byte) & 0xFFFF

    if (checksum & 0xFFFF) != total:
        raise ProtocolError("encoded packet checksum mismatch")
    return bytes(decoded)


def split_packets(
    buffer: bytes, *, max_packet_size: int = 1 << 20
) -> tuple[list[bytes], bytes]:
    """Extract size-prefixed packets from a stream buffer."""
    packets: list[bytes] = []
    offset = 0
    length = len(buffer)
    while length - offset >= 4:
        size = struct.unpack_from("<i", buffer, offset)[0]
        if size < 8 or size > max_packet_size:
            raise ProtocolError(f"invalid packet size: {size}")
        if length - offset < size:
            break
        packets.append(bytes(buffer[offset : offset + size]))
        offset += size
    return packets, bytes(buffer[offset:])


# ---------------------------------------------------------------------------
# Record metadata helpers
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class RecordHeader:
    size: int
    code: int
    header: str
    name: str
    model_name: str
    model_name2: str
    object_serial: int
    job_code: int
    level: int
    strength: int
    spirit: int
    talent: int
    dexterity: int
    health: int
    life: int
    life_max: int
    mana: int
    mana_max: int
    stamina: int
    stamina_max: int
    weight: int
    weight_max: int
    money: int
    potion_space: int
    brood: int
    start_field: int
    pos_x: int
    pos_z: int
    save_time: int
    state_point: int = 0


def _read_cstr(data: bytes, offset: int, size: int) -> str:
    return decode_cstr(data[offset : offset + size])


VITAL_MAX = 0xFFFF


def vital_value(raw: int) -> int:
    """Vida/mana/stamina/peso são inteiros de 16 bits sem sinal na prática."""
    return raw & VITAL_MAX


def parse_record_header(data: bytes) -> RecordHeader:
    required = max(
        SAVE_SAVE_TIME_OFFSET + 4,
        CHAR_BROOD_OFFSET + 4,
        CHAR_MODEL2_OFFSET + 64,
        CHAR_HEALTH_OFFSET + 4,
        CHAR_STAMINA_OFFSET + 4,
        CHAR_STATE_POINT_OFFSET + 4,
    )
    if len(data) < required:
        raise ProtocolError("record too short")
    return RecordHeader(
        size=struct.unpack_from("<i", data, 0)[0],
        code=struct.unpack_from("<i", data, RECORD_CODE_OFFSET)[0],
        header=_read_cstr(data, RECORD_HEADER_OFFSET, 8),
        name=_read_cstr(data, CHAR_NAME_OFFSET, 32),
        model_name=_read_cstr(data, CHAR_MODEL_OFFSET, 64),
        model_name2=_read_cstr(data, CHAR_MODEL2_OFFSET, 64),
        object_serial=struct.unpack_from("<I", data, CHAR_OBJECT_SERIAL_OFFSET)[0],
        job_code=struct.unpack_from("<I", data, CHAR_JOB_OFFSET)[0],
        level=struct.unpack_from("<i", data, CHAR_LEVEL_OFFSET)[0],
        strength=struct.unpack_from("<i", data, CHAR_STRENGTH_OFFSET)[0],
        spirit=struct.unpack_from("<i", data, CHAR_SPIRIT_OFFSET)[0],
        talent=struct.unpack_from("<i", data, CHAR_TALENT_OFFSET)[0],
        dexterity=struct.unpack_from("<i", data, CHAR_DEXTERITY_OFFSET)[0],
        health=struct.unpack_from("<i", data, CHAR_HEALTH_OFFSET)[0],
        life=vital_value(struct.unpack_from("<2h", data, CHAR_LIFE_OFFSET)[0]),
        life_max=vital_value(struct.unpack_from("<2h", data, CHAR_LIFE_OFFSET)[1]),
        mana=vital_value(struct.unpack_from("<2h", data, CHAR_MANA_OFFSET)[0]),
        mana_max=vital_value(struct.unpack_from("<2h", data, CHAR_MANA_OFFSET)[1]),
        stamina=vital_value(struct.unpack_from("<2h", data, CHAR_STAMINA_OFFSET)[0]),
        stamina_max=vital_value(struct.unpack_from("<2h", data, CHAR_STAMINA_OFFSET)[1]),
        weight=vital_value(struct.unpack_from("<2h", data, CHAR_WEIGHT_OFFSET)[0]),
        weight_max=vital_value(struct.unpack_from("<2h", data, CHAR_WEIGHT_OFFSET)[1]),
        money=struct.unpack_from("<i", data, CHAR_MONEY_OFFSET)[0],
        potion_space=struct.unpack_from(
            "<i", data, CHAR_POTION_SPACE_OFFSET
        )[0],
        brood=struct.unpack_from("<I", data, CHAR_BROOD_OFFSET)[0],
        state_point=struct.unpack_from("<i", data, CHAR_STATE_POINT_OFFSET)[0],
        start_field=struct.unpack_from("<i", data, SAVE_PLAY_STAGE_OFFSET)[0],
        pos_x=struct.unpack_from("<i", data, SAVE_POS_X_OFFSET)[0],
        pos_z=struct.unpack_from("<i", data, SAVE_POS_Z_OFFSET)[0],
        save_time=struct.unpack_from("<i", data, SAVE_SAVE_TIME_OFFSET)[0],
    )


@dataclass(frozen=True)
class RecordSkills:
    points: tuple[int, ...]
    tier5: tuple[int, ...]

    @property
    def regular(self) -> int:
        return sum(self.points[1:13])

    @property
    def elite(self) -> int:
        return (
            self.points[0]
            + sum(self.points[13:16])
            + sum(self.tier5)
        )


@dataclass(frozen=True)
class RecordPremiumBuffs:
    beginner_time: int = 0
    beginner_info: int = 0
    beginner_hpmp: int = 0
    beginner_absorb: int = 0
    beginner_day: int = 0
    xmas_time: int = 0
    xmas_info: int = 0
    xmas_hpmp: int = 0
    xmas_absorb: int = 0

    def to_dict(self) -> dict[str, int]:
        return {
            "beginner_time": self.beginner_time,
            "beginner_info": self.beginner_info,
            "beginner_hpmp": self.beginner_hpmp,
            "beginner_absorb": self.beginner_absorb,
            "beginner_day": self.beginner_day,
            "xmas_time": self.xmas_time,
            "xmas_info": self.xmas_info,
            "xmas_hpmp": self.xmas_hpmp,
            "xmas_absorb": self.xmas_absorb,
        }


PREMIUM_BUFF_RECORD_SIZE = 9 * 4


def parse_record_premium_buffs(data: bytes) -> RecordPremiumBuffs:
    required = SAVE_XMAS_HAT_OFFSET + 16
    if len(data) < required:
        raise ProtocolError("record too short for premium buffs")
    values = struct.unpack_from(
        "<9I", data, SAVE_BEGINNER_BUFF_OFFSET
    )
    return RecordPremiumBuffs(*values)


def write_record_premium_buffs(
    data: bytearray, buffs: RecordPremiumBuffs
) -> None:
    required = SAVE_XMAS_HAT_OFFSET + 16
    if len(data) < required:
        raise ProtocolError("record too short for premium buffs")
    struct.pack_into(
        "<9I",
        data,
        SAVE_BEGINNER_BUFF_OFFSET,
        buffs.beginner_time & 0xFFFFFFFF,
        buffs.beginner_info & 0xFFFFFFFF,
        buffs.beginner_hpmp & 0xFFFFFFFF,
        buffs.beginner_absorb & 0xFFFFFFFF,
        buffs.beginner_day & 0xFFFFFFFF,
        buffs.xmas_time & 0xFFFFFFFF,
        buffs.xmas_info & 0xFFFFFFFF,
        buffs.xmas_hpmp & 0xFFFFFFFF,
        buffs.xmas_absorb & 0xFFFFFFFF,
    )


def parse_record_skills(data: bytes) -> RecordSkills:
    required = max(
        SAVE_SKILL_OFFSET + RECORD_SKILL_COUNT,
        SAVE_SKILL5_OFFSET + RECORD_SKILL5_COUNT,
    )
    if len(data) < required:
        raise ProtocolError("record too short for skills")
    return RecordSkills(
        points=struct.unpack_from(
            f"<{RECORD_SKILL_COUNT}B", data, SAVE_SKILL_OFFSET
        ),
        tier5=struct.unpack_from(
            f"<{RECORD_SKILL5_COUNT}B", data, SAVE_SKILL5_OFFSET
        ),
    )


QUEST_SKILL_POINTS = ((2, 55, 1), (4, 70, 1), (8, 80, 2))


def quest_skill_points(level: int, level_quest_log: int) -> int:
    """Espelha GetSkillPoint_LevelQuest do cliente."""
    return sum(
        points
        for bit, required, points in QUEST_SKILL_POINTS
        if level_quest_log & bit and level >= required
    )


STATE_POINT_BASE = 99
STATE_POINT_PER_LEVEL = 5
QUEST_STATE_POINT_BITS = (1, 4, 8, 64, 128)


def quest_state_points(level: int, level_quest_log: int) -> int:
    """Espelha GetStatePoint_LevelQuest do legado (record.cpp)."""
    points = 0
    if level_quest_log & 1 and level >= 30:
        points += 5
    if level_quest_log & 4 and level >= 70:
        points += 5
    if level_quest_log & 8 and level >= 80:
        points += 5
    if level_quest_log & 64 and level >= 80:
        points += (level - 79) * 2
    if level_quest_log & 128 and level >= 90:
        points += (level - 89) * 3
    return points


def state_point_budget(level: int, level_quest_log: int = 0) -> int:
    """Orçamento total de atributos: 99 + (nível-1)*5 + bônus de quests."""
    level = max(1, int(level))
    return (
        STATE_POINT_BASE
        + (level - 1) * STATE_POINT_PER_LEVEL
        + quest_state_points(level, int(level_quest_log))
    )


def skill_point_issues(
    level: int,
    skills: RecordSkills,
    level_quest_log: int = 0,
) -> tuple[str, ...]:
    """Espelha CheckSkillPoint: 10 por skill e orçamento por nível."""
    issues: list[str] = []
    for index, value in enumerate(skills.points):
        if value > SKILL_POINT_MAX:
            issues.append(f"skill[{index}]={value}>{SKILL_POINT_MAX}")
    for index, value in enumerate(skills.tier5):
        if value > SKILL_POINT_MAX:
            issues.append(f"tier5[{index}]={value}>{SKILL_POINT_MAX}")
    allowed_regular = 0
    if level >= 10:
        allowed_regular = (level - 8) // 2 + quest_skill_points(
            level, level_quest_log
        )
    if skills.regular > allowed_regular:
        issues.append(
            f"skill points {skills.regular}>{allowed_regular}"
        )
    allowed_elite = 0
    if level >= 60:
        allowed_elite = (level - 58) // 2
    if skills.elite > allowed_elite:
        issues.append(
            f"elite points {skills.elite}>{allowed_elite}"
        )
    return tuple(issues)


@dataclass(frozen=True)
class RecordItem:
    item_count: int
    x: int
    y: int
    position: int
    info: bytes
    code: int
    head: int
    checksum: int
    price: int
    weight: int
    name: str


@dataclass(frozen=True)
class ThrownItem:
    code: int
    head: int
    checksum: int


def parse_throw_items(data: bytes) -> tuple[ThrownItem, ...]:
    if len(data) < RECORD_THROW_ITEM_COUNT_OFFSET + 4:
        raise ProtocolError("record too short for thrown items")
    count = struct.unpack_from(
        "<i", data, RECORD_THROW_ITEM_COUNT_OFFSET
    )[0]
    if count < 0 or count > THROW_ITEM_INFO_MAX:
        raise ProtocolError("invalid thrown item count")
    return tuple(
        ThrownItem(*struct.unpack_from(
            "<3I", data, RECORD_THROW_ITEMS_OFFSET + index * THROW_ITEM_INFO_SIZE
        ))
        for index in range(count)
    )


def parse_record_items(data: bytes) -> tuple[RecordItem, ...]:
    if len(data) < RECORD_ITEM_DATA_OFFSET:
        raise ProtocolError("record too short for items")
    count = struct.unpack_from("<i", data, RECORD_ITEM_COUNT_OFFSET)[0]
    data_size = struct.unpack_from(
        "<i", data, RECORD_ITEM_DATA_SIZE_OFFSET
    )[0]
    if count < 0 or count > RECORD_ITEM_MAX:
        raise ProtocolError("invalid record item count")
    if data_size < 0 or RECORD_ITEM_DATA_OFFSET + data_size > len(data):
        raise ProtocolError("invalid record item data size")
    cursor = RECORD_ITEM_DATA_OFFSET
    end = cursor + data_size
    items = []
    for _ in range(count):
        if cursor + 4 > end:
            raise ProtocolError("record item missing size")
        compressed_size = struct.unpack_from("<i", data, cursor)[0]
        if compressed_size < 4 or cursor + compressed_size > end:
            raise ProtocolError("invalid record item size")
        raw, _ = decode_compress(
            data[cursor : cursor + compressed_size], RECORD_ITEM_SIZE
        )
        if len(raw) < RECORD_ITEM_SIZE:
            raise ProtocolError("record item too short")
        info = raw[16:RECORD_ITEM_SIZE]
        items.append(
            RecordItem(
                item_count=struct.unpack_from("<i", raw, 0)[0],
                x=struct.unpack_from("<i", raw, 4)[0],
                y=struct.unpack_from("<i", raw, 8)[0],
                position=struct.unpack_from("<i", raw, 12)[0],
                info=info,
                code=struct.unpack_from("<I", info, 24)[0],
                head=struct.unpack_from("<I", info, 4)[0],
                checksum=struct.unpack_from("<I", info, 16)[0],
                price=struct.unpack_from("<i", info, 64)[0],
                weight=struct.unpack_from("<i", info, 60)[0],
                name=_read_cstr(info, 28, 32),
            )
        )
        cursor += compressed_size
    if cursor != end:
        raise ProtocolError("record item data mismatch")
    return tuple(items)


def set_record_save_time(data: bytearray, timestamp: int) -> None:
    if len(data) < SAVE_SAVE_TIME_OFFSET + 4:
        raise ProtocolError("record too short")
    struct.pack_into("<i", data, SAVE_SAVE_TIME_OFFSET, timestamp)


def build_record(
    *,
    size: int | None = None,
    name: str = "",
    model_name: str = "",
    model_name2: str = "",
    job_code: int = 0,
    level: int = 1,
    strength: int = 0,
    spirit: int = 0,
    talent: int = 0,
    dexterity: int = 0,
    health: int = 0,
    life: int = 0,
    life_max: int = 0,
    mana: int = 0,
    mana_max: int = 0,
    stamina: int = 0,
    stamina_max: int = 0,
    weight: int = 0,
    weight_max: int = 0,
    brood: int = 0,
    armor_code: int = 0,
    start_field: int = 1,
    pos_x: int = 0,
    pos_z: int = 0,
    object_serial: int = 0,
    money: int = 0,
    potion_space: int = 0,
    save_time: int = 0,
    state_point: int = 0,
    skill_points: tuple[int, ...] = (),
    tier5_points: tuple[int, ...] = (),
    level_quest_log: int = 0,
    premium_buffs: RecordPremiumBuffs | None = None,
) -> bytes:
    """Build a minimal valid TRANS_RECORD_DATA payload for tests/tools."""
    if size is None:
        size = SR_RECORD_DEFAULT_SIZE
    if size < RECORD_GAME_SAVE_OFFSET or size > TRANS_RECORD_DATA_SIZE:
        raise ValueError("invalid record size")
    data = bytearray(TRANS_RECORD_DATA_SIZE)
    struct.pack_into("<i", data, 0, size)
    struct.pack_into("<i", data, RECORD_CODE_OFFSET, SM_TRANSCODE_RECORDDATA)
    data[RECORD_HEADER_OFFSET : RECORD_HEADER_OFFSET + 8] = encode_cstr(
        RECORD_HEADER, 8
    )
    data[CHAR_NAME_OFFSET : CHAR_NAME_OFFSET + 32] = encode_cstr(name, 32)
    data[CHAR_MODEL_OFFSET : CHAR_MODEL_OFFSET + 64] = encode_cstr(model_name, 64)
    data[CHAR_MODEL2_OFFSET : CHAR_MODEL2_OFFSET + 64] = encode_cstr(
        model_name2, 64
    )
    struct.pack_into("<I", data, CHAR_OBJECT_SERIAL_OFFSET, object_serial)
    struct.pack_into("<I", data, CHAR_JOB_OFFSET, job_code)
    struct.pack_into("<i", data, CHAR_LEVEL_OFFSET, level)
    struct.pack_into("<i", data, CHAR_STRENGTH_OFFSET, strength)
    struct.pack_into("<i", data, CHAR_SPIRIT_OFFSET, spirit)
    struct.pack_into("<i", data, CHAR_TALENT_OFFSET, talent)
    struct.pack_into("<i", data, CHAR_DEXTERITY_OFFSET, dexterity)
    struct.pack_into("<i", data, CHAR_HEALTH_OFFSET, health)
    struct.pack_into("<2h", data, CHAR_LIFE_OFFSET, life, life_max)
    struct.pack_into("<2h", data, CHAR_MANA_OFFSET, mana, mana_max)
    struct.pack_into("<2h", data, CHAR_STAMINA_OFFSET, stamina, stamina_max)
    struct.pack_into("<2h", data, CHAR_WEIGHT_OFFSET, weight, weight_max)
    struct.pack_into("<i", data, CHAR_MONEY_OFFSET, money)
    struct.pack_into("<i", data, CHAR_POTION_SPACE_OFFSET, potion_space)
    struct.pack_into("<i", data, CHAR_STATE_POINT_OFFSET, state_point)
    struct.pack_into("<I", data, CHAR_BROOD_OFFSET, brood)
    struct.pack_into("<i", data, SAVE_PLAY_STAGE_OFFSET, start_field)
    struct.pack_into("<i", data, SAVE_POS_X_OFFSET, pos_x)
    struct.pack_into("<i", data, SAVE_POS_Z_OFFSET, pos_z)
    struct.pack_into("<i", data, SAVE_SAVE_TIME_OFFSET, save_time)
    if len(skill_points) > RECORD_SKILL_COUNT:
        raise ValueError("too many skill points")
    if len(tier5_points) > RECORD_SKILL5_COUNT:
        raise ValueError("too many tier 5 skill points")
    struct.pack_into(
        f"<{RECORD_SKILL_COUNT}B",
        data,
        SAVE_SKILL_OFFSET,
        *(tuple(skill_points) + (0,) * (RECORD_SKILL_COUNT - len(skill_points))),
    )
    struct.pack_into(
        f"<{RECORD_SKILL5_COUNT}B",
        data,
        SAVE_SKILL5_OFFSET,
        *(tuple(tier5_points) + (0,) * (RECORD_SKILL5_COUNT - len(tier5_points))),
    )
    struct.pack_into("<I", data, SAVE_LEVEL_QUEST_LOG_OFFSET, level_quest_log)
    if premium_buffs is not None:
        write_record_premium_buffs(data, premium_buffs)
    return bytes(data[:size])


# ---------------------------------------------------------------------------
# Checksums / login safe key
# ---------------------------------------------------------------------------

def get_speed_sum(name: str | bytes) -> int:
    raw = name if isinstance(name, bytes) else str(name).encode(ENCODING)
    sum2 = 0
    dw_sum = 0
    count = 0
    for byte in raw:
        if 0x61 <= byte <= 0x7A:
            byte -= 0x20
        sum2 = (sum2 + byte * (count + 1)) & 0xFFFFFFFF
        dw_sum = (dw_sum + byte * (count * count)) & 0xFFFFFFFF
        count += 1
    return ((dw_sum << 24) | ((count & 0xFFFFFFFF) << 16) | sum2) & 0xFFFFFFFF


def login_safe_key(
    object_serial: int,
    *,
    speed_sum_code: int = 0,
    char_name: str | bytes = "",
) -> int:
    code = speed_sum_code & 0xFFFFFFFF
    if code == 0:
        code = get_speed_sum(char_name)
    code2 = (object_serial ^ LOGIN_SERVER_KEY) & 0xFFFFFFFF
    rotated = (
        (code2 >> LOGIN_SERVER_SHIFT)
        | ((code2 << (32 - LOGIN_SERVER_SHIFT)) & 0xFFFFFFFF)
    ) & 0xFFFFFFFF
    return (code * rotated) & 0xFFFFFFFF


__all__ = [
    "to_signed32",
    "parse_using_items",
    "parse_process_info",
    "parse_player_info",
    "parse_play_data",
    "parse_total_exp_money",
    "parse_clan_web",
    "pack_clan_web",
    "pack_clan_web_parts",
    "pack_clan_update",
    "parse_clan_mark",
    "pack_clan_mark",
    "is_valid_clan_mark_bmp",
    "parse_play_position",
    "vital_value",
    "VITAL_MAX",
    "pack_play_position",
    "parse_chat_message",
    "pack_chat_message",
    "pack_player_info",
    "pack_party_release",
    "pack_shop_item_list",
    "pack_buy_shop_item",
    "parse_buy_shop_item",
    "pack_sell_shop_item",
    "parse_sell_shop_item",
    "pack_put_item",
    "parse_get_item",
    "GetItemCommand",
    "pack_play_items",
    "PlayItem",
    "parse_action_item",
    "ActionItem",
    "parse_throw_item",
    "ThrownItemInfo",
    "TRANS_ITEM_SIZE",
    "TRANS_ITEM_MAX",
    "parse_trade_header",
    "parse_trade_item_key",
    "pack_party_request",
    "pack_party_playupdate",
    "pack_party_update",
    "pack_whisper_message",
    "pack_server_chat_message",
    "ClanWebPacket",
    "ClanMarkPacket",
    "PlayPosition",
    "AttackDamage",
    "ChatMessagePacket",
    "PlayBuff",
    "PlayData",
    "TotalExpMoney",
    "UsingItemList",
    "UsingItem",
    "ProcessInfo",
    "PlayerInfo",
    "SM_TRANSCODE_CLAN_MARKUP",
    "SM_TRANSCODE_CLAN_WEBREPLY",
    "SM_TRANSCODE_CLAN_WEBREQ",
    "SM_TRANSCODE_CLAN_UIREQ",
    "SM_TRANSCODE_CLAN_UIREPLY",
    "SM_TRANSCODE_CLAN_UPDATE",
    "SM_TRANSCODE_CHATMESSAGE",
    "SM_TRANSCODE_PARTY_POTION",
    "SM_TRANSCODE_SHOP_ITEMLIST",
    "SM_TRANSCODE_SKILL_MENU",
    "SM_TRANSCODE_OPEN_CLANMENU",
    "SM_TRANSCODE_PLAYITEM",
    "SM_TRANSCODE_PUTITEM",
    "SM_TRANSCODE_THROWITEM",
    "SM_TRANSCODE_GETITEM",
    "SM_TRANSCODE_SHOPTITEM",
    "SM_TRANSCODE_SHOP_SELLITEM",
    "SM_TRANSCODE_ATTACK_DAMAGE",
    "SM_TRANSCODE_TRADEITEMS",
    "SM_TRANSCODE_TRADE_REQUST",
    "SM_TRANSCODE_TRADE_ITEMKEY",
    "SM_TRANSCODE_TRADE_READYITEM",
    "SM_TRANSCODE_SAVETHROWMONEY",
    "SM_TRANSCODE_PARTY_UPDATE",
    "SM_TRANSCODE_PARTY_REQUEST",
    "SM_TRANSCODE_PARTY_JOIN",
    "SM_TRANSCODE_PARTY_PLAYUPDATE",
    "SM_TRANSCODE_PARTY_RELEASE",
    "SM_TRANSCODE_PARTY_COMMAND",
    "SM_TRANSCODE_ADDEXP",
    "SM_TRANSCODE_ADDEXP_PARTY",
    "SM_TRANSCODE_HEALING",
    "SM_TRANSCODE_DEAD_PLAYER",
    "SM_TRANSCODE_PARTY_CHATMSG",
    "SM_TRANSCODE_WHISPERMESSAGE",
    "SM_TRANSCODE_POSITION",
    "SM_TRANSCODE_INVEN_POSITION2",
    "SM_TRANSCODE_INVEN_POSITION",
    "SM_TRANSCODE_PROCESS_TIMEMAX",
    "SM_TRANSCODE_PROCESSINFO",
    "SM_TRANSCODE_CHECK_NETSTATE",
    "SM_TRANSCODE_CHECK_NETSTATE2",
    "SM_TRANSCODE_CHECK_NETSTATE3",
    "SM_TRANSCODE_CHECK_NETSTATE4",
    "SM_TRANSCODE_CHECK_NETSTATE5",
    "SM_TRANSCODE_SET_OBJSERIAL",
    "SM_TRANSCODE_PLAYERINFO",
    "SM_TRANSCODE_GETPLAYERINFO",
    "SM_TRANSCODE_CONNECTED",
    "SM_TRANSCODE_SET_BLACKLIST",
    "SM_TRANSCODE_USEITEM_CODE",
    "SM_TRANSCODE_PLAYDATA1",
    "SM_TRANSCODE_PLAYDATAGROUP",
    "SM_TRANSCODE_TRANSPLAYDATA",
    "SM_TRANSCODE_NETWORK_QUALITY",
    "SM_TRANSCODE_CONT_OBJSERIAL",
    "SM_TRANSCODE_CHECK_EXPMONEY",
    "TRANS_USINGITEM_ENTRY_SIZE",
    "TRANS_USINGITEM_MAX",
    "TRANS_USINGITEM_SIZE",
    "TRANS_PLAYDATA_SIZE",
    "SM_PLAYDATA_SIZE",
    "SM_PLAYDATA_GROUP_HEADER_SIZE",
    "TRANS_PLAYBUFF_SIZE",
    "TRANS_PLAYDATA_MAX_BUFFS",
    "TRANS_PLAY_POS_SIZE",
    "TRANS_ATTACK_DAMAGE_SIZE",
    "TRANS_CHATMESSAGE_SIZE",
    "CHAT_MESSAGE_HEADER_SIZE",
    "CHAT_MESSAGE_MAX",
    "TRANS_TOTAL_EXPMONEY_SIZE",
    "TRANS_CLAN_WEB_HEADER_SIZE",
    "TRANS_CLAN_WEB_SIZE",
    "CLAN_WEB_DATA_MAX",
    "TRANS_CLAN_MARK_HEADER_SIZE",
    "CLAN_MARK_FILE_SIZE",
    "CLAN_MARK_DATA_MAX",
    "TRANS_CLAN_MARK_SIZE",
    "SM_TRNAS_PLAYERINFO_SIZE",
    "CHAR_NAME_MAXLEN",
    "LOGIN_SERVER_KEY",
    "LOGIN_SERVER_SHIFT",
    "PLAY_CHAR_MAX",
    "ProtocolError",
    "RECORD_CHUNK_SIZE",
    "RECORD_HEADER",
    "SM_CHAR_INFO_SIZE",
    "SM_TRANSCODE_CONNECTED",
    "SM_TRANSCODE_DELRECORDDATA",
    "SM_TRANSCODE_ENCODE_MASK",
    "SM_TRANSCODE_ENCODE_PACKET",
    "SM_TRANSCODE_ENCODE_PACKET2",
    "SM_TRANSCODE_FAILCONNECT",
    "SM_TRANSCODE_FAILRECORDDATA",
    "SM_TRANSCODE_GETRECORDDATA",
    "SM_TRANSCODE_ID_GETUSERINFO",
    "SM_TRANSCODE_ID_SETUSERINFO",
    "SM_TRANSCODE_INSRECORDDATA",
    "SM_TRANSCODE_ISRECORDDATA",
    "SM_TRANSCODE_PT_EVENTS",
    "SM_TRANSCODE_VERSION",
    "SERVER_LIMIT_VERSION",
    "SM_TRANSCODE_RECORDDATA",
    "SM_TRANSCODE_RECORDRESULT",
    "SM_TRANSCODE_SERVER_INFO",
    "SM_TRANSCODE_SYSTEM",
    "SR_RECORD_DEFAULT_SIZE",
    "SR_RECORD_MEMORY_SIZE",
    "TRANS_RECORD_DATA_SIZE",
    "TRANS_SERVER_MAX",
    "TRANS_USERCHAR_INFO_SIZE",
    "TCP_SERVPORT",
    "CharCommand",
    "CharCommand2",
    "CharacterSummary",
    "RecordAssembler",
    "RecordChunk",
    "RecordHeader",
    "RecordSkills",
    "RecordPremiumBuffs",
    "RecordItem",
    "ServerEndpoint",
    "ServerList",
    "ThrownItem",
    "TransCommand",
    "CommandEx",
    "unpack_command_ex",
    "UserCharInfo",
    "build_record",
    "append_record_item",
    "decode_cstr",
    "decode_packet",
    "encode_cstr",
    "encode_packet",
    "get_speed_sum",
    "login_safe_key",
    "pack_char_command",
    "pack_char_command2",
    "pack_command",
    "pack_events_packet",
    "PACKET_PASS_XOR",
    "pack_record_chunk",
    "pack_version_packet",
    "pack_server_list",
    "pack_user_char_info",
    "parse_record_header",
    "parse_record_skills",
    "quest_skill_points",
    "quest_state_points",
    "state_point_budget",
    "skill_point_issues",
    "parse_record_items",
    "replace_record_items",
    "parse_throw_items",
    "record_chunks",
    "set_record_save_time",
    "split_packets",
    "unpack_char_command",
    "unpack_char_command2",
    "unpack_command",
    "unpack_record_chunk",
    "unpack_server_list",
    "unpack_user_char_info",
    "SAVE_BEGINNER_BUFF_OFFSET",
    "SAVE_XMAS_HAT_OFFSET",
    "SM_TRANSCODE_BEGINNER_BUFF",
    "SM_TRANSCODE_GM_DECKOUT",
    "SM_TRANSCODE_PREMIUMITEM_INIT",
    "SM_TRANSCODE_XMAS_HAT",
    "parse_record_premium_buffs",
    "write_record_premium_buffs",
]
