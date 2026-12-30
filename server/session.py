"""Pure protocol/session handlers for the offline DataServer subset."""

from __future__ import annotations

import base64
import json
import logging
import math
import random
import re
import struct
import time
import uuid
import base64
import json
import logging
import random
import struct
import time
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Callable

from .config import ServerConfig
from .currency import CURRENCY_UNIT, CurrencyWallet
from .admin import (
    ACCESS_LEVEL_MAX,
    ACCESS_LEVEL_NAMES,
    ACCESS_LEVEL_PLAYER,
    ADMIN_LOGIN_LEVEL,
    ADMIN_LOGIN_NAME,
    ADMIN_LOGIN_PASSWORD,
    AdminPolicy,
)
from .anticheat import (
    AnticheatConfig,
    MovementLedger,
    RateAuditLog,
    RateTracker,
    ShadowEntry,
    ShadowTracker,
)
from .dialogue import NpcDialogue, TALK_RADIUS
from .clan import (
    CLAN_RANK_MEMBER,
    CLAN_RANK_NAMES,
    CLAN_RANK_OWNER,
    CLAN_RANK_VICE,
    ClanRegistry,
    ClanRules,
    clan_name_ok,
)
from .drops import DropLedger, DropRecord
from .force_orb import ForceOrbLedger, FORCE_ORB_DURATION_SECONDS
from . import postbox
from .gm_items import (
    GM_SET_EFFECTS,
    PREMIUM_ITEM_NAMES,
    select_deck,
    select_set_effect,
)
from .ground import GroundItems
from .skill_ledger import SkillLedgerStore
from .skills import get_skill
from .inventory import (
    EQUIPMENT_SLOTS,
    InventoryState,
    item_category,
    stats_from,
)
from .item_info import (
    ITEM_INFO_MONEY_OFFSET,
    MONEY_ITEM_CODE,
    ItemInfo,
    age_item_info,
    item_checksum,
    item_info_from_requirement,
    sell_price,
)
from .item_requirements import ItemRequirementCatalog
from .item_recovery import ItemRecoveryLog, ItemSnapshot, RecoveryRecord
from .passwords import OfflinePasswordStore
from .party import PartyRegistry
from .premium_buffs import (
    BEGINNER_BUFF_EVENT_CODE,
    COMBAT_PAUSE_SECONDS,
    XMAS_HAT_DROP_CHANCE,
    XMAS_HAT_ITEM_CODE,
    XMAS_HAT_ITEM_CODES,
    XMAS_HAT_USE_POTION_COUNT,
    beginner_visit,
    bonus_drop_percent,
    bonus_exp_percent,
    blessing_from_fields,
    buff_command_values,
    buff_status_payload,
    combat_window_open,
    gm_beginner_day_word,
    xmas_hat_blessing,
)
from .progress import LEVEL_MAX, PrestigeLedger, PrestigeState
from .quest import QuestLog
from .shop import SHOP_SLOT_MAX, ShopEntry, ShopLedger, ShopPurchase
from .sod import SodLedger, SodRules
from .trade import TradeCreditItem, TradeRegistry
from .warehouse import (
    SM_TRANSCODE_OPEN_WAREHOUSE,
    SM_TRANSCODE_WAREHOUSE,
    WAREHOUSE_BASE_MONEY,
    empty_warehouse,
    pack_new_warehouse_packet,
    pack_warehouse_packet,
    parse_warehouse_items,
    unpack_warehouse_packet,
    warehouse_money,
)
from .skill_damage import (
    Strike,
    attack_skill,
    buffed,
    cast_buff,
    critical_hit,
    monster_takes,
    range_critical,
    resist_part,
    resisted,
    skill_allowed,
    skill_damage,
    skill_element,
    VANISH as SKILL_PLAY_VANISH,
)
from .protocol import (
    pack_monster_attack,
    PLAY_CHAR_MAX,
    SM_CHAR_INFO_SIZE,
    ClanWebPacket,
    PlayData,
    PlayerInfo,
    ProtocolError,
    RecordAssembler,
    RecordItem,
    RecordPremiumBuffs,
    SM_TRANSCODE_CHECK_EXPMONEY,
    SM_TRANSCODE_CHECK_NETSTATE,
    SM_TRANSCODE_CHECK_NETSTATE2,
    SM_TRANSCODE_CHECK_NETSTATE3,
    SM_TRANSCODE_CHECK_NETSTATE4,
    SM_TRANSCODE_CHECK_NETSTATE5,
    SM_TRANSCODE_CHATMESSAGE,
    SM_TRANSCODE_CLAN_MARKUP,
    SM_TRANSCODE_CLAN_UIREPLY,
    SM_TRANSCODE_CLAN_UIREQ,
    SM_TRANSCODE_CLAN_WEBREPLY,
    SM_TRANSCODE_CLAN_WEBREQ,
    SM_TRANSCODE_CONNECTED,
    SM_TRANSCODE_CONT_OBJSERIAL,
    SM_TRANSCODE_DELRECORDDATA,
    SM_TRANSCODE_INVEN_POSITION,
    SM_TRANSCODE_INVEN_POSITION2,
    SM_TRANSCODE_NETWORK_QUALITY,
    SM_TRANSCODE_PLAYERINFO,
    SM_TRANSCODE_PROCESSINFO,
    SM_TRANSCODE_POSITION,
    SM_TRANSCODE_PROCESS_TIMEMAX,
    SM_TRANSCODE_SET_BLACKLIST,
    SM_TRANSCODE_SET_OBJSERIAL,
    SM_TRANSCODE_SHOPTITEM,
    SM_TRANSCODE_SHOP_SELLITEM,
    SM_TRANSCODE_ATTACK_DAMAGE,
    SM_TRANSCODE_PROCESS_SKILL2,
    SM_TRANSCODE_RANGE_DAMAGE,
    SKILL_PLAY_ENERGY_SHIELD,
    SM_TRANSCODE_SAVETHROWMONEY,
    SM_TRANSCODE_TRADEITEMS,
    SM_TRANSCODE_TRADE_REQUST,
    SM_TRANSCODE_TRADE_ITEMKEY,
    SM_TRANSCODE_TRADE_READYITEM,
    SM_TRANSCODE_TRANSPLAYDATA,
    SM_TRANSCODE_USEITEM_CODE,
    SM_TRANSCODE_BEGINNER_BUFF,
    SM_TRANSCODE_GM_DECKOUT,
    SM_TRANSCODE_PREMIUMITEM_INIT,
    SM_TRANSCODE_XMAS_HAT,
    SM_TRANSCODE_PARTY_POTION,
    SM_TRANSCODE_PARTY_JOIN,
    SM_TRANSCODE_PARTY_COMMAND,
    SM_TRANSCODE_ADDEXP,
    SM_TRANSCODE_ADDEXP_PARTY,
    SM_TRANSCODE_HEALING,
    SM_TRANSCODE_DEAD_PLAYER,
    SM_TRANSCODE_PARTY_CHATMSG,
    SM_TRANSCODE_ENCODE_MASK,
    SM_TRANSCODE_ENCODE_PACKET,
    SM_TRANSCODE_FAILCONNECT,
    SM_TRANSCODE_FAILRECORDDATA,
    SM_TRANSCODE_GETPLAYERINFO,
    SM_TRANSCODE_GETRECORDDATA,
    SM_TRANSCODE_GETITEM,
    SM_TRANSCODE_PUTITEM,
    SM_TRANSCODE_ITEM_EXPRESS,
    SM_TRANSCODE_THROWITEM,
    SM_TRANSCODE_SAVETHROWITEM2,
    SM_TRANSCODE_ID_GETUSERINFO,
    SM_TRANSCODE_INSRECORDDATA,
    SM_TRANSCODE_ISRECORDDATA,
    SM_TRANSCODE_RECORDDATA,
    SM_TRANSCODE_RECORDRESULT,
    SAVE_SAVE_TIME_OFFSET,
    SAVE_LEVEL_QUEST_LOG_OFFSET,
    CHAR_WEIGHT_OFFSET,
    TRANS_RECORD_DATA_SIZE,
    TRADE_MONEY_BASE,
    TotalExpMoney,
    TradeItemKey,
    TransCommand,
    UsingItem,
    decode_packet,
    login_safe_key,
    pack_char_command,
    pack_char_command2,
    pack_clan_web_parts,
    pack_clan_update,
    pack_command,
    CHAR_EXP_HIGH_OFFSET,
    CHAR_EXP_OFFSET,
    CHAR_LEVEL_OFFSET,
    CHAR_NEXT_EXP_OFFSET,
    pack_damage_modules,
    decode_damage_packet,
    pack_events_packet,
    pack_party_release,
    pack_party_request,
    pack_party_update,
    pack_party_playupdate,
    pack_shop_item_list,
    SM_TRANSCODE_OPEN_CLANMENU,
    SM_TRANSCODE_SKILL_MENU,
    pack_put_item,
    pack_post_item,
    pack_play_items,
    parse_action_item,
    parse_throw_item,
    PlayItem,
    pack_whisper_message,
    pack_server_chat_message,
    pack_server_list,
    pack_user_char_info,
    parse_record_header,
    parse_record_premium_buffs,
    write_record_premium_buffs,
    parse_record_skills,
    skill_point_issues,
    parse_chat_message,
    parse_clan_mark,
    parse_clan_web,
    parse_attack_damage,
    parse_range_damage,
    parse_play_position,
    parse_play_data,
    parse_total_exp_money,
    record_chunks,
    set_record_save_time,
    split_packets,
    parse_player_info,
    parse_process_info,
    parse_using_items,
    parse_buy_shop_item,
    parse_sell_shop_item,
    parse_get_item,
    parse_record_items,
    replace_record_items,
    parse_throw_items,
    parse_trade_header,
    parse_trade_item_key,
    is_valid_clan_mark_bmp,
    to_signed32,
    unpack_char_command,
    unpack_char_command2,
    unpack_command,
    unpack_command_ex,
    unpack_record_chunk,
)
from .storage import (
    GameStorage,
    is_safe_account_id,
    validate_character_name,
)
from .world import (
    MOTION_STATE_ATTACK,
    MOTION_STATE_DAMAGE,
    MOTION_STATE_DEAD,
    MOTION_STATE_SKILL,
    MonsterAttack,
    MonsterDamage,
    NpcDefinition,
    WorldState,
    facing,
    monster_motions,
    motion_hit_delay,
    pack_attack_motion,
    pack_npc_message,
    pack_npc_player_info,
    pack_play_data_entries,
    pack_play_data_groups,
)
from .world_hub import WorldHub

ITEM_DISTRIBUTOR_NAME = "Item Distributor"  # world.json has no event flag for it
LOG = logging.getLogger("priston.server.session")
STAGE_AREA_MAX = 128
MAX_ATTACK_DAMAGE = 10000
CLIENT_LEVEL_MAX = 200  # CHAR_LEVEL_MAX, playsub.h


def _exp_guard(sparam: int) -> int:
    """EParam for ADDEXP. The client disconnects (SendSetHackUser 83) once the
    experience received exceeds (SParam ^ EParam) + 1600000; keep that high.
    """
    return to_signed32((sparam ^ 0x7FE00000) & 0xFFFFFFFF)
MAX_ATTACK_RANGE = 65536  # 256 world units: covers ranged weapons and spells
MONEY_MAX = CURRENCY_UNIT
MONEY_ITEM_NAME = "GOLD"
PENDING_COIN_MAX = 64
GROUND_REFRESH_SECONDS = 5.0
GROUND_VISIBLE_RANGE = 4096
GROUND_PICKUP_RANGE = 4096
PARTY_SHARE_DISTANCE = 1152
# DecDamage and Time of the Magician's Energy Shield, levels 1 to 10
ENERGY_SHIELD_PERCENT = (10, 13, 16, 19, 21, 24, 26, 28, 29, 30)
ENERGY_SHIELD_SECONDS = (90, 110, 130, 150, 170, 190, 210, 230, 250, 270)


def level_gap_exp(exp: int, gap: int) -> int:
    """srGetTotalExp: less for monsters far from the player's level."""
    gap = abs(gap)
    if gap <= 10:
        return exp
    return exp * (85 if gap <= 20 else 70 if gap <= 30 else 55) // 100
SHADOW_SERIAL_BASE = 0x71000000
SHADOW_DUMMY = NpcDefinition(
    name="Training Buma",
    model_name="char\\monster\\Buma\\buma.ini",
    level=1,
    monster=True,
    life_max=300,
    attack_power=3,
    respawn_seconds=10,
    stop_distance=256,
    aggro_radius=8192,
    move_speed=2048,
    exp_reward=0,
    attack_interval=2,
)
SHADOW_ENTER_MESSAGE = (
    "Education room: damage is shown, but nothing is lost."
)
SHADOW_RULES_MESSAGE = (
    "Cheating gives no advantage: the server decides life, damage, "
    "drops and experience."
)
SHADOW_EXIT_MESSAGE = "Education room finished. Welcome back."
ADMIN_COMMANDS = {
    "pos": 2,
    "info": 2,
    "logs": 2,
    "who": 3,
    "say": 3,
    "money": 4,
    "exp": 4,
}
PRE_AUTH_CODES = frozenset(
    {
        SM_TRANSCODE_ID_GETUSERINFO,
        SM_TRANSCODE_INSRECORDDATA,
        SM_TRANSCODE_DELRECORDDATA,
        SM_TRANSCODE_ISRECORDDATA,
        SM_TRANSCODE_GETRECORDDATA,
        SM_TRANSCODE_RECORDDATA,
        SM_TRANSCODE_CHECK_NETSTATE,
        SM_TRANSCODE_CHECK_NETSTATE2,
        SM_TRANSCODE_CHECK_NETSTATE3,
        SM_TRANSCODE_CHECK_NETSTATE4,
        SM_TRANSCODE_CHECK_NETSTATE5,
    }
)

_INT_TOKEN = re.compile(r"-?\d+")


def split_command_line(text: str) -> list[str]:
    """Split a slash-command body into tokens.

    Like ``str.split`` but a token may be wrapped in single or double quotes
    (quotes keep embedded spaces, e.g. ``/monster "Lord Hopy" 3``). A quote is
    only special at the start of a token, so names such as ``MrIm's100`` stay
    intact. An unmatched quote swallows the remainder of the line.
    """
    tokens: list[str] = []
    i, length = 0, len(text)
    while i < length:
        char = text[i]
        if char in " \t":
            i += 1
            continue
        quote = char if char in "\"'" else None
        if quote is not None:
            end = text.find(quote, i + 1)
            if end == -1:
                token = text[i + 1 :]
                i = length
            else:
                token = text[i + 1 : end]
                i = end + 1
            if token:
                tokens.append(token)
            continue
        end = i
        while end < length and text[end] not in " \t":
            end += 1
        tokens.append(text[i:end])
        i = end
    return tokens


def split_int_tail(tokens: list[str]) -> tuple[list[str], list[int]]:
    """Split ``tokens`` into (rest, trailing integers).

    Accepts negative integers. Used by the admin spawn commands so that both
    ``/monster Name 3 100 200 300`` and ``/monster \"Name\" 3 100 200 300``
    (including names made of several words) parse the same way.
    """
    rest = list(tokens)
    tail: list[int] = []
    while rest and _INT_TOKEN.fullmatch(rest[-1]):
        tail.append(int(rest.pop()))
    tail.reverse()
    return rest, tail


def find_catalog_definition(
    catalog,
    query: str,
    *,
    monster: bool,
):
    """Return the best catalog entry matching ``query`` (exact, then substring)."""
    wanted = query.strip().casefold()
    if not wanted:
        return None

    def matches(definition) -> bool:
        return definition.monster is monster

    exact = [
        definition
        for definition in catalog
        if matches(definition) and definition.name.casefold() == wanted
    ]
    if exact:
        return exact[0]
    partial = [
        definition
        for definition in catalog
        if matches(definition) and wanted in definition.name.casefold()
    ]
    if not partial:
        return None
    return min(partial, key=lambda definition: len(definition.name))


_CHAT_COMMAND_ALIASES = {
    "귓말거부": "disable_whisper",
    "귓말허용": "enable_whisper",
    "빌링아이템초기화": "init_premiumitem",
    "성능설정": "specific",
    "특화설정": "specific",
    "에이징내맘대로": "agingsetting",
    "내경험치내놔": "givemeexp",
    "코드정보": "usercode",
    "계정정보": "userid",
    "이름정보": "username",
    "접근": "near",
    "호출": "call",
    "위치": "where",
    "소켓": "user",
    "동료": "party",
    "접속제한인원": "connectlimit",
    "접속가능코드": "clientcodes",
    "권한부여": "grantadmin",
}


@dataclass
class SessionState:
    account: str | None = None
    character: str | None = None
    authenticated: bool = False
    admin_login_pending: bool = False
    admin_login_authenticated: bool = False
    admin_grant_level: int = 0
    beginner_buff_remaining: int = 0
    beginner_buff_info: int = 0
    beginner_buff_hpmp: int = 0
    beginner_buff_absorb: int = 0
    beginner_buff_day: int = 0
    beginner_buff_manual_pause: bool = False
    beginner_buff_running: bool = False
    xmas_hat_remaining: int = 0
    xmas_hat_info: int = 0
    xmas_hat_hpmp: int = 0
    xmas_hat_absorb: int = 0
    xmas_hat_manual_pause: bool = False
    xmas_hat_running: bool = False
    premium_last_sync: int = 0
    last_monster_hit_time: int = 0
    last_npc_interact_time: float = float("-inf")
    last_npc_interact_serial: int | None = None
    whisper_disabled: bool = False
    object_serial: int = 0
    in_world: bool = False
    player_info: PlayerInfo | None = None
    world_position: tuple[int, int, int] = (0, 0, 0)
    world_angle: tuple[int, int, int] = (0, 0, 0)
    world_state: int = 0
    character_level: int = 0
    character_job: int = 0
    # running buffs the damage formulas read: code -> (until, value)
    skill_buffs: dict = field(default_factory=dict)
    character_stats: dict[str, int] = field(default_factory=dict)
    prestige: PrestigeState = field(default_factory=PrestigeState)
    skill_issues: tuple[str, ...] = ()
    process_ip: int = 0
    process_check_sum: int = 0
    process_path: str = ""
    play_timer_max: int = 0
    time_check_counter: int = 0
    using_items: tuple[UsingItem, ...] = ()
    using_items2: tuple[UsingItem, ...] = ()
    network_quality: int = 0
    continue_object_serial: int = 0
    blacklist_report: TransCommand | None = None
    play_data: PlayData | None = None
    total_exp_money: TotalExpMoney | None = None
    clan_web_request: ClanWebPacket | None = None
    clan_ui_request: ClanWebPacket | None = None
    clan_mark: bytes | None = None
    world_area: int = 0
    life: int = 0
    life_max: int = 0
    mana: int = 0
    mana_max: int = 0
    stamina: int = 0
    stamina_max: int = 0
    weight: int = 0
    weight_max: int = 0
    potion_space: int = 0
    character_money: int = 0
    money_reserve: CurrencyWallet = field(default_factory=CurrencyWallet)
    chat_message: bytes | None = None
    used_item: TransCommand | None = None
    consumed_item_code: int = 0
    attack_count: int = 0
    attack_time: int = 0
    last_move_position: tuple[int, int, int] | None = None
    last_move_time: float = 0.0
    last_move_area: int = 0
    equipment_issues: tuple[str, ...] = ()
    damage_coded: bool = False  # client got pack_damage_modules()
    energy_shield_percent: int = 0
    energy_shield_until: float = 0.0
    party_update_at: int = 0
    greeted_npcs: set[int] = field(default_factory=set)
    dialogue: NpcDialogue = field(
        default_factory=NpcDialogue, compare=False, repr=False
    )
    quests: QuestLog = field(
        default_factory=QuestLog, compare=False, repr=False
    )
    world: WorldState = field(default_factory=WorldState, compare=False, repr=False)
    inventory: InventoryState = field(
        default_factory=InventoryState, compare=False, repr=False
    )
    shop_ledger: ShopLedger = field(
        default_factory=ShopLedger, compare=False, repr=False
    )
    record_items: tuple[RecordItem, ...] = ()
    shop_item_serial: int = 0
    shop_item_heads: dict[int, int] = field(default_factory=dict)
    last_shop_purchase: ShopPurchase | None = None
    premium_items: dict[int, int] = field(default_factory=dict)
    specific_job_code: int = 0
    specific_job_expires: int = 0
    item_time_adjust: int = 0
    item_time_adjust_expires: int = 0

    def allocate_object_serial(self) -> int:
        if not self.object_serial:
            self.object_serial = 1
        return self.object_serial

    def reset(self) -> None:
        self.account = None
        self.character = None
        self.authenticated = False
        self.admin_login_pending = False
        self.admin_login_authenticated = False
        self.admin_grant_level = 0
        self.beginner_buff_remaining = 0
        self.beginner_buff_info = 0
        self.beginner_buff_hpmp = 0
        self.beginner_buff_absorb = 0
        self.beginner_buff_day = 0
        self.beginner_buff_manual_pause = False
        self.beginner_buff_running = False
        self.xmas_hat_remaining = 0
        self.xmas_hat_info = 0
        self.xmas_hat_hpmp = 0
        self.xmas_hat_absorb = 0
        self.xmas_hat_manual_pause = False
        self.xmas_hat_running = False
        self.premium_last_sync = 0
        self.last_monster_hit_time = 0
        self.last_npc_interact_time = float("-inf")
        self.whisper_disabled = False
        self.object_serial = 0
        self.in_world = False
        self.player_info = None
        self.world_position = (0, 0, 0)
        self.world_angle = (0, 0, 0)
        self.world_state = 0
        self.character_level = 0
        self.character_job = 0
        self.skill_buffs.clear()
        self.character_stats.clear()
        self.process_ip = 0
        self.process_check_sum = 0
        self.process_path = ""
        self.play_timer_max = 0
        self.time_check_counter = 0
        self.using_items = ()
        self.using_items2 = ()
        self.network_quality = 0
        self.continue_object_serial = 0
        self.blacklist_report = None
        self.play_data = None
        self.total_exp_money = None
        self.clan_web_request = None
        self.clan_ui_request = None
        self.clan_mark = None
        self.world_area = 0
        self.life = 0
        self.life_max = 0
        self.mana = 0
        self.mana_max = 0
        self.stamina = 0
        self.stamina_max = 0
        self.weight = 0
        self.weight_max = 0
        self.potion_space = 0
        self.character_money = 0
        self.money_reserve = CurrencyWallet()
        self.chat_message = None
        self.used_item = None
        self.consumed_item_code = 0
        self.attack_count = 0
        self.attack_time = 0
        self.last_move_position = None
        self.last_move_time = 0.0
        self.last_move_area = 0
        self.equipment_issues = ()
        self.party_update_at = 0
        self.greeted_npcs.clear()
        self.dialogue.reset()
        self.quests.reset()
        self.world.clear(reset_serials=True)
        self.inventory.reset()
        self.shop_ledger.reset()
        self.record_items = ()
        self.shop_item_serial = 0
        self.shop_item_heads.clear()
        self.last_shop_purchase = None
        self.premium_items.clear()
        self.specific_job_code = 0
        self.specific_job_expires = 0
        self.item_time_adjust = 0
        self.item_time_adjust_expires = 0


@dataclass
class TradeItemPlan:
    credits: list[TradeCreditItem]
    record_items: tuple[RecordItem, ...]
    ledger_entries: list[ShopEntry]
    inventory_removals: list


class GameProtocol:
    """State machine that receives raw legacy packets and returns raw replies."""

    def __init__(
        self,
        config: ServerConfig,
        storage: GameStorage,
        password_store: OfflinePasswordStore | None = None,
        *,
        clock: Callable[[], int] | None = None,
        world_hub: WorldHub | None = None,
        item_requirements: ItemRequirementCatalog | None = None,
        party_registry: PartyRegistry | None = None,
        trade_registry: TradeRegistry | None = None,
        drop_ledger: DropLedger | None = None,
        recovery_log: ItemRecoveryLog | None = None,
        movement_ledger: MovementLedger | None = None,
        rate_audit: RateAuditLog | None = None,
        shadow_tracker: ShadowTracker | None = None,
        prestige_ledger: PrestigeLedger | None = None,
        admin_policy: AdminPolicy | None = None,
        ground_items: GroundItems | None = None,
        clan_registry: ClanRegistry | None = None,
        sod_ledger: SodLedger | None = None,
        force_orb_ledger: ForceOrbLedger | None = None,
        skill_ledger_store: SkillLedgerStore | None = None,
        remote_ip: str = "",
        monotonic: Callable[[], float] | None = None,
        rng: random.Random | None = None,
        party_update_interval: int = 1,
        server: object | None = None,
    ) -> None:
        self.config = config
        self.storage = storage
        self.server = server
        self._item_dropped = False
        self.password_store = password_store or OfflinePasswordStore(
            storage.data_root
        )
        self.clock = clock or (lambda: int(time.time()))
        self._connected_at = int(self.clock())
        self.world_hub = world_hub
        self.item_requirements = item_requirements or ItemRequirementCatalog()
        self.party_registry = party_registry
        self.trade_registry = trade_registry
        self.drop_ledger = drop_ledger
        self.recovery_log = recovery_log
        self.movement_ledger = movement_ledger
        self.rate_audit = rate_audit
        self.shadow_tracker = shadow_tracker
        self.prestige_ledger = prestige_ledger
        self.admin_policy = admin_policy
        self.ground_items = (
            ground_items if ground_items is not None else GroundItems()
        )
        self._ground_refresh_time = float("-inf")
        self.clan_registry = (
            clan_registry
            if clan_registry is not None
            else ClanRegistry(
                storage, rules=ClanRules.from_config(config)
            )
        )
        self.sod_ledger = (
            sod_ledger
            if sod_ledger is not None
            else SodLedger(
                storage,
                rules=SodRules.from_config(config),
                clock=self.clock,
                server_dir=Path(storage.data_root).parent,
            )
        )
        self.force_orb_ledger = (
            force_orb_ledger
            if force_orb_ledger is not None
            else ForceOrbLedger(storage.data_root, clock=self.clock)
        )
        self.skill_ledger_store = (
            skill_ledger_store
            if skill_ledger_store is not None
            else SkillLedgerStore(storage.data_root, clock=self.clock)
        )
        self.remote_ip = remote_ip
        self._shadow_entry: ShadowEntry | None = None
        self._shadow_world: WorldState | None = None
        self._shadow_life = 0
        self._shadow_notices: list[bytes] = []
        self._pending_coins: dict[tuple[int, int, int], int] = {}
        self._pending_items: dict[tuple[int, int, int], bytes] = {}
        self.monotonic = monotonic or time.monotonic
        self._last_movement_warning = float("-inf")
        self.anticheat_config = (
            movement_ledger.config
            if movement_ledger is not None
            else (
                drop_ledger.config
                if drop_ledger is not None
                else AnticheatConfig()
            )
        )
        self._packet_rate = RateTracker(
            self.anticheat_config.max_packets_per_second
        )
        self._attack_rate = RateTracker(
            self.anticheat_config.max_attacks_per_second
        )
        self._rate_warned = {
            "packet": float("-inf"),
            "attack": float("-inf"),
        }
        self.rng = rng or random.Random()
        self.party_update_interval = max(0, party_update_interval)
        self.state = SessionState()
        self.assembler = RecordAssembler()
        self._session_token = object()

    # -- helpers -----------------------------------------------------------

    @staticmethod
    def _fail_connect(
        wparam: int = 0, lparam: int = 0, eparam: int = 1
    ) -> list[bytes]:
        return [
            pack_command(
                SM_TRANSCODE_FAILCONNECT,
                lparam=lparam,
                wparam=wparam,
                eparam=eparam,
            )
        ]

    @staticmethod
    def _record_result(success: bool) -> bytes:
        return pack_command(
            SM_TRANSCODE_RECORDRESULT,
            lparam=0,
            wparam=1 if success else 0,
            sparam=0,
            eparam=0,
        )

    @staticmethod
    def _echo_char_command2(
        packet: bytes, wparam: int, *, code: int | None = None
    ) -> bytes:
        if len(packet) < 84:
            raise ProtocolError("smTRANS_CHAR_COMMAND2 too short")
        response = bytearray(packet[:84])
        if code is not None:
            struct.pack_into("<i", response, 4, code)
        struct.pack_into("<i", response, 12, wparam)
        return bytes(response)

    def _server_time_ms(self) -> int:
        return (int(self.clock()) * 1000) & 0xFFFFFFFF

    def _npc_world(self) -> WorldState:
        if self._shadow_entry is not None and self._shadow_world is not None:
            return self._shadow_world
        if self.world_hub is not None:
            return self.world_hub.npc_world
        return self.state.world

    def _shadow_active(self) -> bool:
        return self._shadow_entry is not None

    def _audit_shadow(self, kind: str, count: int, limit: int) -> None:
        if self.rate_audit is None:
            return
        self.rate_audit.record(
            kind=kind,
            account=self.state.account or "",
            character=self.state.character or "",
            count=count,
            limit=limit,
        )

    def _note_shadow_warning(self) -> None:
        if (
            self.shadow_tracker is None
            or not self.anticheat_config.shadow_enabled
            or self._shadow_entry is not None
            or not self.state.object_serial
            or not self.state.character
        ):
            return
        entry = self.shadow_tracker.record(
            self.state.object_serial, self.monotonic()
        )
        if entry is not None:
            self._enter_shadow(entry)

    def _enter_shadow(self, entry: ShadowEntry) -> None:
        self._shadow_entry = entry
        self._shadow_life = self.state.life
        x, y, z = self.state.world_position
        shadow_world = WorldState(
            serial_base=SHADOW_SERIAL_BASE, catalog=()
        )
        spawned = [
            shadow_world.spawn(SHADOW_DUMMY, (x + offset, y, z))
            for offset in (-192, 192)
        ]
        self._shadow_world = shadow_world
        self._audit_shadow(
            "shadow-enter",
            entry.warnings,
            self.anticheat_config.shadow_warning_threshold,
        )
        self._shadow_notices.extend(
            [
                pack_server_chat_message(SHADOW_ENTER_MESSAGE),
                pack_server_chat_message(SHADOW_RULES_MESSAGE),
            ]
        )
        self._shadow_notices.extend(pack_play_data_groups(spawned))
        LOG.warning(
            "shadow enter serial=0x%08x warnings=%d until=%.3f",
            entry.serial,
            entry.warnings,
            entry.until,
        )

    def _update_shadow(self) -> None:
        if self._shadow_entry is None or self.shadow_tracker is None:
            return
        if self.shadow_tracker.entry(
            self.state.object_serial, self.monotonic()
        ) is not None:
            return
        self._exit_shadow()

    def _exit_shadow(self, *, notify: bool = True) -> None:
        entry = self._shadow_entry
        if entry is None:
            return
        world = self._shadow_world
        self._shadow_entry = None
        self._shadow_world = None
        restore = self._shadow_life - self.state.life
        self._shadow_life = 0
        if restore > 0:
            self.state.life += restore
            if self.world_hub is not None and self.state.object_serial:
                self.world_hub.update_life(
                    self.state.object_serial,
                    self.state.life,
                    self.state.life_max,
                )
        if notify:
            if world is not None:
                npcs = world.nearby(self.state.world_position, 4096)
                if npcs:
                    self._shadow_notices.extend(
                        pack_play_data_groups(
                            npcs, motion_state=MOTION_STATE_DEAD
                        )
                    )
            if restore > 0:
                self._shadow_notices.append(
                    pack_command(
                        SM_TRANSCODE_HEALING,
                        wparam=restore,
                        eparam=self.state.object_serial,
                    )
                )
            self._shadow_notices.append(
                pack_server_chat_message(SHADOW_EXIT_MESSAGE)
            )
            self._audit_shadow(
                "shadow-exit",
                0,
                self.anticheat_config.shadow_warning_threshold,
            )
        LOG.warning("shadow exit serial=0x%08x", entry.serial)

    def cleanup_shadow(self) -> None:
        self._exit_shadow(notify=False)
        if self.shadow_tracker is not None and self.state.object_serial:
            self.shadow_tracker.release(self.state.object_serial)

    def _send_npc_group(
        self,
        replies: list[bytes],
        packet: bytes,
        position: tuple[int, int, int] | None = None,
    ) -> None:
        if self.world_hub is not None and self._shadow_entry is None:
            self.world_hub.broadcast_near(
                position or self.state.world_position, packet
            )
        else:
            replies.append(packet)

    def _send_npc_groups(
        self,
        replies: list[bytes],
        npcs,
        position: tuple[int, int, int] | None = None,
    ) -> None:
        if self.world_hub is not None and self._shadow_entry is None:
            at = position or self.state.world_position
            for packet in pack_play_data_groups(npcs):
                self.world_hub.broadcast_near(at, packet)
        else:
            replies.extend(pack_play_data_groups(npcs))

    def _fail_record_data(self, command) -> bytes:
        self.state.allocate_object_serial()
        safe_key = login_safe_key(
            self.state.object_serial,
            char_name=self.state.character or "",
        )
        return pack_char_command(
            SM_TRANSCODE_FAILRECORDDATA,
            lparam=safe_key,
            wparam=self.state.object_serial,
            sparam=command.sparam,
            name=command.name,
        )

    # -- dispatching -------------------------------------------------------

    def _check_rate(self, kind: str, tracker: RateTracker) -> None:
        now = self.monotonic()
        exceeded, count = tracker.hit(now)
        if not exceeded:
            return
        if (
            now - self._rate_warned[kind]
            < self.anticheat_config.rate_warning_interval
        ):
            return
        self._rate_warned[kind] = now
        if self.rate_audit is not None:
            self.rate_audit.record(
                kind=kind,
                account=self.state.account or "",
                character=self.state.character or "",
                count=count,
                limit=tracker.limit,
            )
        LOG.warning(
            "anticheat %s rate account=%s character=%s count=%d limit=%d",
            kind,
            self.state.account or "",
            self.state.character or "",
            count,
            tracker.limit,
        )
        self._note_shadow_warning()

    def handle_packet(self, packet: bytes) -> list[bytes]:
        self._update_shadow()
        replies = self._dispatch_packet(packet)
        if not self._shadow_notices:
            return replies
        notices = self._shadow_notices
        self._shadow_notices = []
        return notices + replies

    def _dispatch_packet(self, packet: bytes) -> list[bytes]:
        self._check_rate("packet", self._packet_rate)
        if len(packet) < 8:
            raise ProtocolError("packet too short")
        code = struct.unpack_from("<i", packet, 4)[0]
        if (code & SM_TRANSCODE_ENCODE_MASK) == SM_TRANSCODE_ENCODE_PACKET:
            packet = decode_packet(packet)
            code = struct.unpack_from("<i", packet, 4)[0]
        LOG.debug("recv packet code=0x%08x size=%d", code & 0xFFFFFFFF, len(packet))
        if self.state.authenticated and self.state.in_world:
            self._sync_premium_buffs()
        if not self.state.authenticated and code not in PRE_AUTH_CODES:
            LOG.warning(
                "packet before login code=0x%08x", code & 0xFFFFFFFF
            )
            return []
        if code not in (
            SM_TRANSCODE_RECORDDATA,
            SM_TRANSCODE_GETRECORDDATA,
        ):
            self._claim_trade_credit()
        if code == SM_TRANSCODE_ID_GETUSERINFO:
            return self._handle_login(packet)
        if code == SM_TRANSCODE_INSRECORDDATA:
            return self._handle_insert(packet)
        if code == SM_TRANSCODE_DELRECORDDATA:
            return self._handle_delete(packet)
        if code == SM_TRANSCODE_ISRECORDDATA:
            return self._handle_is_data(packet)
        if code == SM_TRANSCODE_GETRECORDDATA:
            return self._handle_get_record(packet)
        if code == SM_TRANSCODE_RECORDDATA:
            return self._handle_record_data(packet)
        if code == SM_TRANSCODE_PLAYERINFO:
            return self._handle_player_info(packet)
        if code == SM_TRANSCODE_GETPLAYERINFO:
            return self._handle_get_player_info(packet)
        if code == SM_TRANSCODE_CHECK_NETSTATE:
            return self._handle_check_netstate(packet)
        if code in (
            SM_TRANSCODE_CHECK_NETSTATE2,
            SM_TRANSCODE_CHECK_NETSTATE3,
            SM_TRANSCODE_CHECK_NETSTATE4,
            SM_TRANSCODE_CHECK_NETSTATE5,
        ):
            return self._handle_check_netstate_extra(packet, code)
        if code == SM_TRANSCODE_SET_OBJSERIAL:
            return self._handle_set_object_serial(packet)
        if code == SM_TRANSCODE_POSITION:
            return self._handle_position(packet)
        if code == SM_TRANSCODE_CHATMESSAGE:
            return self._handle_chat_message(packet)
        if code == SM_TRANSCODE_PARTY_JOIN:
            return self._handle_party_join(packet)
        if code == SM_TRANSCODE_PARTY_COMMAND:
            return self._handle_party_command(packet)
        if code == SM_TRANSCODE_PARTY_CHATMSG:
            return self._handle_party_chat(packet)
        if code == SM_TRANSCODE_TRADE_REQUST:
            return self._handle_trade_command(packet)
        if code in (
            SM_TRANSCODE_TRADEITEMS,
            SM_TRANSCODE_TRADE_ITEMKEY,
            SM_TRANSCODE_TRADE_READYITEM,
        ):
            return self._handle_trade_relay(packet)
        if code == SM_TRANSCODE_PROCESSINFO:
            return self._handle_process_info(packet)
        if code == SM_TRANSCODE_PROCESS_TIMEMAX:
            return self._handle_process_timemax(packet)
        if code == SM_TRANSCODE_INVEN_POSITION:
            return self._handle_inventory_position(packet, second=False)
        if code == SM_TRANSCODE_INVEN_POSITION2:
            return self._handle_inventory_position(packet, second=True)
        if code == SM_TRANSCODE_TRANSPLAYDATA:
            return self._handle_transplay_data(packet)
        if code == SM_TRANSCODE_NETWORK_QUALITY:
            return self._handle_network_quality(packet)
        if code == SM_TRANSCODE_CONT_OBJSERIAL:
            return self._handle_continue_object(packet)
        if code == SM_TRANSCODE_CHECK_EXPMONEY:
            return self._handle_check_exp_money(packet)
        if code == SM_TRANSCODE_SET_BLACKLIST:
            return self._handle_blacklist(packet)
        if code == SM_TRANSCODE_USEITEM_CODE:
            return self._handle_use_item_code(packet)
        if code == SM_TRANSCODE_SHOPTITEM:
            return self._handle_buy_shop_item(packet)
        if code == SM_TRANSCODE_SHOP_SELLITEM:
            return self._handle_sell_shop_item(packet)
        if code == SM_TRANSCODE_ATTACK_DAMAGE:
            return self._handle_attack_damage(packet)
        if code == SM_TRANSCODE_RANGE_DAMAGE:
            return self._handle_range_damage(packet)
        if code == SM_TRANSCODE_PROCESS_SKILL2:
            return self._handle_buff_skill(packet)
        if code == SM_TRANSCODE_OPEN_WAREHOUSE:
            return self._handle_open_warehouse(packet)
        if code == SM_TRANSCODE_WAREHOUSE:
            return self._handle_warehouse_save(packet)
        if code == SM_TRANSCODE_SAVETHROWMONEY:
            return self._handle_save_money(packet)
        if code == SM_TRANSCODE_GETITEM:
            return self._handle_get_item(packet)
        if code == SM_TRANSCODE_ITEM_EXPRESS:
            return self._handle_item_express(packet)
        if code == SM_TRANSCODE_PUTITEM:
            return self._handle_pickup_item(packet)
        if code == SM_TRANSCODE_SAVETHROWITEM2:
            return self._handle_save_throw_item(packet)
        if code == SM_TRANSCODE_THROWITEM:
            return self._handle_throw_item(packet)
        if code == SM_TRANSCODE_CLAN_WEBREQ:
            return self._handle_clan_web(packet)
        if code == SM_TRANSCODE_CLAN_MARKUP:
            return self._handle_clan_mark(packet)
        if code == SM_TRANSCODE_CLAN_UIREQ:
            return self._handle_clan_ui(packet)
        return []

    def handle_bytes(self, data: bytes) -> tuple[list[bytes], bytes]:
        packets, remainder = split_packets(data)
        replies: list[bytes] = []
        for packet in packets:
            replies.extend(self.handle_packet(packet))
        return replies, remainder

    # -- login -------------------------------------------------------------

    def _handle_login(self, packet: bytes) -> list[bytes]:
        command = unpack_char_command2(packet)
        user_id = command.user_id
        password = command.name
        if self.world_hub is not None and self.state.object_serial:
            self.release_world()
        self.state.reset()
        self.assembler.reset()
        self._pending_coins.clear()
        self._pending_items.clear()
        self._connected_at = int(self.clock())

        if self.config.offline_mode and not user_id:
            user_id = "player"
        if not user_id:
            return self._fail_connect(wparam=0, lparam=0, eparam=1)

        if self.config.offline_passwords:
            if not self.password_store.verify_or_set(user_id, password):
                return self._fail_connect(wparam=-2, lparam=0, eparam=2)

        if not is_safe_account_id(user_id):
            return self._fail_connect(wparam=0, lparam=0, eparam=1)

        try:
            self.storage.ensure_account(user_id)
            characters = self.storage.list_characters(user_id)
        except (OSError, ValueError):
            return self._fail_connect(wparam=0, lparam=0, eparam=1)

        self.state.account = user_id
        self.state.authenticated = True
        self.assembler.reset()

        replies = [pack_user_char_info(user_id, characters)]
        if self.config.game_servers:
            replies.append(pack_events_packet(self.config.enable_christmas))
            replies.append(
                pack_server_list(
                    self.config.server_name,
                    self.config.game_servers,
                    self.config.clan_servers,
                )
            )
        return replies

    def _handle_insert(self, packet: bytes) -> list[bytes]:
        command = unpack_char_command2(packet)
        if not self.state.authenticated or not self.state.account:
            return [self._echo_char_command2(packet, 0)]
        ok = self.storage.create_character(self.state.account, command.name)
        if ok:
            self.state.character = command.name
        return [self._echo_char_command2(packet, 1 if ok else 0)]

    def _handle_delete(self, packet: bytes) -> list[bytes]:
        command = unpack_char_command2(packet)
        if not self.state.authenticated or not self.state.account:
            return []
        requested_id = command.user_id
        if self.config.offline_mode and not requested_id:
            requested_id = "player"
        if requested_id.lower() != self.state.account.lower():
            return []
        self.storage.delete_character(self.state.account, command.name)
        if (
            self.state.character
            and self.state.character.lower() == command.name.lower()
        ):
            self.state.character = None
        return []

    def _handle_is_data(self, packet: bytes) -> list[bytes]:
        command = unpack_char_command2(packet)
        return [
            self._echo_char_command2(
                packet, 1 if self.storage.is_data(command.name) else 0
            )
        ]


    # -- in-game session ---------------------------------------------------

    def _handle_player_info(self, packet: bytes) -> list[bytes]:
        info = parse_player_info(packet)
        serial = info.object_serial or info.outer_object_serial
        if not serial:
            raise ProtocolError("PLAYERINFO missing object serial")
        if info.name and not validate_character_name(info.name):
            raise ProtocolError("PLAYERINFO invalid character name")
        if (
            self.state.account
            and info.name
            and self.storage.account_character_name(
                self.state.account, info.name
            )
            is None
        ):
            LOG.warning(
                "PLAYERINFO character not owned account=%s name=%s",
                self.state.account,
                info.name,
            )
            return self._fail_connect()
        if self.world_hub is not None:
            owner = self.world_hub.owner_of(serial)
            if owner is not None and owner is not self._session_token:
                LOG.warning(
                    "duplicate player serial=0x%08x", serial
                )
                return self._fail_connect()
        self.state.object_serial = serial
        if info.name:
            self.state.character = info.name
        self.state.player_info = info
        self.state.in_world = True
        self.state.world_position = (info.x, info.y, info.z)
        self.state.world_angle = (info.ax, info.ay, info.az)
        self.state.world_state = info.state
        if self.world_hub is not None:
            self.world_hub.register(
                serial,
                info.name or self.state.character or "",
                packet[8 : 8 + SM_CHAR_INFO_SIZE],
                (info.x, info.y, info.z),
                (info.ax, info.ay, info.az),
                info.state,
                area=self.state.world_area,
                owner=self._session_token,
                connection=self,
                account=self.state.account or "",
                remote_ip=self.remote_ip,
                connect_time=self._connected_at,
            )
        replies = [
            pack_command(
                SM_TRANSCODE_CONNECTED,
                lparam=to_signed32(self._server_time_ms()),
                wparam=to_signed32(serial),
            )
        ]
        npc_world = self._npc_world()
        spawned = npc_world.ensure_catalog(
            (info.x, info.y, info.z), area=self.state.world_area
        )
        npcs = npc_world.snapshot()
        if spawned:
            LOG.debug(
                "spawn npc count=%d serials=%s",
                len(spawned),
                ",".join(f"0x{npc.serial:08x}" for npc in spawned),
            )
        replies.extend(pack_play_data_groups(npcs))
        if not self.state.damage_coded:
            self.state.damage_coded = True
            replies.extend(pack_damage_modules())
        return replies

    def _handle_get_player_info(self, packet: bytes) -> list[bytes]:
        command = unpack_command(packet)
        serial = command.wparam & 0xFFFFFFFF
        npc = self._npc_world().get(serial)
        if npc is not None:
            LOG.debug(
                "get player info serial=0x%08x name=%s", serial, npc.definition.name
            )
            replies = [pack_npc_player_info(npc)]
            if (
                not npc.definition.monster
                and serial not in self.state.greeted_npcs
            ):
                self.state.greeted_npcs.add(serial)
                replies.append(
                    pack_npc_message(npc, "Hello, traveler.")
                )
            return replies
        if self.world_hub is not None:
            info = self.world_hub.info_packet(serial)
            if info is not None:
                LOG.debug("get player info serial=0x%08x from world hub", serial)
                return [info]
        LOG.debug("get player info serial=0x%08x not found", serial)
        return []

    def keepalive_packet(self) -> bytes:
        return pack_command(
            SM_TRANSCODE_CHECK_NETSTATE,
            lparam=0,
            wparam=0,
            sparam=to_signed32(self._server_time_ms()),
            eparam=0,
        )

    def _handle_check_netstate(self, packet: bytes) -> list[bytes]:
        unpack_command(packet)
        return [self.keepalive_packet()]

    def _handle_check_netstate_extra(
        self, packet: bytes, code: int
    ) -> list[bytes]:
        command = unpack_command(packet)
        if code == SM_TRANSCODE_CHECK_NETSTATE2:
            return [
                pack_command(
                    code,
                    lparam=1,
                    wparam=0,
                    sparam=command.sparam,
                    eparam=0,
                )
            ]
        return [
            pack_command(
                code,
                lparam=command.lparam,
                wparam=command.wparam,
                sparam=command.sparam,
                eparam=command.eparam,
            )
        ]

    def _handle_set_object_serial(self, packet: bytes) -> list[bytes]:
        command = unpack_command(packet)
        serial = command.wparam & 0xFFFFFFFF
        if self.world_hub is not None:
            owner = self.world_hub.owner_of(serial)
            if owner is not None and owner is not self._session_token:
                LOG.warning(
                    "set object serial owned by another session=0x%08x",
                    serial,
                )
                return []
        self.state.object_serial = serial
        LOG.debug("set object serial=0x%08x", self.state.object_serial)
        return []

    def release_world(self) -> None:
        if self.world_hub is None:
            return
        if self.state.object_serial:
            self.world_hub.unregister(
                self.state.object_serial, owner=self._session_token
            )
        self.world_hub.unregister_owner(self._session_token)

    def _check_movement(
        self, area: int, position: tuple[int, int, int]
    ) -> None:
        if self.movement_ledger is None:
            return
        now = self.monotonic()
        previous = self.state.last_move_position
        previous_time = self.state.last_move_time
        previous_area = self.state.last_move_area
        self.state.last_move_position = position
        self.state.last_move_time = now
        self.state.last_move_area = area
        if previous is None or area != previous_area:
            return
        if now - self._last_movement_warning < 1.0:
            return
        record = self.movement_ledger.check(
            account=self.state.account or "",
            character=self.state.character or "",
            level=self.state.character_level,
            area=area,
            start=previous,
            end=position,
            elapsed=now - previous_time,
        )
        if record is not None:
            self._last_movement_warning = now

    def _handle_position(self, packet: bytes) -> list[bytes]:
        parsed = parse_play_position(packet)
        if parsed.life < 0 or parsed.life > (parsed.life_max << 1):
            raise ProtocolError("invalid player life")
        previous_area = self.state.world_area
        self.state.world_area = parsed.area
        self.state.world_position = (parsed.x, parsed.y, parsed.z)
        self.state.life = parsed.life
        self.state.life_max = parsed.life_max
        self._sync_premium_buffs(self.clock())
        self._check_movement(parsed.area, self.state.world_position)
        if self.world_hub is not None and self.state.object_serial:
            self.world_hub.update_position(
                self.state.object_serial,
                self.state.world_position,
                self.state.world_angle,
                parsed.area,
            )
            self.world_hub.update_life(
                self.state.object_serial,
                self.state.life,
                self.state.life_max,
            )
        LOG.debug(
            "position area=0x%08x x=%d y=%d z=%d life=%d/%d",
            parsed.area,
            parsed.x,
            parsed.y,
            parsed.z,
            parsed.life,
            parsed.life_max,
        )
        self._maybe_party_playupdate()
        replies = []
        if parsed.area != previous_area and self.state.in_world:
            npc_world = self._npc_world()
            self._leave_area(npc_world, previous_area)
            spawned = npc_world.ensure_catalog(
                self.state.world_position, area=parsed.area
            )
            if spawned:
                self._send_npc_groups(replies, spawned)
        self._tick_world(replies)
        return replies

    def _leave_area(self, npc_world, area: int) -> None:
        if self.world_hub is None or not self.world_hub.area_occupied(
            area, self.state.object_serial
        ):
            npc_world.forget_area(area)

    def _tick_world(self, replies: list[bytes]) -> None:
        """Move, respawn and let monsters attack. Every position report runs it."""
        if self.world_hub is not None and self._shadow_entry is None:
            players = self.world_hub.player_positions()
        elif self.state.object_serial:
            players = (
                (self.state.object_serial, self.state.world_position),
            )
        else:
            players = ()
        moved = self._npc_world().tick_monsters(self.clock(), players)
        if moved:
            LOG.debug(
                "monster move count=%d serials=%s",
                len(moved),
                ",".join(f"0x{npc.serial:08x}" for npc in moved),
            )
            self._send_npc_groups(replies, moved)
        respawned = self._npc_world().respawn_due(self.clock())
        if respawned:
            LOG.debug(
                "respawn count=%d serials=%s",
                len(respawned),
                ",".join(f"0x{npc.serial:08x}" for npc in respawned),
            )
            self._send_npc_groups(replies, respawned)
        spawned = self._npc_world().tick_spawner(
            self.clock(),
            players,
            area=self.state.world_area,
            rng=self.rng,
        )
        if spawned:
            LOG.debug(
                "spawner count=%d serials=%s",
                len(spawned),
                ",".join(f"0x{npc.serial:08x}" for npc in spawned),
            )
            self._send_npc_groups(replies, spawned)
        if self.state.object_serial:
            attackers = (
                (self.state.object_serial, self.state.world_position),
            )
            for attack in self._npc_world().monster_attacks(
                self.clock(), attackers
            ):
                replies.extend(self._apply_monster_attack(attack))
        self._refresh_ground_items(replies)

    def _apply_monster_attack(
        self, attack: MonsterAttack
    ) -> list[bytes]:
        if self.state.life_max <= 0 or self.state.life <= 0:
            return []
        LOG.info(
            "monster attack serial=0x%08x target=0x%08x damage=%d",
            attack.serial, self.state.object_serial, attack.damage,
        )
        replies: list[bytes] = []
        model = attack.definition.model_name
        # a few monsters (Mystic, Seal Crasher) only attack with a skill
        motions = monster_motions(
            model, MOTION_STATE_ATTACK
        ) or monster_motions(model, MOTION_STATE_SKILL)
        delay = 0.0
        if motions:
            index, frame = self.rng.choice(motions)
            delay = motion_hit_delay(model, index, frame)
            motion = pack_attack_motion(
                attack.serial,
                self.state.object_serial,
                attack.position,
                attack.angle,
                index,
                attack.life,
                attack.definition.life_max,
                frames=((0, frame), (70, 0xFFFF0000 | 80)),
            )
        else:
            motion = pack_play_data_entries(
                [(attack.serial, attack.position, attack.angle)],
                motion_state=MOTION_STATE_ATTACK,
            )
        self._send_npc_group(replies, motion, attack.position)
        # The client owns the player's HP; the education room takes none.
        if self._shadow_active():
            return replies
        world = self._npc_world()
        staggers = world.staggers(attack.serial)

        def blow() -> bytes:
            power = attack.damage
            low = attack.definition.attack_power_min
            if 0 < low < power:
                power = self.rng.randint(low, power)
            if self.monotonic() < self.state.energy_shield_until:
                # ponytail: the original also drains mana for what it absorbs,
                # in AttackState bits that make the client queue the hit
                power -= power * self.state.energy_shield_percent // 100
            return pack_monster_attack(
                attack.serial,
                self.state.object_serial,
                self.state.world_position,
                max(1, min(MAX_ATTACK_DAMAGE, power)),
            )

        def landed() -> bytes | None:
            # no damage if either side died or the swing was cut meanwhile
            if (
                self.state.life <= 0
                or world.get(attack.serial) is None
                or world.staggers(attack.serial) != staggers
            ):
                return None
            return blow()

        # the client takes the HP as the packet arrives: send it on the hit
        send_later = getattr(self.server, "send_later", None)
        if send_later is not None and delay > 0:
            send_later(self.state.object_serial, delay, landed)
        else:
            replies.append(blow())
        return replies

    def _handle_attack_damage(self, packet: bytes) -> list[bytes]:
        if self.state.damage_coded:
            packet = decode_damage_packet(packet)
        try:
            parsed = parse_attack_damage(packet)
        except ProtocolError as error:
            LOG.warning("invalid attack packet: %s", error)
            return []
        if (
            not self.state.object_serial
            or parsed.attacker != self.state.object_serial
        ):
            LOG.warning(
                "attack from unowned serial=0x%08x", parsed.attacker
            )
            return []
        if (
            parsed.attack_count <= self.state.attack_count
            or parsed.attack_time < self.state.attack_time
        ):
            LOG.warning(
                "attack replay count=%d time=%d previous=%d/%d",
                parsed.attack_count,
                parsed.attack_time,
                self.state.attack_count,
                self.state.attack_time,
            )
            return []
        self.state.attack_count = parsed.attack_count
        self.state.attack_time = parsed.attack_time
        if parsed.power_low <= 0 or parsed.power_high < parsed.power_low:
            LOG.warning(
                "attack invalid power low=%d high=%d",
                parsed.power_low,
                parsed.power_high,
            )
            return []
        target = self._npc_world().get(parsed.target)
        if target is None:
            LOG.warning(
                "attack target not found serial=0x%08x",
                parsed.target,
            )
            return []
        dx = target.position[0] - self.state.world_position[0]
        dy = target.position[1] - self.state.world_position[1]
        dz = target.position[2] - self.state.world_position[2]
        if dx * dx + dy * dy + dz * dz > MAX_ATTACK_RANGE**2:
            LOG.warning(
                "attack out of range target=0x%08x distance_sq=%d",
                parsed.target,
                dx * dx + dy * dy + dz * dz,
            )
            return []
        if not target.definition.monster:
            return self._interact_npc_by_attack(target)
        self._check_rate("attack", self._attack_rate)
        strike = Strike(
            self.rng.randint(parsed.power_low, parsed.power_high),
            parsed.critical_low,
        )
        if parsed.skill_code:
            if not skill_allowed(parsed.skill_code, self.state.character_level):
                return []
            strike = attack_skill(
                parsed.skill_code,
                strike.power,
                strike.critical,
                attack=(max(0, parsed.power_low), parsed.power_high),
                weapon=(max(0, parsed.power2_low), max(0, parsed.power2_high)),
                spirit=max(0, parsed.critical_high),
                character_level=self.state.character_level,
                rng=self.rng,
                job=self.state.character_job,
                motion=parsed.motion_event,
                monster_life=target.life,
                boss=target.definition.stun_percent == 0,
                buffs=self.state.skill_buffs,
                now=self.monotonic(),
            )
            if strike is None:
                return []
        strike = buffed(
            strike,
            self.state.skill_buffs,
            parsed.skill_code,
            self.state.character_job,
            self.monotonic(),
        )
        damage = critical_hit(
            self._apply_attack_bonuses(min(strike.power, MAX_ATTACK_DAMAGE)),
            strike.critical,
            self.state.character_level,
            target.definition.level,
            self.rng,
        )
        element = strike.element
        if strike.part is not None:
            damage = resisted(damage, target.definition, element, strike.part)
            element = None
        return self._strike_monster(parsed.target, damage, element)

    def _skill_damage(self, parsed) -> tuple[int, int] | None:
        """(damage around, damage to the aimed one) of an area skill."""
        if not skill_allowed(parsed.skill_code, self.state.character_level):
            return None
        return skill_damage(
            parsed.skill_code,
            max(0, parsed.spirit),
            (max(0, parsed.power2_low), max(0, parsed.power2_high)),
            self.state.character_level,
            self.rng,
            attack=(max(0, parsed.power_low), max(0, parsed.power_high)),
            job=self.state.character_job,
            targets=len(parsed.targets),
            buffs=self.state.skill_buffs,
            now=self.monotonic(),
        )

    def _handle_buff_skill(self, packet: bytes) -> list[bytes]:
        """A support skill cast: Energy Shield and the buffs damage reads."""
        if self.state.damage_coded:
            packet = decode_damage_packet(packet)
        try:
            cast = unpack_command(packet)
        except ProtocolError as error:
            LOG.warning("invalid skill packet: %s", error)
            return []
        skill, level = cast.wparam & 0xFF, (cast.wparam >> 8) & 0xF
        if skill == SKILL_PLAY_ENERGY_SHIELD and 1 <= level <= 10:
            self.state.energy_shield_percent = ENERGY_SHIELD_PERCENT[level - 1]
            self.state.energy_shield_until = (
                self.monotonic() + ENERGY_SHIELD_SECONDS[level - 1]
            )
        elif skill_allowed(cast.wparam, self.state.character_level):
            cast_buff(
                self.state.skill_buffs,
                cast.wparam,
                cast.sparam,
                self.state.character_job,
                self.monotonic(),
            )
        return []

    def _handle_range_damage(self, packet: bytes) -> list[bytes]:
        """An area skill: the aimed monster and every one listed around it."""
        if self.state.damage_coded:
            packet = decode_damage_packet(packet)
        try:
            parsed = parse_range_damage(packet)
        except ProtocolError as error:
            LOG.warning("invalid range attack packet: %s", error)
            return []
        if (
            not self.state.object_serial
            or parsed.attacker != self.state.object_serial
        ):
            LOG.warning("attack from unowned serial=0x%08x", parsed.attacker)
            return []
        if (
            parsed.attack_count <= self.state.attack_count
            or parsed.attack_time < self.state.attack_time
        ):
            LOG.warning("range attack replay count=%d", parsed.attack_count)
            return []
        self.state.attack_count = parsed.attack_count
        self.state.attack_time = parsed.attack_time
        skill = self._skill_damage(parsed)
        # any area skill gives the hidden one away (and spends Vanish)
        self.state.skill_buffs.pop(SKILL_PLAY_VANISH, None)
        if skill is None:
            return []
        splash, main = skill
        self._check_rate("attack", self._attack_rate)
        hits = [(parsed.main_target, main, False)] if main else []
        hits += [(serial, splash, True) for serial in dict.fromkeys(parsed.targets)]
        replies: list[bytes] = []
        for serial, amount, around in hits:
            target = self._npc_world().get(serial)
            if target is None or not target.definition.monster or amount <= 0:
                continue
            away = sum(
                (a - b) ** 2
                for a, b in zip(target.position, self.state.world_position)
            )
            # ponytail: a spell lands up to its cast range plus its area away
            if away > (2 * MAX_ATTACK_RANGE) ** 2:
                continue
            damage = self._apply_attack_bonuses(min(amount, MAX_ATTACK_DAMAGE))
            if range_critical(parsed.skill_code, around):
                damage = critical_hit(
                    damage,
                    parsed.critical,
                    self.state.character_level,
                    target.definition.level,
                    self.rng,
                )
            element = skill_element(parsed.skill_code, around)
            part = resist_part(parsed.skill_code, damage) if around else None
            if part is not None:
                damage = resisted(damage, target.definition, element, part)
                element = None
            replies.extend(self._strike_monster(serial, damage, element))
        LOG.info(
            "range attack skill=0x%x targets=%d damage=%d/%d",
            parsed.skill_code, len(hits), splash, main,
        )
        return replies

    def _strike_monster(
        self, serial: int, damage: int, element: str | None = None
    ) -> list[bytes]:
        target = self._npc_world().get(serial)
        if target is not None and target.definition.monster:
            damage = monster_takes(
                damage,
                target.definition,
                self.state.character_level,
                element,
                self.rng,
            )
            if damage <= 0:
                return []
        result = self._npc_world().damage_monster(serial, damage, self.clock())
        if result is None:
            LOG.warning(
                "attack target is not a monster serial=0x%08x",
                serial,
            )
            return []
        LOG.debug(
            "attack target=0x%08x damage=%d life=%d killed=%s",
            result.serial,
            result.damage,
            result.life,
            result.killed,
        )
        buff_packets = self._register_monster_hit(self.clock())
        if not result.killed:
            # without this the client's HP bar for the monster never moves
            definition = result.definition
            # original rule: only a blow worth a fifth of its life (a tenth up
            # to level 14) can stagger it, at the monster's own stun chance
            share = 5 if definition.level > 14 else 10
            hurt = (
                monster_motions(definition.model_name, MOTION_STATE_DAMAGE)
                if result.damage * share >= definition.life_max
                and self.rng.randrange(100) < definition.stun_percent
                else ()
            )
            index, angle, frames = 0, result.angle, ((0, 0),)
            if hurt:
                index, frame = self.rng.choice(hurt)
                angle = facing(result.position, self.state.world_position)
                frames = ((0, frame), (70, 0xFFFF0000 | 80))
                self._npc_world().stagger(result.serial)
            self._send_npc_group(
                buff_packets,
                pack_attack_motion(
                    result.serial,
                    self.state.object_serial,
                    result.position,
                    angle,
                    index,
                    result.life,
                    definition.life_max,
                    frames=frames,
                ),
                result.position,
            )
            return buff_packets
        shadow = self._shadow_active()
        if (
            not shadow
            and self.state.quests.record_kill(result.definition.name)
        ):
            self._persist_quests()
        replies: list[bytes] = list(buff_packets)
        if not shadow:
            self._award_monster_exp(result, replies)
            self._award_monster_drops(result, replies)
        death = monster_motions(
            result.definition.model_name, MOTION_STATE_DEAD
        )
        if death:
            index, frame = death[0]
            # the client only takes a motion from a PlayBuff, never PLAYDATA1
            packet = pack_attack_motion(
                result.serial,
                self.state.object_serial,
                result.position,
                result.angle,
                index,
                0,
                result.definition.life_max,
                frames=((0, frame), (70, 0xFFFF0000 | 80)),
            )
        else:
            packet = pack_play_data_entries(
                [(result.serial, result.position, result.angle)],
                motion_state=MOTION_STATE_DEAD,
            )
        self._send_npc_group(replies, packet, result.position)
        return replies

    def _audit_provenance(
        self,
        *,
        source: str,
        item_code: int,
        item_name: str,
        item_head: int,
        count: int,
        value: int,
        delivered: bool = True,
        mob_name: str = "",
        mob_serial: int = 0,
        npc_name: str = "",
        npc_serial: int = 0,
        counterparty: str = "",
        spot: tuple[int, int, int] | None = None,
    ) -> DropRecord | None:
        if self.drop_ledger is None:
            return None
        return self.drop_ledger.record(
            DropRecord(
                serial=self.drop_ledger.new_serial(),
                audit_id=uuid.uuid4().hex,
                source=source,
                account=self.state.account or "",
                character=self.state.character or "",
                level=self.state.character_level,
                item_code=item_code,
                item_name=item_name,
                item_head=item_head,
                count=count,
                mob_name=mob_name,
                mob_serial=mob_serial,
                npc_name=npc_name,
                npc_serial=npc_serial,
                counterparty=counterparty,
                spot=(
                    self.state.world_position
                    if spot is None
                    else spot
                ),
                area=self.state.world_area,
                timestamp=self.clock(),
                value=value,
                delivered=delivered,
            )
        )

    def _player_name(self, serial: int) -> str:
        if self.world_hub is None or not serial:
            return ""
        info = self.world_hub.member_info(serial)
        return info.name if info is not None else ""

    def _party_recipients(self) -> list[GameProtocol]:
        if (
            self.party_registry is None
            or self.world_hub is None
            or not self.state.object_serial
        ):
            return [self]
        party = self.party_registry.party_of(self.state.object_serial)
        if party is None:
            return [self]
        recipients: list[GameProtocol] = [self]
        shift = self.world_hub._position_shift
        limit = (PARTY_SHARE_DISTANCE << shift) ** 2
        for serial in party.members:
            if serial == self.state.object_serial:
                continue
            info = self.world_hub.member_info(serial)
            if info is None:
                continue
            dx = info.x - self.state.world_position[0]
            dz = info.z - self.state.world_position[2]
            if dx * dx + dz * dz > limit:
                continue
            peer = self.world_hub.connection_of(serial)
            if isinstance(peer, GameProtocol) and peer.state.character:
                recipients.append(peer)
        return recipients

    def _party_drop_recipients(self) -> list[GameProtocol]:
        if not self.config.enable_partyitem:
            return [self]
        return self._party_recipients()

    def _award_monster_exp(
        self, result: MonsterDamage, replies: list[bytes]
    ) -> None:
        if self._shadow_active():
            return
        exp = result.definition.exp_reward
        if exp <= 0:
            return
        recipients = self._party_recipients()
        share = max(1, exp // len(recipients))
        remainder = exp - share * len(recipients)
        now = self.clock()
        for peer in recipients:
            amount = share + (remainder if peer is self else 0)
            level = peer.state.character_level
            if level > 0:
                amount = level_gap_exp(amount, result.definition.level - level)
            if amount <= 0:
                continue
            bonus = peer._premium_exp_bonus(now)
            if bonus:
                amount += (amount * bonus) // 100
            code = (
                SM_TRANSCODE_ADDEXP
                if peer is self
                else SM_TRANSCODE_ADDEXP_PARTY
            )
            checksum = to_signed32(
                ((amount * 3 + result.serial * 13) * 2002)
                & 0xFFFFFFFF
            )
            packet = pack_command(
                code,
                wparam=amount,
                lparam=result.serial,
                sparam=checksum,
                eparam=_exp_guard(checksum),
            )
            if peer is self:
                replies.append(packet)
            elif self.world_hub is not None:
                self.world_hub.send_to(peer.state.object_serial, packet)

    def _award_monster_drops(
        self, result: MonsterDamage, replies: list[bytes]
    ) -> None:
        if self._shadow_active():
            return
        if self.drop_ledger is None or not self.state.character:
            return
        recipients = self._party_drop_recipients()
        for entry in result.definition.drops:
            count = entry.roll(self.rng)
            if count > 0:
                self._grant_monster_drop(
                    result, entry.code, count, recipients
                )
        for group in result.definition.drop_groups:
            drop = group.roll(self.rng)
            if drop is None:
                continue
            if drop.money:
                packet = self._grant_money_drop(
                    result, drop.money, recipients
                )
                if packet is not None:
                    replies.append(packet)
                continue
            self._grant_monster_drop(
                result, drop.code, 1, recipients
            )
        bonus = self._premium_drop_bonus(self.clock())
        if bonus > 0 and self.rng.randrange(100) < bonus:
            self._bonus_drop_roll(result, replies, recipients)
        if (
            self.config.enable_christmas
            and self.rng.randrange(10000) < XMAS_HAT_DROP_CHANCE
        ):
            self._drop_santa_hat(result, replies)
        if self._item_dropped:
            self._item_dropped = False
            self._refresh_ground_items(replies, force=True)

    def _grant_money_drop(
        self,
        result: MonsterDamage,
        amount: int,
        recipients: list[GameProtocol],
    ) -> bytes | None:
        assert self.drop_ledger is not None
        order = list(recipients)
        if len(order) > 1:
            start = self.rng.randrange(len(order))
            order = order[start:] + order[:start]
        receiver = order[0]
        head = self.drop_ledger.new_serial()
        if receiver.state.character_money >= MONEY_MAX:
            receiver._add_money(amount)
            receiver._audit_provenance(
                source="drop-money",
                item_code=MONEY_ITEM_CODE,
                item_name=MONEY_ITEM_NAME,
                item_head=head,
                count=1,
                value=amount,
                delivered=True,
                mob_name=result.definition.name,
            )
            return None
        info = ItemInfo()
        info.set_code(MONEY_ITEM_CODE)
        info.set_name(str(amount))
        info.set(ITEM_INFO_MONEY_OFFSET, "<i", amount)
        info.seal(head)
        receiver.ground_items.add(
            info.to_bytes(),
            MONEY_ITEM_CODE,
            str(amount),
            result.position[0],
            result.position[1],
            result.position[2],
            owner=receiver.state.character or "",
            money=amount,
        )
        receiver._audit_provenance(
            source="drop-money",
            item_code=MONEY_ITEM_CODE,
            item_name=MONEY_ITEM_NAME,
            item_head=head,
            count=1,
            value=amount,
            delivered=True,
            mob_name=result.definition.name,
        )
        packet = receiver._ground_snapshot_packet()
        receiver._ground_refresh_time = receiver.monotonic()
        if receiver is self:
            return packet
        if packet is not None and self.world_hub is not None:
            self.world_hub.send_to(
                receiver.state.object_serial, packet
            )
        return None

    def _grant_monster_drop(
        self,
        result: MonsterDamage,
        code: int,
        count: int,
        recipients: list[GameProtocol],
    ) -> None:
        """Leave the drop on the ground; picking it up gives the item."""
        assert self.drop_ledger is not None
        receiver = recipients[self.rng.randrange(len(recipients))]
        requirement = (
            receiver.item_requirements.get(code)
            if receiver.item_requirements is not None
            else None
        )
        # ponytail: a stack of potions lands as at most four bottles
        for _ in range(min(count, 4) if requirement is not None else 1):
            serial = self.drop_ledger.new_serial()
            if requirement is not None:
                info = item_info_from_requirement(
                    requirement, head=serial, rng=self.rng
                )
                info.seal(serial)
                receiver.ground_items.add(
                    info.to_bytes(),
                    code,
                    requirement.name or requirement.code_name,
                    *result.position,
                    owner=receiver.state.character or "",
                )
                self._item_dropped = True
            receiver._audit_provenance(
                source="drop",
                item_code=code,
                item_name=(
                    requirement.name if requirement is not None else ""
                ),
                item_head=serial,
                count=1,
                value=requirement.price if requirement is not None else 0,
                delivered=requirement is not None,
                mob_name=result.definition.name,
                mob_serial=result.serial,
                spot=result.position,
            )

    def _party_members(self, party) -> list:
        if self.world_hub is None:
            return []
        members = []
        for serial in party.members:
            info = self.world_hub.member_info(serial)
            if info is not None:
                members.append(info)
        return members

    def _party_update_packet(self, party) -> bytes:
        return pack_party_update(party.master, self._party_members(party))

    def _party_playupdate_packet(self, party) -> bytes:
        return pack_party_playupdate(
            party.master, self._party_members(party)
        )

    def _broadcast_party(
        self, party, packet: bytes, *, include_playupdate: bool = True
    ) -> None:
        if self.world_hub is None:
            return
        playupdate = (
            self._party_playupdate_packet(party)
            if include_playupdate
            else None
        )
        for serial in tuple(party.members):
            self.world_hub.send_to(serial, packet)
            if playupdate is not None:
                self.world_hub.send_to(serial, playupdate)

    def _release_party(self, serials) -> None:
        if self.world_hub is None:
            return
        packet = pack_party_release()
        for serial in serials:
            self.world_hub.send_to(serial, packet)

    def _client_check_allowed(self, code: int) -> bool:
        allowed = self.config.client_checksums
        if not allowed:
            return True
        if self._admin_level() > ACCESS_LEVEL_PLAYER:
            return True
        return (code & 0xFFFFFFFF) in allowed

    def _invite_party_by_name(self, name: str) -> list[bytes]:
        if (
            self.party_registry is None
            or self.world_hub is None
            or not self.state.object_serial
        ):
            return [
                pack_server_chat_message("Party system is unavailable.")
            ]
        name = name.strip()
        serial = self.state.object_serial
        target_serial = self.world_hub.find_by_name(name)
        if target_serial is None:
            return [pack_server_chat_message(f"{name} is not online.")]
        if target_serial == serial:
            return [
                pack_server_chat_message(
                    "You cannot invite yourself to a party."
                )
            ]
        inviter = self.world_hub.member_info(serial)
        target = self.world_hub.member_info(target_serial)
        if inviter is None or target is None:
            return [pack_server_chat_message(f"{name} is not online.")]
        if self.party_registry.has_invite(serial, target_serial):
            return [
                pack_server_chat_message(
                    f"Party request already sent to {target.name}."
                )
            ]
        if not self.party_registry.invite(serial, target_serial):
            return [
                pack_server_chat_message(
                    f"Cannot send party request to {target.name}."
                )
            ]
        self.world_hub.send_to(
            target_serial,
            pack_party_request(serial, inviter.name),
        )
        return [
            pack_server_chat_message(
                f"Party request sent to {target.name}."
            )
        ]

    def _party_member_names(self, party) -> list[str]:
        names: list[str] = []
        for serial in party.members:
            info = (
                self.world_hub.member_info(serial)
                if self.world_hub is not None
                else None
            )
            names.append(info.name if info is not None else f"#{serial}")
        return names

    def _handle_party_chat_command(
        self, cmd: str, parts: list[str]
    ) -> list[bytes] | None:
        if cmd not in (
            "동료정보",
            "동료탈퇴",
            "동료추방",
            "동료해산",
            "동료이임",
        ):
            return None
        if (
            self.party_registry is None
            or self.world_hub is None
            or not self.state.object_serial
        ):
            return [
                pack_server_chat_message("Party system is unavailable.")
            ]
        serial = self.state.object_serial & 0xFFFFFFFF
        party = self.party_registry.party_of(serial)
        if cmd == "동료정보":
            if party is None:
                return [pack_server_chat_message("Party: none")]
            master = self.world_hub.member_info(party.master)
            master_name = master.name if master is not None else f"#{party.master}"
            names = "/".join(self._party_member_names(party))
            return [
                pack_server_chat_message(
                    f"Party: state=member, master({master_name}), "
                    f"members({names}/)"
                )
            ]
        if cmd == "동료탈퇴":
            if party is None:
                return [pack_server_chat_message("You are not in a party.")]
            left, disbanded = self.party_registry.leave(serial)
            self._release_party((serial,))
            if left is not None:
                if disbanded:
                    self._release_party(left.members)
                else:
                    self._broadcast_party(
                        left, self._party_update_packet(left)
                    )
            return [pack_server_chat_message("Left the party.")]
        if cmd == "동료해산":
            if party is None:
                return [pack_server_chat_message("You are not in a party.")]
            if party.master != serial:
                return [
                    pack_server_chat_message(
                        "Only the party master can disband the party."
                    )
                ]
            left, _ = self.party_registry.leave(serial)
            self._release_party(
                (serial, *(left.members if left is not None else ()))
            )
            return [pack_server_chat_message("Party disbanded.")]
        if party is None:
            return [pack_server_chat_message("You are not in a party.")]
        if len(parts) < 2:
            usage = (
                "Usage: //동료추방 <name>"
                if cmd == "동료추방"
                else "Usage: //동료이임 <name>"
            )
            return [pack_server_chat_message(usage)]
        target_name = " ".join(parts[1:]).strip()
        target_serial = self.world_hub.find_by_name(target_name)
        if target_serial is None:
            return [pack_server_chat_message(f"{target_name} is not online.")]
        if cmd == "동료추방":
            party = self.party_registry.kick(serial, target_serial)
            if party is None:
                return [
                    pack_server_chat_message(
                        f"Cannot kick {target_name} from the party."
                    )
                ]
            self._release_party((target_serial,))
            self._broadcast_party(party, self._party_update_packet(party))
            return [
                pack_server_chat_message(
                    f"Kicked {target_name} from the party."
                )
            ]
        party = self.party_registry.transfer(serial, target_serial)
        if party is None:
            return [
                pack_server_chat_message(
                    f"Cannot transfer party leadership to {target_name}."
                )
            ]
        self._broadcast_party(party, self._party_update_packet(party))
        return [
            pack_server_chat_message(
                f"Party leadership transferred to {target_name}."
            )
        ]

    def _maybe_party_playupdate(self, *, force: bool = False) -> None:
        if (
            self.party_registry is None
            or self.world_hub is None
            or not self.state.object_serial
        ):
            return
        party = self.party_registry.party_of(self.state.object_serial)
        if party is None:
            return
        now = self.clock()
        if (
            not force
            and self.party_update_interval > 0
            and now - self.state.party_update_at
            < self.party_update_interval
        ):
            return
        self.state.party_update_at = now
        packet = self._party_playupdate_packet(party)
        for member in tuple(party.members):
            self.world_hub.send_to(member, packet)

    def _handle_party_join(self, packet: bytes) -> list[bytes]:
        if (
            self.party_registry is None
            or self.world_hub is None
            or not self.state.object_serial
        ):
            return []
        target = unpack_command(packet).wparam & 0xFFFFFFFF
        serial = self.state.object_serial & 0xFFFFFFFF
        if target == serial:
            return []
        if self.party_registry.has_invite(target, serial):
            party = self.party_registry.accept(target, serial)
            if party is not None:
                self._broadcast_party(
                    party, self._party_update_packet(party)
                )
            return []
        inviter = self.world_hub.member_info(serial)
        if (
            inviter is None
            or self.world_hub.member_info(target) is None
            or not self.party_registry.invite(serial, target)
        ):
            return []
        self.world_hub.send_to(
            target, pack_party_request(serial, inviter.name)
        )
        LOG.debug(
            "party invite from=0x%08x to=0x%08x", serial, target
        )
        return []

    def _handle_party_command(self, packet: bytes) -> list[bytes]:
        if (
            self.party_registry is None
            or self.world_hub is None
            or not self.state.object_serial
        ):
            return []
        command = unpack_command(packet)
        serial = self.state.object_serial & 0xFFFFFFFF
        target = command.wparam & 0xFFFFFFFF
        party = self.party_registry.party_of(serial)
        if party is None:
            return []
        if command.lparam == 3:
            party, disbanded = self.party_registry.leave(serial)
            self._release_party((serial,))
            if party is not None:
                if disbanded:
                    self._release_party(party.members)
                else:
                    self._broadcast_party(
                        party, self._party_update_packet(party)
                    )
            return []
        if command.lparam == 1:
            if party.master != serial:
                return []
            party, _ = self.party_registry.leave(serial)
            self._release_party((serial, *(party.members if party else ())))
            return []
        if command.lparam == 2:
            party = self.party_registry.kick(serial, target)
            if party is not None:
                self._release_party((target,))
                self._broadcast_party(
                    party, self._party_update_packet(party)
                )
            return []
        if command.lparam == 0:
            party = self.party_registry.transfer(serial, target)
            if party is not None:
                self._broadcast_party(
                    party, self._party_update_packet(party)
                )
        return []

    def _handle_party_chat(self, packet: bytes) -> list[bytes]:
        if (
            self.party_registry is None
            or self.world_hub is None
            or not self.state.object_serial
        ):
            return []
        serial = self.state.object_serial & 0xFFFFFFFF
        party = self.party_registry.party_of(serial)
        if party is None:
            return []
        parsed = parse_chat_message(packet)
        message = pack_whisper_message(serial, parsed.message, dw_ip=4)
        for member in tuple(party.members):
            if member != serial:
                self.world_hub.send_to(member, message)
        return []

    def _handle_trade_command(self, packet: bytes) -> list[bytes]:
        if (
            self.trade_registry is None
            or self.world_hub is None
            or not self.state.object_serial
        ):
            return []
        serial = self.state.object_serial & 0xFFFFFFFF
        command = unpack_command(packet)
        target = command.wparam & 0xFFFFFFFF
        flag = command.lparam
        sender = command.sparam & 0xFFFFFFFF
        if sender not in (0, serial) or not target or target == serial:
            return []
        if flag == 0:
            allowed = self.trade_registry.request(serial, target)
        elif flag == 1:
            allowed = self.trade_registry.accept(serial, target)
        elif flag == 2:
            allowed = self.trade_registry.partner(serial) == target
        elif flag == 3:
            self.trade_registry.cancel(serial)
            allowed = True
        else:
            return []
        if not allowed:
            return []
        if not self.world_hub.send_to(target, packet):
            self.trade_registry.cancel(serial)
        return []

    def _claim_trade_credit(self) -> None:
        if self.trade_registry is None or not self.state.object_serial:
            return
        sender = self.trade_registry.sender_of(self.state.object_serial)
        counterparty = self._player_name(sender) if sender else ""
        credit = self.trade_registry.claim(self.state.object_serial)
        if credit.money:
            self._add_money(credit.money)
            self._audit_provenance(
                source="trade",
                item_code=0x05010000,
                item_name="GOLD",
                item_head=0,
                count=1,
                value=credit.money,
                counterparty=counterparty,
            )
            LOG.debug(
                "trade credit money=%d money=%d",
                credit.money,
                self.state.character_money,
            )
        for item in credit.items:
            if not self._receive_trade_item(item):
                LOG.warning(
                    "trade credit deferred code=0x%08x count=%d",
                    item.code,
                    item.count,
                )
                self.trade_registry.return_items(
                    self.state.object_serial, [item]
                )
                continue
            requirement = (
                self.item_requirements.get(item.code)
                if self.item_requirements is not None
                else None
            )
            self._audit_provenance(
                source="trade",
                item_code=item.code,
                item_name=(
                    requirement.name if requirement is not None else ""
                ),
                item_head=item.head,
                count=item.count,
                value=(
                    requirement.price * item.count
                    if requirement is not None
                    else 0
                ),
                counterparty=counterparty,
            )

    def _receive_trade_item(self, item: TradeCreditItem) -> bool:
        requirement = self.item_requirements.get(item.code)
        price = requirement.price if requirement is not None else 0
        weight = requirement.weight if requirement is not None else 0
        max_weight = self._max_weight()
        if (
            max_weight > 0
            and self.state.weight + weight * item.count > max_weight
        ):
            return False
        if item_category(item.code) == "potion":
            if self.state.potion_space > 0:
                owned = (
                    self.state.shop_ledger.count(item.code)
                    + self._record_item_count(item.code)
                )
                if owned + item.count > self.state.potion_space:
                    return False
            if self.state.shop_ledger.add(
                item.code, item.count, price
            ) is None:
                return False
            self.state.weight += weight * item.count
            return True
        self.state.record_items += (
            RecordItem(
                item_count=item.count,
                x=0,
                y=0,
                position=0,
                info=b"",
                code=item.code,
                head=item.head,
                checksum=item.checksum,
                price=price,
                weight=weight,
                name=(
                    requirement.name if requirement is not None else ""
                ),
            ),
        )
        self.state.weight += weight * item.count
        LOG.debug(
            "trade credit item code=0x%08x head=%d",
            item.code,
            item.head,
        )
        return True

    @staticmethod
    def _trade_potion_count(value: int) -> int:
        return (0x5CBC ^ (value >> 16) ^ value) & 0xFFFF

    def _owned_trade_count(self, code: int) -> int:
        return (
            sum(
                item.item_count
                for item in self.state.record_items
                if item.code == code
            )
            + self.state.shop_ledger.count(code)
            + sum(
                1
                for item in self.state.inventory.snapshot()
                if item.code == code
            )
        )

    def _plan_trade_items(self, key: TradeItemKey) -> TradeItemPlan | None:
        record: list[RecordItem | None] = list(self.state.record_items)
        ledger = [
            ShopEntry(entry.code, entry.count)
            for entry in self.state.shop_ledger.entries
        ]
        inventory_removals = []
        credits: list[TradeCreditItem] = []
        for entry in key.items:
            if not entry.code:
                continue
            if item_category(entry.code) == "potion":
                count = self._trade_potion_count(entry.checksum)
                if count <= 0:
                    return None
                remaining = count
                for index, item in enumerate(record):
                    if remaining <= 0:
                        break
                    if item.code != entry.code:
                        continue
                    taken = min(remaining, item.item_count)
                    remaining -= taken
                    record[index] = (
                        replace(item, item_count=item.item_count - taken)
                        if item.item_count > taken
                        else None
                    )
                for ledger_entry in ledger:
                    if remaining <= 0:
                        break
                    if ledger_entry.code != entry.code:
                        continue
                    taken = min(remaining, ledger_entry.count)
                    ledger_entry.count -= taken
                    remaining -= taken
                for item in self.state.inventory.snapshot():
                    if remaining <= 0:
                        break
                    if item.code == entry.code:
                        inventory_removals.append(item)
                        remaining -= 1
                if remaining:
                    return None
                credits.append(
                    TradeCreditItem(entry.code, 0, entry.checksum, count)
                )
                continue
            found = None
            for index, item in enumerate(record):
                if item is None or item.code != entry.code:
                    continue
                if (not entry.key or item.head == entry.key) and (
                    not entry.checksum or item.checksum == entry.checksum
                ):
                    found = item
                    record[index] = None
                    break
            if found is not None:
                credits.append(
                    TradeCreditItem(
                        entry.code, found.head, found.checksum, 1
                    )
                )
                continue
            for ledger_entry in ledger:
                if ledger_entry.code == entry.code and ledger_entry.count:
                    ledger_entry.count -= 1
                    credits.append(
                        TradeCreditItem(
                            entry.code, entry.key, entry.checksum, 1
                        )
                    )
                    found = ledger_entry
                    break
            if found is not None:
                continue
            for item in self.state.inventory.snapshot():
                if item.code == entry.code and item not in inventory_removals:
                    inventory_removals.append(item)
                    credits.append(
                        TradeCreditItem(
                            entry.code, entry.key, entry.checksum, 1
                        )
                    )
                    found = item
                    break
            if found is None:
                return None
        for item in inventory_removals:
            if not self.state.inventory.has(item):
                return None
        return TradeItemPlan(
            credits,
            tuple(item for item in record if item is not None),
            [entry for entry in ledger if entry.count],
            inventory_removals,
        )

    def _commit_trade_plan(
        self, plan: TradeItemPlan, target: int, money: int = 0
    ) -> None:
        if self.trade_registry is None:
            return
        for item in plan.inventory_removals:
            self.state.inventory.remove(item)
        self.state.record_items = plan.record_items
        self.state.shop_ledger.entries = plan.ledger_entries
        removed_weight = 0
        for item in plan.credits:
            requirement = self.item_requirements.get(item.code)
            if requirement is not None:
                removed_weight += requirement.weight * item.count
        self.state.weight = max(0, self.state.weight - removed_weight)
        self.trade_registry.record_transfer(
            self.state.object_serial, target, money, plan.credits
        )

    def _owns_trade_item(
        self, code: int, key: int, checksum: int
    ) -> bool:
        potion = item_category(code) == "potion"
        for item in self.state.record_items:
            if item.code != code:
                continue
            if potion:
                return True
            if (not key or item.head == key) and (
                not checksum or item.checksum == checksum
            ):
                return True
        if self.state.shop_ledger.count(code) > 0:
            return True
        return any(
            item.code == code for item in self.state.inventory.snapshot()
        )

    def _validate_trade_key(
        self, key: TradeItemKey, serial: int, target: int
    ) -> bool:
        if key.sender != serial or key.receiver != target:
            return False
        money = (
            key.money - TRADE_MONEY_BASE if key.money else 0
        )
        if (
            money < 0
            or money
            > self.state.character_money
            + self.state.money_reserve.total()
        ):
            LOG.warning(
                "trade money rejected money=%d server=%d",
                money,
                self.state.character_money,
            )
            return False
        for entry in key.items:
            if not entry.code:
                continue
            if item_category(entry.code) == "potion":
                count = self._trade_potion_count(entry.checksum)
                if count <= 0 or count > self._owned_trade_count(
                    entry.code
                ):
                    LOG.warning(
                        "trade potion rejected code=0x%08x count=%d",
                        entry.code,
                        count,
                    )
                    return False
            elif not self._owns_trade_item(
                entry.code, entry.key, entry.checksum
            ):
                LOG.warning(
                    "trade item rejected code=0x%08x key=%d checksum=%d",
                    entry.code,
                    entry.key,
                    entry.checksum,
                )
                return False
        return True

    def _handle_trade_relay(self, packet: bytes) -> list[bytes]:
        if (
            self.trade_registry is None
            or self.world_hub is None
            or not self.state.object_serial
        ):
            return []
        serial = self.state.object_serial & 0xFFFFFFFF
        try:
            parsed = parse_trade_header(packet)
        except ProtocolError:
            return []
        if parsed.sender != serial:
            return []
        if self.trade_registry.partner(serial) != parsed.receiver:
            return []
        key = None
        signature = None
        plan = None
        duplicate = False
        if parsed.code == SM_TRANSCODE_TRADE_ITEMKEY:
            try:
                key = parse_trade_item_key(packet)
            except ProtocolError:
                return []
            if key.sender != serial or key.receiver != parsed.receiver:
                return []
            signature = (
                key.money,
                tuple(
                    (entry.code, entry.key, entry.checksum)
                    for entry in key.items
                ),
            )
            duplicate = self.trade_registry.key_seen(
                serial, signature
            )
            if not duplicate:
                if not self._validate_trade_key(
                    key, serial, parsed.receiver
                ):
                    return []
                plan = self._plan_trade_items(key)
                if plan is None:
                    LOG.warning("trade item transfer rejected")
                    return []
        if not self.world_hub.send_to(
            parsed.receiver, packet[: parsed.size]
        ):
            self.trade_registry.cancel(serial)
            return []
        if key is not None and signature is not None and not duplicate:
            self.trade_registry.mark_key(serial, signature)
            money = key.money - TRADE_MONEY_BASE if key.money else 0
            if money:
                self._spend_money(money)
            if plan is not None:
                self._commit_trade_plan(plan, parsed.receiver, money)
        return []

    def cleanup_trade(self) -> None:
        if self.trade_registry is None or not self.state.object_serial:
            return
        serial = self.state.object_serial & 0xFFFFFFFF
        pair = self.trade_registry.cancel(serial)
        if pair is not None and self.world_hub is not None:
            self.world_hub.send_to(
                pair.second,
                pack_command(
                    SM_TRANSCODE_TRADE_REQUST,
                    wparam=serial,
                    lparam=3,
                    sparam=pair.second,
                ),
            )

    def cleanup_party(self) -> None:
        if self.party_registry is None or not self.state.object_serial:
            return
        serial = self.state.object_serial & 0xFFFFFFFF
        self.party_registry.cancel_invites(serial)
        party = self.party_registry.party_of(serial)
        if party is None:
            return
        party, disbanded = self.party_registry.leave(serial)
        if party is None:
            return
        if disbanded:
            self._release_party(party.members)
        else:
            self._broadcast_party(
                party, self._party_update_packet(party)
            )

    def _status_snapshot(self) -> dict[str, object]:
        return {
            "level": self.state.character_level,
            "job": self.state.character_job,
            "life": self.state.life,
            "life_max": self.state.life_max,
            "mana": self.state.mana,
            "mana_max": self.state.mana_max,
            "stamina": self.state.stamina,
            "stamina_max": self.state.stamina_max,
            "weight": self.state.weight,
            "weight_max": self._max_weight(),
            "potion_space": self.state.potion_space,
            "money": self.state.character_money,
            "money_reserve": self.state.money_reserve.total(),
            "money_reserve_display": self.state.money_reserve.display(),
            "shadow": self._shadow_active(),
            "admin": self._admin(),
            "prestige": self.state.prestige.prestige,
            "prestige_max_level": self.state.prestige.max_level,
            "prestige_unlocks": self.state.prestige.unlocks(),
            "skill_issues": list(self.state.skill_issues),
            "attributes": dict(self.state.character_stats),
            "equipment": self._equipment_stats(),
            "issues": self.state.equipment_issues,
        }

    def _nearest_npc(self):
        npcs = tuple(
            npc
            for npc in self._npc_world().nearby(
                self.state.world_position, TALK_RADIUS
            )
            if not npc.definition.monster
        )
        if not npcs:
            return None
        return min(
            npcs,
            key=lambda npc: (
                (npc.position[0] - self.state.world_position[0]) ** 2
                + (npc.position[1] - self.state.world_position[1]) ** 2
                + (npc.position[2] - self.state.world_position[2]) ** 2,
                npc.serial,
            ),
        )

    def _persist_quests(self) -> None:
        if self.state.character:
            self.storage.save_quest_state(
                self.state.character, self.state.quests.to_state()
            )

    def _admin_level(self) -> int:
        granted = getattr(self.state, "admin_grant_level", 0) or 0
        level = max(ACCESS_LEVEL_PLAYER, int(granted))
        if self.admin_policy is not None:
            account = self.state.account or ""
            character = self.state.character or ""
            level = max(
                level,
                self.admin_policy.level(account, character, self.remote_ip),
            )
            if self.state.admin_login_authenticated:
                identity_level = self.admin_policy.identity_level(
                    account, character
                )
                if identity_level is not None:
                    level = max(level, identity_level, ADMIN_LOGIN_LEVEL)
        return min(level, ACCESS_LEVEL_MAX)

    def _admin(self) -> bool:
        return self._admin_level() > ACCESS_LEVEL_PLAYER

    def _gm_cheat_allowed(self, level: int, minimum: int) -> bool:
        return level >= minimum or (
            level >= 1 and getattr(self.config, "gm_cheats", False)
        )

    def _active_specific_job(self) -> int:
        now = self.clock()
        if (
            self.state.specific_job_expires
            and self.state.specific_job_expires < now
        ):
            self.state.specific_job_code = 0
            self.state.specific_job_expires = 0
        return self.state.specific_job_code

    def _active_item_time_adjust(self) -> int:
        now = self.clock()
        if (
            self.state.item_time_adjust_expires
            and self.state.item_time_adjust_expires < now
        ):
            self.state.item_time_adjust = 0
            self.state.item_time_adjust_expires = 0
        return self.state.item_time_adjust

    @staticmethod
    def _item_accepts_time_adjust(code: int) -> bool:
        family = code & 0xFFFF0000
        low = code & 0x0000FFFF
        if family in (0x02010000, 0x02050000) and low >= 0x2F00:
            return True
        if family == 0x03010000 and low in (0x3000, 0x3100):
            return True
        if family == 0x03050000 and low in (0x2B00, 0x2C00):
            return True
        return False

    def _gm_item_created_at(self, requirement) -> int:
        now = self.clock()
        adjust = self._active_item_time_adjust()
        if adjust and self._item_accepts_time_adjust(requirement.code):
            return now + adjust
        return now

    def _handle_admin_command(
        self, message: bytes
    ) -> list[bytes] | None:
        text = message.decode("utf-8", "replace").strip()
        parts = text.split()
        if not parts or parts[0].casefold() not in ("admin", "gm"):
            return None
        level = self._admin_level()
        sub = parts[1].casefold() if len(parts) > 1 else ""
        if sub in ("", "help"):
            allowed = [
                name
                for name, needed in ADMIN_COMMANDS.items()
                if needed <= level
            ]
            return [
                pack_server_chat_message(
                    f"Admin level {level} "
                    f"({ACCESS_LEVEL_NAMES[level]}): help | "
                    + (" | ".join(allowed) or "no commands")
                )
            ]
        required = ADMIN_COMMANDS.get(sub)
        if required is None:
            return [
                pack_server_chat_message("Unknown admin command.")
            ]
        if level < required:
            return [pack_server_chat_message("Access denied.")]
        if sub == "pos":
            x, y, z = self.state.world_position
            return [
                pack_server_chat_message(
                    f"Position: x={x} y={y} z={z} "
                    f"area=0x{self.state.world_area:08x}"
                )
            ]
        if sub == "info":
            return [
                pack_server_chat_message(
                    f"{self.state.character or '?'} "
                    f"level={self.state.character_level} "
                    f"money={self.state.character_money} "
                    f"reserve={self.state.money_reserve.display()} "
                    f"prestige={self.state.prestige.prestige}"
                ),
                pack_server_chat_message(
                    f"serial=0x{self.state.object_serial:08x} "
                    f"shadow={self._shadow_active()} "
                    f"admin={ACCESS_LEVEL_NAMES[level]}"
                ),
            ]
        if sub == "logs":
            path = self.storage.data_root / "rate_audit.jsonl"
            try:
                lines = path.read_text(
                    encoding="utf-8"
                ).splitlines()
            except OSError:
                lines = []
            count = 5
            if len(parts) > 2 and parts[2].isdigit():
                count = max(1, min(20, int(parts[2])))
            tail = [line for line in lines if line.strip()][-count:]
            if not tail:
                return [pack_server_chat_message("No logs.")]
            return [
                pack_server_chat_message(f"log: {line[:200]}")
                for line in tail
            ]
        if sub == "who":
            names: list[str] = []
            if self.world_hub is not None:
                for serial, _position in (
                    self.world_hub.player_positions()
                ):
                    info = self.world_hub.member_info(serial)
                    if info is not None:
                        names.append(
                            f"{info.name}(0x{serial:08x})"
                        )
            return [
                pack_server_chat_message(
                    "Players: " + (", ".join(names) or "none")
                )
            ]
        if sub == "say":
            parts_text = text.split(None, 2)
            if len(parts_text) < 3:
                return [
                    pack_server_chat_message("Usage: admin say <msg>")
                ]
            if self.world_hub is not None and self.state.object_serial:
                self.world_hub.broadcast_chat(
                    self.state.object_serial,
                    ("[GM] " + parts_text[2]).encode("utf-8"),
                )
            return [pack_server_chat_message("Sent.")]
        if sub == "money":
            amount = self._admin_number(parts)
            if amount is None:
                return [
                    pack_server_chat_message("Usage: admin money <n>")
                ]
            gained = self._add_money(amount)
            return [
                pack_server_chat_message(
                    f"Money +{gained} => {self.state.character_money} "
                    f"(reserve {self.state.money_reserve.display()})"
                )
            ]
        if sub == "exp":
            amount = self._admin_number(parts)
            if amount is None or not self.state.object_serial:
                return [
                    pack_server_chat_message("Usage: admin exp <n>")
                ]
            amount = min(amount, 0x7FFFFFFF)
            serial = self.state.object_serial
            return [
                pack_command(
                    SM_TRANSCODE_ADDEXP,
                    wparam=amount,
                    lparam=serial,
                    sparam=to_signed32(
                        ((amount * 3 + serial * 13) * 2002)
                        & 0xFFFFFFFF
                    ),
                    eparam=_exp_guard((amount * 3 + serial * 13) * 2002),
                )
            ]
        return [
            pack_server_chat_message("Unknown admin command.")
        ]

    def _parse_spawn_args(
        self, parts: list[str], *, require_coords: bool
    ) -> tuple[str, int, int, int, int] | None:
        """Parse ``<name...> [count] [x y [z]]`` from a spawn command.

        The name may be several words (quote it if it ends with a number);
        trailing integers are read from the right as (count, x, y, z). Returns
        ``(name, count, x, y, z)`` or ``None`` when the arguments are invalid.
        Missing coordinates default to the player's current position; a missing
        ``z`` defaults to the player's current ``z``.
        """
        tokens = parts[1:]
        if not tokens:
            return None
        rest, tail = split_int_tail(tokens)
        name = " ".join(rest).strip()
        if not name:
            return None
        pos_x, pos_y, pos_z = self.state.world_position
        if require_coords:
            if len(tail) >= 4:
                if len(tail) > 4:
                    return None
                count, x, y, z = tail
            elif len(tail) == 3:
                count, x, y, z = tail[0], tail[1], tail[2], pos_z
            else:
                return None
        else:
            if len(tail) > 4:
                return None
            if len(tail) == 4:
                count, x, y, z = tail
            elif len(tail) == 3:
                count, x, y, z = tail[0], tail[1], tail[2], pos_z
            elif len(tail) == 1:
                count, x, y, z = tail[0], pos_x, pos_y, pos_z
            elif len(tail) == 2:
                return None
            else:
                count, x, y, z = 1, pos_x, pos_y, pos_z
        count = max(1, min(int(count), 20))
        return name, count, int(x), int(y), int(z)

    def _admin_spawn(
        self,
        *,
        query: str,
        monster: bool,
        ally: bool,
        count: int,
        x: int,
        y: int,
        z: int,
    ) -> list[bytes]:
        world = self._npc_world()
        definition = find_catalog_definition(world.catalog, query, monster=monster)
        kind = "monster" if monster else "NPC"
        if definition is None:
            other = find_catalog_definition(world.catalog, query, monster=not monster)
            if other is not None:
                example = "npc_spawn" if monster else "monster"
                return [
                    pack_server_chat_message(
                        f"'{query}' is {'an NPC' if monster else 'a monster'}; "
                        f'try /{example} "{other.name}"'
                    )
                ]
            return [
                pack_server_chat_message(
                    f"No {kind} named '{query}' in the world catalog."
                )
            ]
        count = max(1, min(int(count), 20))
        area = self.state.world_area
        angle = definition.angle or (0, 0, 0)
        offsets = [(0, 0)]
        if count > 1:
            radius = 32 * (1 + count // 8)
            offsets = [
                (
                    int(math.cos(2 * math.pi * i / count) * radius),
                    int(math.sin(2 * math.pi * i / count) * radius),
                )
                for i in range(count)
            ]
        spawned = []
        for dx, dz in offsets:
            try:
                spawned.append(
                    world.spawn(
                        definition,
                        (x + dx, y, z + dz),
                        angle=angle,
                        area=area,
                    )
                )
            except ValueError as exc:
                LOG.warning("admin spawn failed for %r: %s", definition.name, exc)
        if not spawned:
            return [pack_server_chat_message(f"Could not spawn '{definition.name}'.")]
        replies: list[bytes] = []
        self._send_npc_groups(replies, spawned, (x, y, z))
        LOG.info(
            "admin spawn %s name=%s count=%d at x=%d y=%d z=%d area=0x%08x by %s/%s",
            kind,
            definition.name,
            len(spawned),
            x,
            y,
            z,
            area,
            self.state.account or "?",
            self.state.character or "?",
        )
        suffix = " (ally)" if ally else ""
        replies.append(
            pack_server_chat_message(
                f"Spawned {len(spawned)}x '{definition.name}'{suffix} "
                f"at x={x} y={y} z={z}"
            )
        )
        return replies

    def _online_players(self) -> list[dict[str, object]]:
        records: list[dict[str, object]] = []
        seen_self = False
        if self.world_hub is not None:
            for raw in self.world_hub.players():
                record = dict(raw)
                if record.get("serial") == self.state.object_serial:
                    seen_self = True
                    record["account"] = (
                        record.get("account") or self.state.account or ""
                    )
                    record["ip"] = record.get("ip") or self.remote_ip
                    record["connect_time"] = (
                        record.get("connect_time") or self._connected_at
                    )
                records.append(record)
        if not seen_self and self.state.object_serial:
            records.append(
                {
                    "serial": self.state.object_serial,
                    "name": self.state.character or "",
                    "position": self.state.world_position,
                    "area": self.state.world_area,
                    "account": self.state.account or "",
                    "ip": self.remote_ip,
                    "connect_time": self._connected_at,
                }
            )
        return records

    def _format_player_record(self, record: dict[str, object]) -> str:
        connect_time = record.get("connect_time")
        online = 0
        if isinstance(connect_time, (int, float)) and connect_time > 0:
            online = max(0, (int(self.clock()) - int(connect_time)) // 60)
        account = record.get("account") or "?"
        name = record.get("name") or "?"
        ip = record.get("ip") or "?"
        return (
            f"Account( {account} ) Name( {name} ) IP( {ip} ) "
            f"Online( {online} min )"
        )

    def _handle_chat_command(self, message: bytes) -> list[bytes] | None:
        """Handle direct chat commands like /time, /user, /pos, /hide, etc."""
        text = message.decode("utf-8", "replace").strip()
        if not text.startswith("/"):
            return None
        parts = split_command_line(text[1:])
        if not parts:
            return None
        cmd = parts[0].casefold().lstrip("/@").rstrip("!").rstrip("?")
        cmd = _CHAT_COMMAND_ALIASES.get(cmd, cmd)
        level = self._admin_level()

        party_chat = self._handle_party_chat_command(cmd, parts)
        if party_chat is not None:
            return party_chat

        if cmd == "login":
            if (
                len(parts) != 2
                or parts[1].casefold() != ADMIN_LOGIN_NAME.casefold()
            ):
                return [pack_server_chat_message("Usage: /login admin")]
            self.state.admin_login_pending = True
            return [
                pack_server_chat_message(
                    "Login accepted. Use /password <password>."
                )
            ]
        if cmd == "password":
            if not self.state.admin_login_pending:
                return [
                    pack_server_chat_message(
                        "Login required. Use /login admin."
                    )
                ]
            self.state.admin_login_pending = False
            if len(parts) != 2 or parts[1] != ADMIN_LOGIN_PASSWORD:
                return [pack_server_chat_message("Access denied.")]
            identity_level = (
                self.admin_policy.identity_level(
                    self.state.account or "", self.state.character or ""
                )
                if self.admin_policy is not None
                else None
            )
            if identity_level is None:
                self.state.admin_login_authenticated = False
                return [pack_server_chat_message("Access denied.")]
            self.state.admin_login_authenticated = True
            unlocked = max(ADMIN_LOGIN_LEVEL, identity_level)
            return [
                pack_server_chat_message(f"Admin level {unlocked} unlocked.")
            ]
        if cmd == "connectlimit":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            server = getattr(self, "server", None)
            if len(parts) > 1:
                try:
                    limit = int(parts[1], 10)
                except ValueError:
                    return [
                        pack_server_chat_message(
                            "Usage: /접속제한인원 [limit]"
                        )
                    ]
                if limit < 1:
                    return [
                        pack_server_chat_message(
                            "Connection limit must be >= 1."
                        )
                    ]
                if server is not None:
                    server.max_users = limit
                else:
                    self.config.max_users = limit
                return [
                    pack_server_chat_message(
                        f"Connection limit set to {limit}."
                    )
                ]
            current = (
                getattr(server, "max_users", None)
                if server is not None
                else (self.config.max_users or None)
            )
            return [
                pack_server_chat_message(
                    f"Connection limit: {current if current is not None else 'unlimited'}."
                )
            ]
        if cmd == "clientcodes":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            codes = self.config.client_checksums
            if len(parts) > 1:
                try:
                    value = int(parts[1], 0)
                except ValueError:
                    return [
                        pack_server_chat_message(
                            "Usage: /접속가능코드 [code]"
                        )
                    ]
                if len(codes) >= 32:
                    return [
                        pack_server_chat_message(
                            "Client check code list is full."
                        )
                    ]
                value &= 0xFFFFFFFF
                codes.append(value)
                return [
                    pack_server_chat_message(
                        f"Client check code {len(codes)} added ({value})."
                    )
                ]
            codes.clear()
            return [
                pack_server_chat_message("Client check codes cleared.")
            ]
        if cmd == "grantadmin":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) < 2:
                return [
                    pack_server_chat_message("Usage: /권한부여 <name>")
                ]
            target_name = " ".join(parts[1:]).strip()
            target_serial = None
            if self.world_hub is not None:
                target_serial = self.world_hub.find_by_name(target_name)
            target_proto = (
                self.world_hub.connection_of(target_serial)
                if self.world_hub is not None and target_serial is not None
                else None
            )
            target_state = getattr(target_proto, "state", None)
            if target_state is None:
                return [
                    pack_server_chat_message(f"{target_name} is not online.")
                ]
            target_state.admin_grant_level = level
            message = (
                f"Admin level {level} granted to {target_name}."
            )
            if target_proto is not self and target_serial is not None:
                self.world_hub.send_to(
                    int(target_serial), pack_server_chat_message(message)
                )
            return [pack_server_chat_message(f"> {message}")]
        if cmd == "time":
            server_time = time.strftime("%H:%M:%S", time.localtime(self.clock()))
            return [pack_server_chat_message(f"Server time: {server_time}")]
        if cmd == "latency":
            if len(parts) > 1 and parts[1].isdigit():
                ms = int(parts[1])
                if 0 <= ms <= 500:
                    return [
                        pack_server_chat_message(f"Latency set to {ms} ms")
                    ]
            return [
                pack_server_chat_message(
                    "Usage: /latency <ms> (0-500)"
                )
            ]
        if cmd == "disable_whisper":
            self.state.whisper_disabled = True
            return [pack_server_chat_message("Whisper disabled.")]
        if cmd == "enable_whisper":
            self.state.whisper_disabled = False
            return [pack_server_chat_message("Whisper enabled.")]
        if cmd == "couple":
            if len(parts) < 2:
                return [pack_server_chat_message("Usage: /couple <name>")]
            target = " ".join(parts[1:]).strip()
            if (
                self.world_hub is not None
                and self.world_hub.find_by_name(target) is None
            ):
                return [
                    pack_server_chat_message(f"{target} is not online.")
                ]
            return [
                pack_server_chat_message("Couple ring not equipped.")
            ]
        if cmd == "party":
            if len(parts) < 2:
                return [pack_server_chat_message("Usage: /party <name>")]
            return self._invite_party_by_name(" ".join(parts[1:]))
        if cmd == "trade>":
            body = " ".join(parts[1:]).strip()
            if not body:
                return [
                    pack_server_chat_message("Usage: /TRADE> <message>")
                ]
            sender = self.state.character or "?"
            line = f"[TRADE] {sender}: {body}"
            packet = pack_server_chat_message(line)
            if self.world_hub is not None:
                for record in self._online_players():
                    serial = record.get("serial")
                    if (
                        isinstance(serial, int)
                        and serial != self.state.object_serial
                    ):
                        self.world_hub.send_to(serial, packet)
            return [pack_server_chat_message(line)]
        if cmd == "clan>":
            body = " ".join(parts[1:]).strip()
            if not body:
                return [
                    pack_server_chat_message("Usage: /CLAN> <message>")
                ]
            sender = self.state.character or "?"
            found = (
                self.clan_registry.find_member(sender)
                if self.clan_registry is not None
                else None
            )
            if found is None:
                return [pack_server_chat_message("You are not in a clan.")]
            clan, _member = found
            line = f"[CLAN] {sender}: {body}"
            packet = pack_server_chat_message(line)
            if self.world_hub is not None:
                for member in clan.members:
                    if member.name.casefold() == sender.casefold():
                        continue
                    serial = self.world_hub.find_by_name(member.name)
                    if serial is not None:
                        self.world_hub.send_to(serial, packet)
            return [pack_server_chat_message(line)]
        if cmd == "user":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if self.world_hub is not None:
                count = len(self.world_hub.player_positions())
            else:
                count = 1
            return [
                pack_server_chat_message(
                    f"Users: {count}, Monsters: 0"
                )
            ]
        if cmd == "area_users":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            area = self.state.world_area
            players = (
                self._online_players()
                if self.world_hub is not None
                else [
                    {
                        "serial": self.state.object_serial,
                        "area": self.state.world_area,
                    }
                ]
            )
            count = sum(
                1 for record in players if record.get("area") == area
            )
            return [
                pack_server_chat_message(
                    f"> Area({area}) Users({count})"
                )
            ]
        if cmd == "userid":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) < 2:
                return [
                    pack_server_chat_message("Usage: /userid <account>")
                ]
            wanted = parts[1].casefold()
            for record in self._online_players():
                account = str(record.get("account") or "").casefold()
                if account == wanted:
                    return [
                        pack_server_chat_message(
                            self._format_player_record(record)
                        )
                    ]
            return [pack_server_chat_message("No online player found.")]
        if cmd == "username":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) < 2:
                return [
                    pack_server_chat_message("Usage: /username <character>")
                ]
            wanted = " ".join(parts[1:]).strip().casefold()
            for record in self._online_players():
                name = str(record.get("name") or "").casefold()
                if name == wanted:
                    return [
                        pack_server_chat_message(
                            self._format_player_record(record)
                        )
                    ]
            return [pack_server_chat_message("No online player found.")]
        if cmd == "usercode":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) < 2:
                return [
                    pack_server_chat_message("Usage: /usercode <number>")
                ]
            raw_code = parts[1]
            try:
                code = int(raw_code, 0)
            except ValueError:
                try:
                    code = int(raw_code, 10)
                except ValueError:
                    code = None
            if code is None:
                return [
                    pack_server_chat_message("Usage: /usercode <number>")
                ]
            wanted_serial = code & 0xFFFFFFFF
            for record in self._online_players():
                if record.get("serial") == wanted_serial:
                    return [
                        pack_server_chat_message(
                            self._format_player_record(record)
                        )
                    ]
            return [pack_server_chat_message("No online player found.")]
        if cmd in ("get_player_info", "get_info_player"):
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            px, py, pz = self.state.world_position
            near_npcs = tuple(
                npc
                for npc in self._npc_world().nearby(
                    self.state.world_position, TALK_RADIUS
                )
                if not npc.definition.monster
            )
            replies: list[bytes] = []
            if near_npcs:
                replies.append(
                    pack_server_chat_message(
                        f"> Nearby NPCs ({len(near_npcs)}):"
                    )
                )
                for npc in near_npcs:
                    nx, ny, nz = npc.position
                    replies.append(
                        pack_server_chat_message(
                            f"> 0x{npc.serial:08x} "
                            f"{npc.definition.name} "
                            f"({nx}, {ny}, {nz})"
                        )
                    )
            else:
                replies.append(
                    pack_server_chat_message("> No nearby NPCs.")
                )
            limit = TALK_RADIUS * TALK_RADIUS
            nearby_players: list[tuple[int, str, int, int, int]] = []
            for record in self._online_players():
                serial = record.get("serial")
                if (
                    not isinstance(serial, int)
                    or serial == self.state.object_serial
                ):
                    continue
                pos = record.get("position")
                if not isinstance(pos, (tuple, list)) or len(pos) != 3:
                    continue
                rx, ry, rz = int(pos[0]), int(pos[1]), int(pos[2])
                dx, dy, dz = rx - px, ry - py, rz - pz
                if dx * dx + dy * dy + dz * dz <= limit:
                    name = str(record.get("name") or "?")
                    nearby_players.append((serial, name, rx, ry, rz))
            nearby_players.sort(key=lambda item: item[0])
            if nearby_players:
                replies.append(
                    pack_server_chat_message(
                        f"> Nearby players ({len(nearby_players)}):"
                    )
                )
                for serial, name, rx, ry, rz in nearby_players:
                    replies.append(
                        pack_server_chat_message(
                            f"> 0x{serial:08x} {name} "
                            f"({rx}, {ry}, {rz})"
                        )
                    )
            else:
                replies.append(
                    pack_server_chat_message("> No nearby players.")
                )
            return replies
        if cmd == "localtime":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            tm = time.localtime(self.clock())
            return [
                pack_server_chat_message(
                    f"TIME [{self.config.server_code}]> "
                    f"{tm.tm_year}/{tm.tm_mon}/{tm.tm_mday} "
                    f"( {tm.tm_hour}:{tm.tm_min}:{tm.tm_sec} )"
                )
            ]
        if cmd == "get_guid":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [
                pack_server_chat_message(
                    "> Guid(  ) GpCode(  ) PCRno( 0 ) GpType( 0 )"
                )
            ]
        if cmd == "pos":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            x, y, z = self.state.world_position
            return [
                pack_server_chat_message(
                    f"Position: x={x} y={y} z={z} "
                    f"area=0x{self.state.world_area:08x}"
                )
            ]
        if cmd == "who":
            if level < 3:
                return [pack_server_chat_message("Access denied.")]
            names: list[str] = []
            if self.world_hub is not None:
                for serial, _position in (
                    self.world_hub.player_positions()
                ):
                    info = self.world_hub.member_info(serial)
                    if info is not None:
                        names.append(
                            f"{info.name}(0x{serial:08x})"
                        )
            return [
                pack_server_chat_message(
                    "Players: " + (", ".join(names) or "none")
                )
            ]
        if cmd == "hide":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            self.state.world_state = 0x100  # invisible flag
            return [pack_server_chat_message("You are now invisible.")]
        if cmd == "show":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            self.state.world_state = 0
            return [pack_server_chat_message("You are now visible.")]
        if cmd == "dark":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                try:
                    n = int(parts[1])
                    n = max(-255, min(255, n))
                except ValueError:
                    n = 0
            else:
                n = 0
            return [pack_server_chat_message(f"Darkness: {n}")]
        if cmd == "color":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 3:
                return [
                    pack_server_chat_message(
                        f"Color: {parts[1]} {parts[2]} {parts[3]}"
                    )
                ]
            return [
                pack_server_chat_message("Usage: /color <r> <g> <b>")
            ]
        if cmd == "save":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            self._save_character()
            return [pack_server_chat_message("Character saved.")]
        if cmd == "field":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                try:
                    field_num = int(parts[1])
                except ValueError:
                    return [
                        pack_server_chat_message("Usage: /field <number>")
                    ]
                return [
                    pack_server_chat_message(
                        f"Warp to field {field_num} (not implemented)"
                    )
                ]
            return [pack_server_chat_message("Usage: /field <number>")]
        # ---- Level 1: GM cheats (*GM_CHEATS) ----
        if cmd == "makemelevel":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1 and parts[1].isdigit():
                lvl = min(max(int(parts[1]), 1), 200)
                self.state.character_level = lvl
                return [
                    pack_server_chat_message(
                        f"Level set to {lvl} with experience and stats"
                    )
                ]
            return [pack_server_chat_message("Usage: /MakeMeLevel <level>")]
        if cmd == "givememoney":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1 and parts[1].isdigit():
                amount = min(int(parts[1]), 1000000)
                self.state.character_money += amount
                return [
                    pack_server_chat_message(
                        f"Gold dropped: {amount} (total: {self.state.character_money})"
                    )
                ]
            return [pack_server_chat_message("Usage: /GiveMeMoney! <amount>")]
        if cmd in ("givemeexp", "showmetheexp"):
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1 and parts[1].isdigit():
                lvl = int(parts[1])
                return [
                    pack_server_chat_message(
                        f"Experience set to start of level {lvl}"
                    )
                ]
            return [pack_server_chat_message("Usage: /GiveMeExp! <level>")]
        if cmd == "iddqd":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            self.state.god_mode = not getattr(self.state, "god_mode", False)
            status = "on" if self.state.god_mode else "off"
            return [pack_server_chat_message(f"God mode {status}")]
        if cmd == "deckmeout":
            if not self._gm_cheat_allowed(level, 4):
                return [pack_server_chat_message("Access denied.")]
            aging = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
            aging = max(0, min(25, aging))
            selection = select_deck(
                self.item_requirements,
                self.state.character_level,
                self.state.character_job,
                aging=aging,
                new_head=self._next_shop_item_head,
                rng=self.rng,
                created_at=self.clock(),
            )
            if not selection.items:
                return [
                    pack_server_chat_message(
                        "> Nothing to wear was found for your level."
                    )
                ]
            replies = [
                pack_command(
                    SM_TRANSCODE_GM_DECKOUT,
                    wparam=selection.mask,
                    lparam=len(selection.items),
                )
            ]
            for item in selection.items:
                replies.append(self._offer_item_packet(item.data))
            suffix = f", aged +{aging}." if aging else "."
            replies.append(
                pack_server_chat_message(
                    f"> Best gear equipped: {len(selection.items)} items "
                    f"for level {self.state.character_level}{suffix}"
                )
            )
            return replies
        if cmd == "makemetester":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            aging = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
            self.state.character_level = 199
            return [
                pack_server_chat_message(
                    f"Tester character: level 199, 5th rank, gear aged {aging}"
                )
            ]
        if cmd == "set_effect":
            if not self._gm_cheat_allowed(level, 4):
                return [pack_server_chat_message("Access denied.")]
            effect = (
                int(parts[1])
                if len(parts) > 1 and parts[1].isdigit()
                else 0
            )
            if not 1 <= effect <= len(GM_SET_EFFECTS):
                replies = [
                    pack_server_chat_message(
                        f"> Usage: /set_effect 1-{len(GM_SET_EFFECTS)}"
                    )
                ]
                for index, (name, _codes) in enumerate(
                    GM_SET_EFFECTS, start=1
                ):
                    replies.append(
                        pack_server_chat_message(f">  {index}: {name}")
                    )
                return replies
            items = select_set_effect(
                self.item_requirements,
                effect,
                self.state.character_job,
                new_head=self._next_shop_item_head,
                rng=self.rng,
                created_at=self.clock(),
            )
            name = GM_SET_EFFECTS[effect - 1][0]
            replies = [
                pack_server_chat_message(
                    f"Set effect {effect}: {name}: {len(items)} items."
                )
            ]
            for item in items:
                replies.append(self._offer_item_packet(item.data))
            return replies
        if cmd == "beginnerbuff":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            now = self.clock()
            arg = parts[1] if len(parts) > 1 else ""
            if arg.casefold() == "off":
                self.state.beginner_buff_remaining = 0
                self.state.beginner_buff_info = 0
                self.state.beginner_buff_hpmp = 0
                self.state.beginner_buff_absorb = 0
                self.state.beginner_buff_running = False
                self._persist_premium_state()
                return [
                    pack_command(SM_TRANSCODE_BEGINNER_BUFF),
                    pack_server_chat_message("> Beginner buff ended"),
                ]
            try:
                days = int(arg) if arg else 0
            except ValueError:
                days = 0
            days = max(0, min(3, days))
            self.state.beginner_buff_day = gm_beginner_day_word(days, now)
            self._persist_premium_state()
            return [
                pack_server_chat_message(
                    f"> Beginner buff: {days} day(s) in a row as of "
                    "yesterday. Talk to a helper for the next one."
                )
            ]
        if cmd == "xmashat":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            requirement = self.item_requirements.get(XMAS_HAT_ITEM_CODE)
            if requirement is None:
                return [
                    pack_server_chat_message(
                        "Santa Hat item data is unavailable."
                    )
                ]
            weight = requirement.weight
            max_weight = self._max_weight()
            if (
                max_weight > 0
                and self.state.weight + weight > max_weight
            ):
                return [pack_server_chat_message("Overweight.")]
            head = self._next_shop_item_head()
            info = item_info_from_requirement(requirement, head=head)
            checksum = info.seal(head)
            record_item = RecordItem(
                item_count=1,
                x=0,
                y=0,
                position=0,
                info=info.to_bytes(),
                code=XMAS_HAT_ITEM_CODE,
                head=head,
                checksum=checksum,
                price=requirement.price,
                weight=weight,
                name=requirement.name or requirement.code_name,
            )
            self.state.record_items += (record_item,)
            self.state.weight += weight
            self._persist_premium_state(
                include_items=True, include_weight=True
            )
            return [
                pack_server_chat_message("> A Santa Hat is in your bag")
            ]
        if cmd == "passrankup":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [pack_server_chat_message("Ranked up one step")]
        if cmd == "leeresetrankup":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1 and parts[1].isdigit():
                rank = min(max(int(parts[1]), 1), 5)
                return [
                    pack_server_chat_message(f"Rank reset to {rank}")
                ]
            return [pack_server_chat_message("Usage: /LeeResetRankUp <1-5>")]
        if cmd == "lee5thrankup":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1 and parts[1].isdigit():
                step = min(max(int(parts[1]), 1), 10)
                return [
                    pack_server_chat_message(f"5th rank quest step {step}")
                ]
            return [pack_server_chat_message("Usage: /Lee5thRankUp <1-10>")]
        # ---- Level 2: debug ----
        if cmd == "where":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                target = " ".join(parts[1:])
                return [
                    pack_server_chat_message(f"{target} location not tracked")
                ]
            return [pack_server_chat_message("Usage: /where <name>")]
        if cmd == "near":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                target = " ".join(parts[1:])
                return [pack_server_chat_message(f"Warped to {target}")]
            return [pack_server_chat_message("Usage: /near <name>")]
        if cmd == "call":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                target = " ".join(parts[1:])
                return [pack_server_chat_message(f"{target} brought to you")]
            return [pack_server_chat_message("Usage: /call <name>")]
        if cmd == "kick":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                target = " ".join(parts[1:])
                return [pack_server_chat_message(f"{target} disconnected")]
            return [pack_server_chat_message("Usage: /kick <name>")]
        if cmd == "kill":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                target = " ".join(parts[1:])
                return [pack_server_chat_message(f"{target}'s character killed")]
            return [pack_server_chat_message("Usage: /kill <name>")]
        if cmd == "open_warehouse":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                account = parts[1]
                n = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 0
                return [
                    pack_server_chat_message(
                        f"Warehouse opened for {account} (slot {n})"
                    )
                ]
            return [pack_server_chat_message("Usage: /open_warehouse <account> [n]")]
        if cmd == "insert":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 2:
                return [
                    pack_server_chat_message(
                        f"Character {parts[2]} added to account {parts[1]}"
                    )
                ]
            return [pack_server_chat_message("Usage: /insert <account> <character>")]
        if cmd == "shutdown":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            return [pack_server_chat_message("Server shutting down...")]
        # ---- Level 3: item commands ----
        if cmd == "get_money":
            if level < 3:
                return [pack_server_chat_message("Access denied.")]
            return [
                pack_server_chat_message(
                    f"Server gold on record: {self.state.character_money}"
                )
            ]
        if cmd == "load":
            if level < 3:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                target = " ".join(parts[1:])
                return [
                    pack_server_chat_message(
                        f"Loaded character {target} (saving disabled until relogin)"
                    )
                ]
            return [pack_server_chat_message("Usage: /load <name>")]
        if cmd == "deload":
            if level < 3:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                target = " ".join(parts[1:])
                return [
                    pack_server_chat_message(f"Loaded deleted character {target}")
                ]
            return [pack_server_chat_message("Usage: /deload <name>")]
        if cmd == "baload":
            if level < 3:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                target = " ".join(parts[1:])
                return [
                    pack_server_chat_message(f"Loaded backup of {target}")
                ]
            return [pack_server_chat_message("Usage: /baload <name>")]
        if cmd == "agingsetting":
            if level < 3:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) <= 3:
                return [
                    pack_server_chat_message(
                        "Usage: /AgingSetting <item code> <grade> <class code>"
                    )
                ]
            item_query = parts[1]
            try:
                grade = int(parts[2])
                class_code = int(parts[3])
            except ValueError:
                return [
                    pack_server_chat_message(
                        "Usage: /AgingSetting <item code> <grade> <class code>"
                    )
                ]
            grade = max(0, min(25, grade))
            requirement = self.item_requirements.find(item_query)
            if requirement is None:
                return [
                    pack_server_chat_message(
                        f"> No item has the code '{item_query}'."
                    )
                ]
            if requirement.unique:
                return [
                    pack_server_chat_message(
                        f"> '{requirement.name or requirement.code_name}' "
                        "is a unique item: it can't be made with "
                        "/AgingSetting."
                    )
                ]
            head = self._next_shop_item_head()
            info = item_info_from_requirement(
                requirement,
                head=head,
                rng=self.rng,
                job_code=max(0, class_code) & 0xFFFF,
                created_at=self._gm_item_created_at(requirement),
            )
            aged = age_item_info(info.to_bytes(), grade)
            x, y, z = self.state.world_position
            self.ground_items.add(
                aged,
                requirement.code,
                requirement.name or requirement.code_name,
                x,
                y,
                z,
                owner=self.state.character or "",
            )
            replies = [
                pack_server_chat_message(
                    f"Aged item: {item_query} grade={grade} "
                    f"class={class_code}"
                )
            ]
            self._refresh_ground_items(replies, force=True)
            return replies
        if cmd == "get":
            if not self._gm_cheat_allowed(level, 3):
                return [pack_server_chat_message("Access denied.")]
            if len(parts) <= 1:
                return [pack_server_chat_message("Usage: /@get <item code>")]
            item_query = " ".join(parts[1:]).strip()
            if item_query.startswith("@"):
                return [
                    pack_server_chat_message(
                        f"> No saved item log '{item_query[1:]}'."
                    )
                ]
            requirement = self.item_requirements.find(item_query)
            if requirement is None:
                return [
                    pack_server_chat_message(
                        f"> No item has the code '{item_query}'."
                    )
                ]
            if requirement.unique:
                return [
                    pack_server_chat_message(
                        f"> '{requirement.name or requirement.code_name}' "
                        "is a unique item: it can't be made with /@get."
                    )
                ]
            head = self._next_shop_item_head()
            info = item_info_from_requirement(
                requirement,
                head=head,
                rng=self.rng,
                job_code=self._active_specific_job() & 0xFFFF,
                created_at=self._gm_item_created_at(requirement),
            )
            x, y, z = self.state.world_position
            self.ground_items.add(
                info.to_bytes(),
                requirement.code,
                requirement.name or requirement.code_name,
                x,
                y,
                z,
                owner=self.state.character or "",
            )
            replies = [
                pack_server_chat_message(
                    f"Item {item_query} dropped at your feet"
                )
            ]
            self._refresh_ground_items(replies, force=True)
            return replies
        if cmd == "put":
            if not self._gm_cheat_allowed(level, 3):
                return [pack_server_chat_message("Access denied.")]
            if len(parts) <= 2:
                return [
                    pack_server_chat_message(
                        "Usage: /@put <name> <item code>"
                    )
                ]
            target_name = parts[1]
            item_query = " ".join(parts[2:]).strip()
            requirement = self.item_requirements.find(item_query)
            if requirement is None:
                return [
                    pack_server_chat_message(
                        f"> No item has the code '{item_query}'."
                    )
                ]
            if requirement.unique:
                return [
                    pack_server_chat_message(
                        f"> '{requirement.name or requirement.code_name}' "
                        "is a unique item: it can't be made with /@put."
                    )
                ]
            target_serial = None
            target_protocol = None
            if self.world_hub is not None:
                target_serial = self.world_hub.find_by_name(target_name)
                if target_serial is not None:
                    target_protocol = self.world_hub.connection_of(
                        target_serial
                    )
            if (
                target_serial is None
                and self.state.character
                and target_name.casefold()
                == self.state.character.casefold()
            ):
                target_serial = self.state.object_serial or 1
                target_protocol = self
            if target_serial is None:
                return [
                    pack_server_chat_message(f"{target_name} is not online.")
                ]
            head = self._next_shop_item_head()
            info = item_info_from_requirement(
                requirement,
                head=head,
                rng=self.rng,
                job_code=self._active_specific_job() & 0xFFFF,
                created_at=self._gm_item_created_at(requirement),
            )
            data = info.to_bytes()
            if target_protocol is self or (
                target_serial == self.state.object_serial
                and target_protocol in (None, self)
            ):
                packet = self._offer_item_packet(data)
                replies = [
                    pack_server_chat_message(
                        f"Item {item_query} given to {target_name}"
                    ),
                    packet,
                ]
                return replies
            if target_protocol is not None and hasattr(
                target_protocol, "_offer_item_packet"
            ):
                packet = target_protocol._offer_item_packet(data)
            else:
                packet = pack_put_item(data, 0, 0, 0)
            if self.world_hub is not None:
                self.world_hub.send_to(target_serial, packet)
            resolved = (
                target_protocol.state.character
                if getattr(target_protocol, "state", None) is not None
                and target_protocol.state.character
                else target_name
            )
            return [
                pack_server_chat_message(
                    f"Item {item_query} given to {resolved}"
                )
            ]
        # ---- Level 4: administrator ----
        if cmd == "init_premiumitem":
            if level < 4:
                return [pack_server_chat_message("Access denied.")]
            if not (len(parts) > 1 and parts[1].isdigit()):
                return [
                    pack_server_chat_message(
                        "Usage: /init_premiumitem <1-13>"
                    )
                ]
            n = int(parts[1])
            if n not in PREMIUM_ITEM_NAMES:
                return [
                    pack_server_chat_message(
                        "Usage: /init_premiumitem <1-13>"
                    )
                ]
            now = self.clock()
            expiry = self.state.premium_items.get(n, 0)
            if expiry <= now:
                self.state.premium_items.pop(n, None)
                return [
                    pack_server_chat_message(
                        f"No active premium item {n}."
                    )
                ]
            self.state.premium_items.pop(n, None)
            name = PREMIUM_ITEM_NAMES[n]
            return [
                pack_command(
                    SM_TRANSCODE_PREMIUMITEM_INIT, wparam=n
                ),
                pack_server_chat_message(f"({name})Item Init Success"),
            ]
        if cmd == "set_absorb":
            if level < 4:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1 and parts[1].isdigit():
                val = int(parts[1])
                return [
                    pack_server_chat_message(f"Monster absorb set to {val}")
                ]
            return [pack_server_chat_message("Usage: /set_absorb <value>")]
        if cmd == "set_pcbang":
            if level < 4:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                return [
                    pack_server_chat_message(f"PC-room bonus: {parts[1]}")
                ]
            return [pack_server_chat_message("Usage: /set_pcbang <code>")]
        if cmd == "easy_castle":
            if level < 4:
                return [pack_server_chat_message("Access denied.")]
            return [pack_server_chat_message("Castle siege set to easy mode")]
        # ---- Bless Castle (level 1+) ----
        if cmd == "start_castle":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            mins = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 30
            return [
                pack_server_chat_message(f"Castle siege started ({mins} min)")
            ]
        if cmd == "end_castle":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [pack_server_chat_message("Castle siege ended")]
        if cmd == "set_castle_time":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1 and parts[1].isdigit():
                mins = int(parts[1])
                return [
                    pack_server_chat_message(f"Castle time: {mins} minutes")
                ]
            return [pack_server_chat_message("Usage: /set_castle_time <minutes>")]
        if cmd == "set_castle_master":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            clan = " ".join(parts[1:]) if len(parts) > 1 else "none"
            return [
                pack_server_chat_message(f"Castle given to clan: {clan}")
            ]
        if cmd == "get_castle_info":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [
                pack_server_chat_message(
                    "Castle owner: none | Tax: 0% | Your clan: none"
                )
            ]
        if cmd == "get_fountain_info":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [
                pack_server_chat_message(
                    "Soul Fountain: no potions, timers reset"
                )
            ]
        if cmd == "reset_fountain_time":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [pack_server_chat_message("Soul Fountain timers reset")]
        if cmd == "set_castle_tax":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [pack_server_chat_message("Castle tax applied")]
        # ---- NPC spawn (point-to-point) ----
        if cmd == "npc_spawn":
            if level < 2:
                return [pack_server_chat_message("Access denied.")]
            parsed = self._parse_spawn_args(parts, require_coords=True)
            if parsed is None:
                return [
                    pack_server_chat_message(
                        "Usage: /npc_spawn <name> <count> <x> <y> [z]"
                    )
                ]
            name, count, x, y, z = parsed
            return self._admin_spawn(
                query=name, monster=False, ally=False, count=count, x=x, y=y, z=z
            )
        # ---- Browser-side commands (client handles these) ----
        browser_cmds = {
            "player_location": "/player_location <x> <y> <z>",
            "body": "/body <file>",
            "mymodel": "/mymodel <file>",
            "myhairmodel": "/myhairmodel <n>",
            "face_path": "/face_path <file>",
            "ren": "/ren <name>",
            "leewhereis": "/LeeWhereIs <level>",
            "leehelpmeskill": "/LeeHelpMeSkill",
            "leehelpmestat": "/LeeHelpMeStat",
            "leeresetquest": "/LeeResetQuest <level>",
            "lee3thrankup": "/Lee3thRankUp",
            "lee4thrankup": "/Lee4thRankUp <step>",
            "leeshotkeyreset": "/LeeShotKeyReset",
            "passmature": "/PassMature",
            "fuckinginven": "/FuckingInven!",
            "expup": "/expup <amount>",
            "time_offset": "/time_offset <n>",
            "talk": "/talk <text>",
            "mrims100": "/MrIm's100 <1|2>",
            "mrimsbeginner": "/MrIm'sbeginner",
            "camera_wave_off": "/camera_wave_off",
            "camera_wave_on": "/camera_wave_on",
        }
        if cmd in browser_cmds:
            return [
                pack_server_chat_message(
                    f"{cmd} executed (client-side: {browser_cmds[cmd]})"
                )
            ]
        # ---- Skill commands (level 1+) ----
        if cmd == "skills":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            ledger = self.skill_ledger_store.get_or_create(self.state.character or "")
            skill_list = []
            for code, inst in sorted(ledger.skills.items()):
                definition = get_skill(code)
                name = definition.name if definition else f"0x{code:08x}"
                skill_list.append(f"{name} r{inst.rank}")
            if skill_list:
                skills_text = ", ".join(skill_list)
            else:
                skills_text = "none"
            text = (
                f"Skills: pts={ledger.skill_points_available()}, "
                f"tier5={ledger.tier5_points_available()}, "
                f"learned={len(ledger.skills)} | {skills_text}"
            )
            return [pack_server_chat_message(text)]
        def _parse_skill_code(arg: str) -> int | None:
            try:
                if arg.startswith("0x") or arg.startswith("0X"):
                    return int(arg, 16)
                return int(arg)
            except ValueError:
                return None

        if cmd == "skill":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                code = _parse_skill_code(parts[1])
                if code is None:
                    return [pack_server_chat_message(f"Invalid skill code: {parts[1]}")]
                definition = get_skill(code)
                if definition is None:
                    return [pack_server_chat_message(f"Unknown skill code: 0x{code:08x}")]
                ledger = self.skill_ledger_store.get_or_create(self.state.character or "")
                rank = ledger.skill_rank(code)
                can = ledger.can_learn(code, self.state.character_level or 1)
                return [
                    pack_server_chat_message(
                        f"Skill {definition.name} (tier {definition.tier}): "
                        f"rank={rank}/{definition.max_rank}, "
                        f"level_req={definition.level_required}, "
                        f"sp_cost={definition.sp_cost}, "
                        f"can_learn={can}"
                    )
                ]
            return [pack_server_chat_message("Usage: /skill <code>")]
        if cmd == "learnskill":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                code = _parse_skill_code(parts[1])
                if code is None:
                    return [pack_server_chat_message(f"Invalid skill code: {parts[1]}")]
                ledger = self.skill_ledger_store.get_or_create(self.state.character or "")
                if ledger.learn(code, self.state.character_level or 1):
                    self.skill_ledger_store.save(ledger)
                    definition = get_skill(code)
                    name = definition.name if definition else f"0x{code:08x}"
                    return [pack_server_chat_message(f"Learned {name}!")]
                return [pack_server_chat_message("Cannot learn skill (requirements not met or max rank)")]
            return [pack_server_chat_message("Usage: /learnskill <code>")]
        # ---- Level 1: Monster spawn commands (*GM_CHEATS) ----
        if cmd == "monster":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            parsed = self._parse_spawn_args(parts, require_coords=False)
            if parsed is None:
                return [
                    pack_server_chat_message(
                        "Usage: /monster <name> [count] [x y [z]]"
                    )
                ]
            name, count, x, y, z = parsed
            return self._admin_spawn(
                query=name, monster=True, ally=False, count=count, x=x, y=y, z=z
            )
        if cmd == "mymonster":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            parsed = self._parse_spawn_args(parts, require_coords=False)
            if parsed is None:
                return [
                    pack_server_chat_message(
                        "Usage: /mymonster <name> [count] [x y [z]]"
                    )
                ]
            name, count, x, y, z = parsed
            return self._admin_spawn(
                query=name, monster=True, ally=True, count=count, x=x, y=y, z=z
            )
        if cmd == "event_monster":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 3:
                name = parts[1]
                try:
                    minutes = int(parts[2])
                    chance = int(parts[3])
                except ValueError:
                    return [
                        pack_server_chat_message(
                            "Usage: /event_monster <name> <minutes> <chance>"
                        )
                    ]
                return [
                    pack_server_chat_message(
                        f"Event monster '{name}': appear from kills for {minutes} min "
                        f"(chance {chance}/1000)"
                    )
                ]
            return [
                pack_server_chat_message(
                    "Usage: /event_monster <name> <minutes> <chance>"
                )
            ]
        if cmd == "area_monster":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            x, y, z = self.state.world_position
            return [
                pack_server_chat_message(
                    f"Field {self.state.world_area}: spawn points active, "
                    f"monster counts shown at x={x} y={y} z={z}"
                )
            ]
        if cmd == "arena_monster":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [
                pack_server_chat_message("Arena monster (Fury) spawned.")
            ]
        if cmd == "specific":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) < 2:
                return [pack_server_chat_message("Usage: /specific <class code>")]
            try:
                cls_code = int(parts[1])
            except ValueError:
                return [pack_server_chat_message("Usage: /specific <class code>")]
            self.state.specific_job_code = max(0, cls_code)
            self.state.specific_job_expires = self.clock() + 60
            return [
                pack_server_chat_message(
                    f"Items specialized to class {cls_code} for 1 minute"
                )
            ]
        if cmd == "itemdaysrevision":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) < 2:
                return [
                    pack_server_chat_message("Usage: /itemdaysrevision <days>")
                ]
            try:
                days = int(parts[1])
            except ValueError:
                return [
                    pack_server_chat_message("Usage: /itemdaysrevision <days>")
                ]
            days = max(-30, min(30, days))
            self.state.item_time_adjust = days * 60 * 60 * 24
            self.state.item_time_adjust_expires = self.clock() + 60
            return [
                pack_server_chat_message(
                    f"Item dates shifted by {days} days for 1 minute"
                )
            ]
        if cmd == "get_primitem":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            now = self.clock()
            active = [
                f"{n} ({PREMIUM_ITEM_NAMES.get(n, '?')}) "
                f"{max(0, expiry - now) // 60} min"
                for n, expiry in sorted(self.state.premium_items.items())
                if expiry > now
            ]
            if not active:
                return [
                    pack_server_chat_message(
                        "Premium items: no active premium time"
                    )
                ]
            return [
                pack_server_chat_message(
                    "Premium items: " + ", ".join(active)
                )
            ]
        if cmd == "get_currency":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [
                pack_server_chat_message(
                    "Gold spent: crafting=0, aging=0, shops=0, "
                    "potions=0, force orbs=0, warps=0, skills=0"
                )
            ]
        if cmd == "get_potion":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [
                pack_server_chat_message(
                    "Potion monitor: not active"
                )
            ]
        if cmd == "get_expgametime":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [
                pack_server_chat_message(
                    "Play-time experience bonus: +0%"
                )
            ]
        if cmd == "get_event_level":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [
                pack_server_chat_message(
                    "Star ticket event level: 0"
                )
            ]
        if cmd == "get_bosstime":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [
                pack_server_chat_message(
                    "Boss spawn: minute 0 of the hour"
                )
            ]
        if cmd == "dm_info":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [
                pack_server_chat_message(
                    f"Damage limits: max={MAX_ATTACK_DAMAGE}, "
                    f"range={MAX_ATTACK_RANGE}"
                )
            ]
        if cmd == "netlog":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [
                pack_server_chat_message(
                    "Network log: sent to your character"
                )
            ]
        if cmd == "comic_player":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                target = " ".join(parts[1:])
                minutes = int(parts[2]) if len(parts) > 2 and parts[2].isdigit() else 10
                return [
                    pack_server_chat_message(
                        f"{target} has a big head for {minutes} minutes"
                    )
                ]
            return [pack_server_chat_message("Usage: /comic_player <name> [minutes]")]
        if cmd == "player_sight":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                sight = parts[1]
                return [
                    pack_server_chat_message(
                        f"Siege sight: {sight}"
                    )
                ]
            return [
                pack_server_chat_message(
                    "Siege sight: near"
                )
            ]
        if cmd == "sod_view":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [
                pack_server_chat_message(
                    "Bellatra (SoD): no active season"
                )
            ]
        if cmd == "sod_enter":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1 and parts[1].isdigit():
                n = int(parts[1])
                return [
                    pack_server_chat_message(f"Entered Bellatra round {n}")
                ]
            return [pack_server_chat_message("Usage: /sod_enter <n>")]
        if cmd == "show_blackuser":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [
                pack_server_chat_message("Blocked players: none")
            ]
        if cmd == "reset_blackuser":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            return [pack_server_chat_message("Block list cleared")]
        if cmd == "free_blackuser":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            if len(parts) > 1:
                target = " ".join(parts[1:])
                return [
                    pack_server_chat_message(f"{target} unblocked")
                ]
            return [pack_server_chat_message("Usage: /free_blackuser <name>")]
        # ---- Force Orb commands (level 1+) ----
        if cmd == "get_forceorb":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            orb = self.force_orb_ledger.get(self.state.character or "")
            if orb is None:
                return [
                    pack_server_chat_message(
                        "Force orb: not active (use /LeeForce to activate)"
                    )
                ]
            return [
                pack_server_chat_message(
                    f"Force orb: active, {orb.seconds_left}s left, "
                    f"+{int(orb.damage_bonus * 100)}% damage"
                )
            ]
        if cmd == "leeforce":
            if level < 1:
                return [pack_server_chat_message("Access denied.")]
            orb = self.force_orb_ledger.add_seconds(
                self.state.character or "", FORCE_ORB_DURATION_SECONDS
            )
            return [
                pack_server_chat_message(
                    f"Force orb refilled: {orb.seconds_left}s left, "
                    f"+{int(orb.damage_bonus * 100)}% damage"
                )
            ]
        return [pack_server_chat_message("Unknown command.")]

    def _apply_attack_bonuses(self, base_damage: int) -> int:
        """Apply Force Orb and Skill damage bonuses to attack damage."""
        damage = float(base_damage)
        character = self.state.character or ""

        # Force Orb damage bonus (+25% while active)
        orb = self.force_orb_ledger.get(character)
        if orb is not None and orb.active:
            damage *= (1.0 + orb.damage_bonus)

        # Skill damage bonuses
        ledger = self.skill_ledger_store.get(character)
        if ledger is not None:
            for code, inst in ledger.skills.items():
                definition = get_skill(code)
                if definition is None:
                    continue
                if inst.rank <= 0:
                    continue
                # Each rank adds a small damage multiplier
                skill_bonus = (definition.damage_multiplier - 1.0) * inst.rank / 10.0
                damage *= (1.0 + skill_bonus)

        return max(0, int(damage))

    def _save_character(self) -> None:
        """Save character data to disk."""
        if not self.state.character or not self.state.account:
            return
        try:
            self.storage.save_record(
                self.state.character,
                self.state.record_items
            )
        except Exception:
            LOG.exception("failed to save character")

    @staticmethod
    def _admin_number(parts: list[str]) -> int | None:
        if len(parts) < 3:
            return None
        try:
            value = int(parts[2])
        except ValueError:
            return None
        return value if value > 0 else None

    def _handle_money_command(self, message: bytes) -> list[bytes] | None:
        parts = message.decode("utf-8", "replace").strip().split()
        if not parts or parts[0].casefold() not in (
            "money",
            "wallet",
            "ouro",
        ):
            return None
        return [
            pack_server_chat_message(
                f"Money: {self.state.character_money} gold; "
                f"Reserve: {self.state.money_reserve.display()}"
            )
        ]

    def _handle_quest_command(self, message: bytes) -> list[bytes] | None:
        text = message.decode("utf-8", "replace").strip()
        parts = text.split()
        if not parts or parts[0].casefold() != "quest":
            return None
        sub = parts[1].casefold() if len(parts) > 1 else "list"
        npc = self._nearest_npc()
        if sub == "list":
            lines = []
            if npc is not None:
                lines.extend(
                    f"[{quest.quest_id}] {quest.title}"
                    for quest in self.state.quests.available(
                        npc.definition.name
                    )
                )
            lines.extend(
                f"*[{quest.quest_id}] {quest.title}"
                + (
                    " (%d/%d)" % self.state.quests.progress(quest.quest_id)
                    if quest.kill_count > 0
                    else ""
                )
                for quest in self.state.quests.active_quests()
            )
            if not lines:
                lines.append("No quests available.")
            return [pack_server_chat_message("Quests: " + "; ".join(lines))]
        if sub in ("accept", "complete"):
            if len(parts) < 3 or not parts[2].isdigit():
                return [
                    pack_server_chat_message(
                        f"Usage: quest {sub} <id>"
                    )
                ]
            quest_id = int(parts[2])
            if npc is None:
                return [
                    pack_server_chat_message("No NPC nearby.")
                ]
            if sub == "accept":
                quest = self.state.quests.accept(
                    quest_id, npc.definition.name
                )
                if quest is None:
                    return [
                        pack_server_chat_message(
                            "Quest unavailable."
                        )
                    ]
                self._persist_quests()
                return [
                    pack_server_chat_message(
                        f"Quest accepted: {quest.title}"
                    )
                ]
            quest = self.state.quests.complete(
                quest_id, npc.definition.name, self._consume_quest_item
            )
            if quest is None:
                return [
                    pack_server_chat_message(
                        "Quest cannot be completed here."
                    )
                ]
            self._persist_quests()
            replies = [
                pack_server_chat_message(
                    f"Quest complete: {quest.title} "
                    f"(+{quest.reward_money} gold)"
                )
            ]
            effect = self._grant_quest_reward(quest)
            if effect is not None:
                replies.append(effect)
            return replies
        if sub == "abandon":
            if len(parts) < 3 or not parts[2].isdigit():
                return [
                    pack_server_chat_message(
                        "Usage: quest abandon <id>"
                    )
                ]
            quest = self.state.quests.abandon(int(parts[2]))
            if quest is None:
                return [pack_server_chat_message("Quest not active.")]
            self._persist_quests()
            return [
                pack_server_chat_message(
                    f"Quest abandoned: {quest.title}"
                )
            ]
        return [
            pack_server_chat_message(
                "Usage: quest list|accept|complete|abandon"
            )
        ]

    def _handle_whisper(self, message: bytes) -> list[bytes] | None:
        if not (message.startswith(b"/:") or message.startswith(b"/;")):
            return None
        if self.world_hub is None or not self.state.object_serial:
            return []
        payload = message[2:].strip()
        raw_name, _, raw_body = payload.partition(b" ")
        name = raw_name.decode("utf-8", "replace").strip()
        if not name:
            return []
        target_serial = self.world_hub.find_by_name(name)
        if target_serial is None:
            return [
                pack_whisper_message(
                    0, f"{name} is not online.", dw_ip=0
                )
            ]
        target = self.world_hub.member_info(target_serial)
        sender = self.world_hub.member_info(self.state.object_serial)
        if target is None or sender is None:
            return []
        body = raw_body.decode("utf-8", "replace").strip()
        if not body:
            return [
                pack_whisper_message(
                    0, f"{target.name} is online.", dw_ip=0
                )
            ]
        if self.world_hub.whisper_disabled(target_serial):
            return [
                pack_whisper_message(
                    0,
                    f"{target.name} is not accepting whispers.",
                    dw_ip=0,
                )
            ]
        self.world_hub.send_to(
            target.serial,
            pack_whisper_message(
                0, f"From> {sender.name}: {body}", dw_ip=1
            ),
        )
        return [
            pack_whisper_message(
                0, f"To> {target.name}: {body}", dw_ip=1
            )
        ]

    def _handle_chat_message(self, packet: bytes) -> list[bytes]:
        parsed = parse_chat_message(packet)
        self.state.chat_message = parsed.message
        if self.world_hub is not None and self.state.object_serial:
            raw = parsed.message
            text = (
                raw.decode("utf-8", "replace")
                if isinstance(raw, (bytes, bytearray))
                else str(raw)
            )
            kind = (
                "command"
                if text.lstrip().startswith(("/", "@", "//"))
                else "chat"
            )
            self.world_hub.observe_action(
                self.state.object_serial, kind, text
            )
        whisper = self._handle_whisper(parsed.message)
        if whisper is not None:
            return whisper
        admin = self._handle_admin_command(parsed.message)
        if admin is not None:
            return admin
        clan = self._handle_clan_command(parsed.message)
        if clan is not None:
            return clan
        chat_cmd = self._handle_chat_command(parsed.message)
        if chat_cmd is not None:
            return chat_cmd
        if clan is not None:
            return clan
        money = self._handle_money_command(parsed.message)
        if money is not None:
            return money
        quest = self._handle_quest_command(parsed.message)
        if quest is not None:
            return quest
        if self.world_hub is not None and self.state.object_serial:
            self.world_hub.broadcast_chat(
                self.state.object_serial, parsed.message
            )
        replies = []
        effects = []

        def quest_complete(quest) -> None:
            effect = self._grant_quest_reward(quest)
            if effect is not None:
                effects.append(effect)

        before_quests = self.state.quests.to_state()
        exchange = self.state.dialogue.handle(
            self._npc_world(),
            self.state.world_position,
            parsed.message,
            self.item_requirements,
            self._status_snapshot(),
            self.state.quests,
            self._consume_quest_item,
            quest_complete,
        )
        if self.state.quests.to_state() != before_quests:
            self._persist_quests()
        if exchange is not None:
            npc, reply = exchange
            replies.append(pack_npc_message(npc, reply))
            if parsed.message.strip() == b"4":
                replies.extend(self._shop_item_packets(npc))
            if parsed.message.strip() == b"6" and npc.definition.warehouse:
                replies.extend(self._warehouse_packets())
            LOG.debug(
                "npc dialogue serial=0x%08x reply=%s",
                npc.serial,
                reply,
            )
        replies.extend(effects)
        LOG.debug("chat message length=%d", len(parsed.message))
        return replies

    def _handle_process_info(self, packet: bytes) -> list[bytes]:
        info = parse_process_info(packet)
        self.state.process_ip = info.dw_ip
        self.state.process_check_sum = info.object_serial
        self.state.process_path = info.message
        if not self._client_check_allowed(info.object_serial):
            LOG.warning(
                "client checksum rejected serial=%d path=%s",
                info.object_serial,
                info.message,
            )
        return []

    def _handle_process_timemax(self, packet: bytes) -> list[bytes]:
        command = unpack_command(packet)
        self.state.play_timer_max = command.wparam
        self.state.time_check_counter = command.lparam
        if command.wparam >= 10000:
            LOG.warning(
                "client process paused for %d ms (counter=%d)",
                command.wparam,
                command.lparam,
            )
        return []

    def _handle_inventory_position(
        self, packet: bytes, *, second: bool
    ) -> list[bytes]:
        parsed = parse_using_items(packet)
        source = "temp" if second else "equipped"
        if second:
            self.state.using_items2 = parsed.items
        else:
            self.state.using_items = parsed.items
        update = self.state.inventory.apply_using_items(parsed.items, source)
        if update.duplicates:
            LOG.warning(
                "inventory duplicate positions source=%s positions=%s",
                source,
                ",".join(str(position) for position in update.duplicates),
            )
        if update.issues:
            LOG.warning(
                "inventory issues source=%s issues=%s",
                source,
                ",".join(update.issues),
            )
        if source == "equipped":
            requirement_issues = []
            for item in self.state.inventory.equipped():
                requirement_issues.extend(
                    self.item_requirements.check(
                        item.code,
                        self.state.character_level,
                        self.state.character_job,
                        self.state.character_stats,
                    )
                )
            self.state.equipment_issues = tuple(requirement_issues)
            if requirement_issues:
                LOG.warning(
                    "equipment requirement issues level=%d job=%d issues=%s",
                    self.state.character_level,
                    self.state.character_job,
                    ",".join(requirement_issues),
                )
        LOG.debug(
            "inventory positions code=0x%08x source=%s count=%d added=%d removed=%d categories=%s stats=%s",
            parsed.code & 0xFFFFFFFF,
            source,
            len(parsed.items),
            len(update.added),
            len(update.removed),
            self.state.inventory.summary(source),
            self.state.inventory.stats(source),
        )
        return []

    def _handle_transplay_data(self, packet: bytes) -> list[bytes]:
        parsed = parse_play_data(packet)
        self.state.play_data = parsed
        if parsed.buffs:
            last = parsed.buffs[-1]
            self.state.world_position = (last.x, last.y, last.z)
            self.state.world_angle = last.angle[:3]
        replies: list[bytes] = []
        area_changed = False
        previous_area = self.state.world_area
        # The C++ server mirrors smTRANS_PLAYDATA::wArea[0] into
        # lpPlayInfo->Position.Area when the packet carries at least one
        # buff (OnSever.cpp, smTRANSCODE_TRANSPLAYDATA). The area decides
        # which field catalog (NPCs/monsters) is active on the client.
        if parsed.buffs:
            area = parsed.area[0]
            if 0 <= area < STAGE_AREA_MAX:
                if area != previous_area:
                    self.state.world_area = area
                    area_changed = True
                    LOG.debug(
                        "position area=0x%08x x=%d y=%d z=%d source=transplay",
                        area,
                        self.state.world_position[0],
                        self.state.world_position[1],
                        self.state.world_position[2],
                    )
            elif area != -1:
                LOG.debug(
                    "play data ignored out-of-range area=0x%04x",
                    area & 0xFFFF,
                )
        if self.world_hub is not None and self.state.object_serial:
            self.world_hub.update_position(
                self.state.object_serial,
                self.state.world_position,
                self.state.world_angle,
                self.state.world_area,
            )
        if area_changed and self.state.in_world:
            npc_world = self._npc_world()
            self._leave_area(npc_world, previous_area)
            spawned = npc_world.ensure_catalog(
                self.state.world_position, area=self.state.world_area
            )
            if spawned:
                LOG.debug(
                    "spawn npc area=%d count=%d serials=%s",
                    self.state.world_area,
                    len(spawned),
                    ",".join(f"0x{npc.serial:08x}" for npc in spawned),
                )
                self._send_npc_groups(replies, spawned)
        LOG.debug(
            "play data serial=%d buffs=%d extra=%d",
            parsed.object_serial,
            parsed.play_buff_count,
            len(parsed.extra),
        )
        self._maybe_party_playupdate()
        if parsed.buffs and self.state.in_world:
            self._tick_world(replies)
        return replies

    def _handle_network_quality(self, packet: bytes) -> list[bytes]:
        command = unpack_command(packet)
        self.state.network_quality = command.wparam
        LOG.debug("network quality=%d", command.wparam)
        return []

    def _handle_continue_object(self, packet: bytes) -> list[bytes]:
        command = unpack_command(packet)
        self.state.continue_object_serial = command.wparam
        LOG.debug("continue object serial=0x%08x", command.wparam & 0xFFFFFFFF)
        return []

    def _handle_check_exp_money(self, packet: bytes) -> list[bytes]:
        parsed = parse_total_exp_money(packet)
        self.state.total_exp_money = parsed
        LOG.debug(
            "exp money check input_money=%d input_exp=%d",
            parsed.input_money,
            parsed.input_exp,
        )
        return []

    def _grant_quest_reward(self, quest) -> bytes | None:
        self._add_money(quest.reward_money)
        if quest.reward_money:
            self._audit_provenance(
                source="quest",
                item_code=0x05010000,
                item_name="GOLD",
                item_head=0,
                count=1,
                value=quest.reward_money,
            )
        if quest.reward_item:
            requirement = self.item_requirements.get(quest.reward_item)
            weight = requirement.weight if requirement is not None else 0
            max_weight = self._max_weight()
            potion = item_category(quest.reward_item) == "potion"
            owned = (
                self.state.shop_ledger.count(quest.reward_item)
                + self._record_item_count(quest.reward_item)
            )
            snapshot = ItemSnapshot(
                code=quest.reward_item,
                count=1,
                name=requirement.name if requirement is not None else "",
                price=requirement.price if requirement is not None else 0,
                weight=weight,
            )
            if max_weight > 0 and self.state.weight + weight > max_weight:
                LOG.warning(
                    "quest reward over weight code=0x%08x weight=%d max=%d",
                    quest.reward_item,
                    weight,
                    max_weight,
                )
                self.record_item_loss(
                    "quest",
                    snapshot,
                    reason="recompensa de quest não entregue por peso",
                    dedupe=False,
                )
            elif (
                potion
                and self.state.potion_space > 0
                and owned + 1 > self.state.potion_space
            ):
                LOG.warning(
                    "quest reward potion space code=0x%08x owned=%d max=%d",
                    quest.reward_item,
                    owned,
                    self.state.potion_space,
                )
                self.record_item_loss(
                    "quest",
                    snapshot,
                    reason="recompensa de quest não entregue por espaço",
                    dedupe=False,
                )
            else:
                reward = self.state.shop_ledger.add(
                    quest.reward_item,
                    1,
                    requirement.price if requirement is not None else 0,
                )
                if reward is None:
                    LOG.warning(
                        "quest reward item rejected code=0x%08x",
                        quest.reward_item,
                    )
                    self.record_item_loss(
                        "quest",
                        snapshot,
                        reason="recompensa de quest rejeitada",
                        dedupe=False,
                    )
                else:
                    self.state.weight += weight
                    entry = next(
                        (
                            item
                            for item in reversed(
                                self.state.shop_ledger.entries
                            )
                            if item.code == quest.reward_item
                        ),
                        None,
                    )
                    self._audit_provenance(
                        source="quest",
                        item_code=quest.reward_item,
                        item_name=snapshot.name,
                        item_head=entry.head if entry is not None else 0,
                        count=1,
                        value=snapshot.price,
                    )
        return self._apply_restore(
            quest.reward_life,
            quest.reward_mana,
            quest.reward_stamina,
        )

    def _apply_restore(
        self, life: int, mana: int, stamina: int
    ) -> bytes | None:
        if life > 0 and self.state.life_max > 0:
            life = max(
                0, min(life, self.state.life_max - self.state.life)
            )
        if mana > 0 and self.state.mana_max > 0:
            mana = max(
                0, min(mana, self.state.mana_max - self.state.mana)
            )
        if stamina > 0 and self.state.stamina_max > 0:
            stamina = max(
                0,
                min(stamina, self.state.stamina_max - self.state.stamina),
            )
        if not (life or mana or stamina):
            return None
        self.state.life += life
        self.state.mana += mana
        self.state.stamina += stamina
        if self.world_hub is not None and self.state.object_serial:
            self.world_hub.update_life(
                self.state.object_serial,
                self.state.life,
                self.state.life_max,
            )
            self._maybe_party_playupdate(force=True)
        return pack_command(
            SM_TRANSCODE_PARTY_POTION,
            wparam=life,
            lparam=mana,
            sparam=stamina,
            eparam=self.state.object_serial,
        )

    def _broadcast_party_potion(self, packet: bytes) -> None:
        if (
            self.party_registry is None
            or self.world_hub is None
            or not self.state.object_serial
        ):
            return
        party = self.party_registry.party_of(self.state.object_serial)
        if party is None:
            return
        for serial in tuple(party.members):
            if serial != self.state.object_serial:
                self.world_hub.send_to(serial, packet)

    def _handle_use_item_code(self, packet: bytes) -> list[bytes]:
        command = unpack_command(packet)
        code = command.wparam & 0xFFFFFFFF
        self.state.used_item = command
        consumed = self._consume_item(
            code, command.lparam, command.sparam
        )
        replies = []
        if consumed:
            self.state.consumed_item_code = code
            requirement = self.item_requirements.get(code)
            if requirement is not None:
                effect = self._apply_restore(
                    requirement.life_restore,
                    requirement.mana_restore,
                    requirement.stamina_restore,
                )
                if effect is not None:
                    replies.append(effect)
                    self._broadcast_party_potion(effect)
                    LOG.debug(
                        "item effect code=0x%08x life=%d mana=%d stamina=%d",
                        code,
                        requirement.life_restore,
                        requirement.mana_restore,
                        requirement.stamina_restore,
                    )
        LOG.debug(
            "use item code=0x%08x head=%d checksum=%d count=%d consumed=%s",
            code,
            command.lparam,
            command.sparam,
            command.eparam,
            "yes" if consumed else "no",
        )
        return replies

    def _equipment_stats(self) -> dict[str, int]:
        return stats_from(
            item
            for item in self.state.inventory.effective_equipped()
            if not self.item_requirements.check(
                item.code,
                self.state.character_level,
                self.state.character_job,
                self.state.character_stats,
            )
        )

    def _add_money(self, amount: int) -> int:
        if amount <= 0:
            return 0
        space = max(0, MONEY_MAX - self.state.character_money)
        gained = min(amount, space)
        self.state.character_money += gained
        overflow = amount - gained
        if overflow:
            exchanges = self.state.money_reserve.add(overflow)
            self._persist_currency()
            LOG.warning(
                "money cap reached amount=%d money=%d max=%d "
                "reserve=%s exchanges=%s",
                amount,
                self.state.character_money,
                MONEY_MAX,
                self.state.money_reserve.display(),
                exchanges,
            )
        return gained

    def _spend_money(self, amount: int) -> bool:
        if amount <= 0:
            return True
        if self.state.character_money >= amount:
            self.state.character_money -= amount
            return True
        missing = amount - self.state.character_money
        if not self.state.money_reserve.spend(missing):
            return False
        self.state.character_money = 0
        self._persist_currency()
        return True

    def _load_currency(self) -> None:
        if not self.state.character:
            return
        data = self.storage.load_currency(self.state.character)
        if data is None:
            self.state.money_reserve = CurrencyWallet()
            return
        try:
            self.state.money_reserve = CurrencyWallet.from_dict(data)
        except ValueError as error:
            LOG.warning(
                "invalid currency save character=%s: %s",
                self.state.character,
                error,
            )
            self.state.money_reserve = CurrencyWallet()

    def _persist_currency(self) -> None:
        if not self.state.character:
            return
        try:
            saved = self.storage.save_currency(
                self.state.character,
                self.state.money_reserve.to_dict(),
            )
        except (OSError, ValueError) as error:
            LOG.warning("currency save failed: %s", error)
            return
        if not saved:
            LOG.warning(
                "currency save failed character=%s",
                self.state.character,
            )

    def _max_weight(self) -> int:
        if self.state.weight_max > 0:
            return self.state.weight_max
        stats = self.state.character_stats
        return int(
            stats.get("strength", 0) * 2
            + stats.get("health", 0) * 1.5
            + self.state.character_level * 3
            + 60
        )

    def _next_shop_item_head(self) -> int:
        self.state.shop_item_serial = (
            self.state.shop_item_serial + 1
        ) & 0x7FFFFFFF
        if not self.state.shop_item_serial:
            self.state.shop_item_serial = 1
        return 0x50000000 | self.state.shop_item_serial

    def _shop_item_head(self, code: int) -> int:
        head = self.state.shop_item_heads.get(code)
        if head is None:
            head = self._next_shop_item_head()
            self.state.shop_item_heads[code] = head
        return head

    @staticmethod
    def _shop_item_kind(code: int) -> int:
        category = item_category(code)
        if category == "potion":
            return 3
        if category == "weapon":
            return 1
        return 2

    def _shop_item_packets(self, npc) -> list[bytes]:
        if self.item_requirements is None:
            return []
        groups: dict[int, list[bytes]] = {}
        shop = npc.definition
        kinds = shop.shop_kinds or tuple(map(self._shop_item_kind, shop.shop_items))
        for code, kind in zip(shop.shop_items, kinds):
            requirement = self.item_requirements.get(code)
            if requirement is None:
                LOG.warning("shop item without OpenItem data code=0x%08x", code)
                continue
            info = item_info_from_requirement(
                requirement, head=self._shop_item_head(code)
            )
            group = groups.setdefault(kind, [])
            if len(group) < 30:  # client array size (MAX_SHOP_CLASS_ITEM)
                group.append(info.compressed())
        return [
            pack_shop_item_list(items, kind)
            for kind, items in sorted(groups.items())
        ]

    def _handle_buy_shop_item(self, packet: bytes) -> list[bytes]:
        try:
            parsed = parse_buy_shop_item(packet)
        except ProtocolError as error:
            LOG.warning("invalid shop buy packet: %s", error)
            return []
        npc = self.state.dialogue.shop_npc(
            self._npc_world(), self.state.world_position, parsed.item_code
        )
        if npc is None:
            LOG.warning(
                "shop buy without merchant code=0x%08x", parsed.item_code
            )
            return []
        requirement = (
            self.item_requirements.get(parsed.item_code)
            if self.item_requirements is not None
            else None
        )
        if requirement is None:
            LOG.warning(
                "shop buy unknown item code=0x%08x", parsed.item_code
            )
            return []
        potion = item_category(parsed.item_code) == "potion"
        if parsed.item_count <= 0 or (not potion and parsed.item_count != 1):
            LOG.warning(
                "shop buy invalid count code=0x%08x count=%d",
                parsed.item_code,
                parsed.item_count,
            )
            return []
        if parsed.item_price != requirement.price:
            LOG.warning(
                "shop buy price mismatch code=0x%08x sent=%d expected=%d",
                parsed.item_code,
                parsed.item_price,
                requirement.price,
            )
            return []
        issues = self.item_requirements.check(
            parsed.item_code,
            self.state.character_level,
            self.state.character_job,
            self.state.character_stats,
        )
        if issues:
            LOG.warning(
                "shop buy requirements code=0x%08x issues=%s",
                parsed.item_code,
                ",".join(issues),
            )
            return []
        if potion and self.state.potion_space > 0:
            owned = (
                self.state.shop_ledger.count(parsed.item_code)
                + self._record_item_count(parsed.item_code)
            )
            if owned + parsed.item_count > self.state.potion_space:
                LOG.warning(
                    "shop buy potion space code=0x%08x owned=%d added=%d max=%d",
                    parsed.item_code,
                    owned,
                    parsed.item_count,
                    self.state.potion_space,
                )
                return []
        total = requirement.price * parsed.item_count
        if (
            total
            > self.state.character_money
            + self.state.money_reserve.total()
        ):
            LOG.warning(
                "shop buy without money code=0x%08x total=%d money=%d",
                parsed.item_code,
                total,
                self.state.character_money,
            )
            return []
        added_weight = requirement.weight * parsed.item_count
        max_weight = self._max_weight()
        if max_weight > 0 and self.state.weight + added_weight > max_weight:
            LOG.warning(
                "shop buy over weight code=0x%08x weight=%d added=%d max=%d",
                parsed.item_code,
                self.state.weight,
                added_weight,
                max_weight,
            )
            return []
        purchase = self.state.shop_ledger.add(
            parsed.item_code,
            parsed.item_count,
            requirement.price,
            parsed.item_head,
            parsed.item_checksum,
        )
        if purchase is None:
            LOG.warning(
                "shop buy without inventory space code=0x%08x count=%d",
                parsed.item_code,
                parsed.item_count,
            )
            return []
        self._spend_money(purchase.total)
        self.state.weight += added_weight
        self.state.last_shop_purchase = purchase
        self._audit_provenance(
            source="shop",
            item_code=purchase.code,
            item_name=requirement.name,
            item_head=parsed.item_head,
            count=purchase.count,
            value=purchase.total,
            npc_name=npc.definition.name,
            npc_serial=npc.serial,
            spot=npc.position,
        )
        LOG.debug(
            "shop buy npc=0x%08x code=0x%08x count=%d total=%d money=%d",
            npc.serial,
            purchase.code,
            purchase.count,
            purchase.total,
            self.state.character_money,
        )
        return [packet[: parsed.size]]

    def _handle_sell_shop_item(self, packet: bytes) -> list[bytes]:
        try:
            parsed = parse_sell_shop_item(packet)
        except ProtocolError as error:
            LOG.warning("invalid shop sell packet: %s", error)
            return []
        npc = self.state.dialogue.shop_npc(
            self._npc_world(), self.state.world_position
        )
        if npc is None:
            LOG.warning(
                "shop sell without merchant code=0x%08x", parsed.item_code
            )
            return []
        category = item_category(parsed.item_code)
        if category in ("potion", "quest", "money"):
            LOG.warning(
                "shop sell blocked category=%s code=0x%08x",
                category,
                parsed.item_code,
            )
            return []
        if parsed.item_count != 1:
            LOG.warning(
                "shop sell invalid count code=0x%08x count=%d",
                parsed.item_code,
                parsed.item_count,
            )
            return []
        if (
            item_checksum(parsed.item, parsed.item_head)
            != parsed.item_checksum
        ):
            LOG.warning(
                "shop sell invalid checksum code=0x%08x head=%d",
                parsed.item_code,
                parsed.item_head,
            )
            return []
        requirement = self.item_requirements.get(parsed.item_code)
        if requirement is None:
            LOG.warning(
                "shop sell unknown item code=0x%08x", parsed.item_code
            )
            return []
        removed_weight = self._release_sold_item(
            parsed.item_code,
            parsed.item_head,
            parsed.item_checksum,
            requirement.weight,
        )
        if removed_weight is None:
            LOG.warning(
                "shop sell item not owned code=0x%08x", parsed.item_code
            )
            return []
        price = sell_price(
            requirement.price,
            parsed.item_durability[0],
            parsed.item_durability[1],
        )
        self._add_money(price)
        self.state.weight = max(0, self.state.weight - removed_weight)
        self._audit_provenance(
            source="shop_sell",
            item_code=parsed.item_code,
            item_name=requirement.name,
            item_head=parsed.item_head,
            count=parsed.item_count,
            value=price,
            npc_name=npc.definition.name,
            npc_serial=npc.serial,
            spot=npc.position,
        )
        LOG.debug(
            "shop sell npc=0x%08x code=0x%08x price=%d money=%d",
            npc.serial,
            parsed.item_code,
            price,
            self.state.character_money,
        )
        return [
            pack_command(
                SM_TRANSCODE_SHOP_SELLITEM,
                wparam=parsed.item_code,
                lparam=parsed.item_head,
                sparam=parsed.item_checksum,
                eparam=price,
            )
        ]

    def _handle_save_money(self, packet: bytes) -> list[bytes]:
        command = unpack_command(packet)
        if command.wparam != self.state.character_money:
            LOG.warning(
                "money sync mismatch client=%d server=%d",
                command.wparam,
                self.state.character_money,
            )
        else:
            LOG.debug("money sync=%d", command.wparam)
        return []

    def _own_picked_item(self, item: bytes) -> None:
        head, checksum, code = (
            struct.unpack_from("<I", item, at)[0] for at in (4, 16, 24)
        )
        requirement = (
            self.item_requirements.get(code)
            if self.item_requirements is not None
            else None
        )
        if (
            requirement is None
            or item_category(code) == "potion"
            or self._record_item_index(code, head, checksum) is not None
        ):
            return
        self.state.record_items += (
            RecordItem(
                item_count=1,
                x=0,
                y=0,
                position=0,
                info=item,
                code=code,
                head=head,
                checksum=checksum,
                price=requirement.price,
                weight=requirement.weight,
                name=requirement.name,
            ),
        )
        self.state.weight += requirement.weight

    def _register_item_offer(self, item: bytes) -> tuple[int, int, int]:
        if len(item) != ItemInfo.size:
            raise ValueError("invalid sITEMINFO size")
        code = struct.unpack_from("<I", item, 24)[0]
        head = struct.unpack_from("<I", item, 4)[0]
        checksum = struct.unpack_from("<I", item, 16)[0]
        key = (code, head, checksum)
        self._pending_items[key] = bytes(item)
        while len(self._pending_items) > PENDING_COIN_MAX:
            self._pending_items.pop(next(iter(self._pending_items)))
        return key

    def _offer_item_packet(
        self, item: bytes, x: int = 0, y: int = 0, z: int = 0
    ) -> bytes:
        self._register_item_offer(item)
        return pack_put_item(item, x, y, z)

    def _posts(self):
        """Postbox lines for this character: (post, code, name, weight)."""
        if not self.state.account or not self.state.character:
            return
        for post in postbox.pending(
            self.storage.data_root, self.state.account, self.state.character
        ):
            if post.item.upper() == "MONEY":
                if post.job > 0:
                    yield post, MONEY_ITEM_CODE, MONEY_ITEM_NAME, 0
                continue
            requirement = self.item_requirements.find(post.item)
            if requirement is not None:
                name = requirement.name or post.item
                yield post, requirement.code, name, requirement.weight

    def _post_offer(self) -> list[bytes]:
        """Ask the client to accept the next item waiting in the postbox."""
        for post, code, name, weight in self._posts():
            amount = post.job if code == MONEY_ITEM_CODE else 0
            return [
                pack_post_item(name, code, weight, post.message, value=amount)
            ]
        return []

    def _handle_item_express(self, packet: bytes) -> list[bytes]:
        """The player accepted an offer: create the item and hand it over."""
        wanted = unpack_command(packet).wparam & 0xFFFFFFFF
        for post, code, name, weight in self._posts():
            if code == wanted:
                break
        else:
            LOG.warning("item express without pending item code=0x%08x", wanted)
            return []
        max_weight = self._max_weight()
        if max_weight > 0 and weight and self.state.weight + weight > max_weight:
            LOG.warning("item express over weight code=0x%08x", wanted)
            return []
        head = self._next_shop_item_head()
        amount = 0
        if code == MONEY_ITEM_CODE:
            amount = post.job
            info = ItemInfo()
            info.set_code(code)
            info.set_name(str(amount))
            info.set(ITEM_INFO_MONEY_OFFSET, "<i", amount)
            info.seal(head)
        else:
            info = item_info_from_requirement(
                self.item_requirements.find(post.item),
                head=head,
                rng=self.rng,
                job_code=post.job & 0xFFFF,
                created_at=self._gm_item_created_at(
                    self.item_requirements.find(post.item)
                ),
            )
        postbox.take(self.storage.data_root, self.state.account, post)
        if code != MONEY_ITEM_CODE:
            # owned from now on, so it can be dropped before the next save
            self.state.record_items += (
                RecordItem(
                    item_count=1,
                    x=0,
                    y=0,
                    position=0,
                    info=info.to_bytes(),
                    code=code,
                    head=head,
                    checksum=struct.unpack_from("<I", info.data, 16)[0],
                    price=0,
                    weight=weight,
                    name=name,
                ),
            )
        self.state.weight += weight
        self._add_money(amount)
        self._audit_provenance(
            source="postbox",
            item_code=code,
            item_name=name,
            item_head=head,
            count=1,
            value=amount,
        )
        delivery = pack_post_item(
            name, code, weight, post.message, info.to_bytes(), amount
        )
        return [delivery, *self._post_offer()]

    def _handle_get_item(self, packet: bytes) -> list[bytes]:
        try:
            command = parse_get_item(packet)
        except ProtocolError as error:
            LOG.warning("invalid get item: %s", error)
            return []
        key = (command.code, command.head, command.checksum)
        if command.code == MONEY_ITEM_CODE:
            amount = self._pending_coins.pop(key, None)
            if amount is None:
                LOG.warning(
                    "get item without pending coin code=0x%08x head=%d",
                    command.code,
                    command.head,
                )
                return []
            if command.money != amount:
                LOG.warning(
                    "get item money mismatch claim=%d expected=%d",
                    command.money,
                    amount,
                )
                return []
            self._add_money(amount)
            LOG.debug(
                "money collected amount=%d money=%d",
                amount,
                self.state.character_money,
            )
            return [packet[:40]]
        offered = self._pending_items.pop(key, None)
        if offered is None:
            LOG.warning(
                "get item without pending offer code=0x%08x head=%d",
                command.code,
                command.head,
            )
            return []
        self._own_picked_item(offered)
        LOG.debug(
            "item accepted code=0x%08x head=%d",
            command.code,
            command.head,
        )
        return [packet[:40]]

    def _handle_pickup_item(self, packet: bytes) -> list[bytes]:
        if self._shadow_active():
            return []
        try:
            action = parse_action_item(packet)
        except ProtocolError as error:
            LOG.warning("invalid pickup item: %s", error)
            return []
        x, y, z = self.state.world_position
        dx = action.x - x
        dz = action.z - z
        if dx * dx + dz * dz > GROUND_PICKUP_RANGE**2:
            LOG.warning(
                "pickup out of range item=(%d,%d,%d) player=(%d,%d,%d)",
                action.x,
                action.y,
                action.z,
                x,
                y,
                z,
            )
            return []
        ground = self.ground_items.find(
            action.x, action.y, action.z
        )
        if ground is None:
            LOG.warning(
                "pickup without ground item at (%d,%d,%d)",
                action.x,
                action.y,
                action.z,
            )
            return []
        self.ground_items.remove(ground.serial)
        if ground.money:
            head = struct.unpack_from("<I", ground.item, 4)[0]
            checksum = struct.unpack_from("<I", ground.item, 16)[0]
            self._pending_coins[
                (ground.code, head, checksum)
            ] = ground.money
            while len(self._pending_coins) > PENDING_COIN_MAX:
                self._pending_coins.pop(
                    next(iter(self._pending_coins))
                )
        else:
            self._register_item_offer(ground.item)
        LOG.debug(
            "pickup item code=0x%08x money=%d name=%s",
            ground.code,
            ground.money,
            ground.name,
        )
        return [
            pack_put_item(ground.item, ground.x, ground.y, ground.z)
        ]

    def _handle_throw_item(self, packet: bytes) -> list[bytes]:
        if self._shadow_active():
            return []
        try:
            thrown = parse_throw_item(packet)
        except ProtocolError as error:
            LOG.warning("invalid throw item: %s", error)
            return []
        if (
            item_checksum(thrown.item, thrown.item_head)
            != thrown.item_checksum
        ):
            LOG.warning(
                "throw item checksum mismatch code=0x%08x head=%d",
                thrown.item_code,
                thrown.item_head,
            )
            return []
        if (
            thrown.item_code in XMAS_HAT_ITEM_CODES
            and len(thrown.item) >= 76
            and struct.unpack_from("<i", thrown.item, 72)[0]
            == XMAS_HAT_USE_POTION_COUNT
        ):
            removed = self._remove_record_item(
                thrown.item_code, thrown.item_head, thrown.item_checksum
            )
            if not removed:
                for alias in XMAS_HAT_ITEM_CODES:
                    if alias == thrown.item_code:
                        continue
                    removed = self._remove_record_item(
                        alias, thrown.item_head, thrown.item_checksum
                    )
                    if removed:
                        break
            if not removed:
                LOG.warning(
                    "xmas hat not owned code=0x%08x head=%d",
                    thrown.item_code,
                    thrown.item_head,
                )
                return []
            return self._use_xmas_hat()
        if not self._remove_record_item(
            thrown.item_code, thrown.item_head, thrown.item_checksum
        ):
            LOG.warning(
                "throw item not owned code=0x%08x head=%d",
                thrown.item_code,
                thrown.item_head,
            )
            return []
        requirement = self.item_requirements.get(thrown.item_code)
        name = (
            requirement.name
            if requirement is not None
            else f"0x{thrown.item_code:08x}"
        )
        self.ground_items.add(
            thrown.item,
            thrown.item_code,
            name,
            thrown.x,
            thrown.y,
            thrown.z,
            owner=self.state.character or "",
        )
        replies: list[bytes] = []
        self._refresh_ground_items(replies, force=True)
        return replies

    def _handle_save_throw_item(self, packet: bytes) -> list[bytes]:
        """The client asks before dropping and waits for the echo.

        No echo for an item we don't know: the client would delete it and the
        THROWITEM that follows would be refused.
        """
        try:
            command = unpack_command_ex(packet)
        except ProtocolError as error:
            LOG.warning("invalid save throw item: %s", error)
            return []
        if self._record_item_index(
            command.wparam, command.lparam, command.sparam
        ) is None:
            LOG.warning(
                "save throw of item not owned code=0x%08x",
                command.wparam & 0xFFFFFFFF,
            )
            return []
        # the four words after EParam come back as the item's security codes
        return [packet[:24] + bytes(16)]

    def _record_item_index(
        self, code: int, head: int, checksum: int
    ) -> int | None:
        code &= 0xFFFFFFFF
        head &= 0xFFFFFFFF
        checksum &= 0xFFFFFFFF
        for index, item in enumerate(self.state.record_items):
            if item.code != code:
                continue
            if item.head and item.head != head:
                continue
            if item.checksum and item.checksum != checksum:
                continue
            return index
        return None

    def _remove_record_item(
        self, code: int, head: int, checksum: int
    ) -> bool:
        index = self._record_item_index(code, head, checksum)
        if index is not None:
            item = self.state.record_items[index]
            weight = item.weight
            if item.item_count > 1:
                self.state.record_items = (
                    self.state.record_items[:index]
                    + (
                        replace(
                            item, item_count=item.item_count - 1
                        ),
                    )
                    + self.state.record_items[index + 1 :]
                )
            else:
                self.state.record_items = (
                    self.state.record_items[:index]
                    + self.state.record_items[index + 1 :]
                )
            self.state.weight = max(0, self.state.weight - weight)
            return True
        if self.state.shop_ledger.remove_matching(
            code, head, checksum
        ):
            requirement = self.item_requirements.get(code)
            weight = (
                requirement.weight
                if requirement is not None
                else 0
            )
            self.state.weight = max(0, self.state.weight - weight)
            return True
        return False

    def _ground_snapshot_packet(self) -> bytes | None:
        snapshot = self.ground_items.snapshot(
            self.state.world_position, GROUND_VISIBLE_RANGE
        )
        if not snapshot:
            return None
        return pack_play_items(
            [
                PlayItem(
                    item_code=ground.code,
                    x=ground.x,
                    y=ground.y,
                    z=ground.z,
                    name=ground.name,
                )
                for ground in snapshot
            ]
        )

    def _refresh_ground_items(
        self, replies: list[bytes], force: bool = False
    ) -> None:
        if not self.state.character:
            return
        now = self.monotonic()
        if (
            not force
            and now - self._ground_refresh_time
            < GROUND_REFRESH_SECONDS
        ):
            return
        self._ground_refresh_time = now
        packet = self._ground_snapshot_packet()
        if packet is not None:
            replies.append(packet)

    def _warehouse_packets(self) -> list[bytes]:
        if not self.state.character:
            return []
        data = self.storage.load_warehouse(self.state.character)
        if not data:
            return [pack_new_warehouse_packet()]
        return [pack_warehouse_packet(data)]

    def _warehouse_npc(self):
        npc = self.state.dialogue.active_npc(
            self._npc_world(), self.state.world_position
        )
        if npc is None or not npc.definition.warehouse:
            return None
        return npc

    def _handle_open_warehouse(self, packet: bytes) -> list[bytes]:
        if self._warehouse_npc() is None:
            LOG.warning("warehouse open without warehouse NPC")
            return []
        return self._warehouse_packets()

    def _handle_warehouse_save(self, packet: bytes) -> list[bytes]:
        if not self.state.character:
            return []
        npc = self._warehouse_npc()
        if npc is None:
            LOG.warning("warehouse save without warehouse NPC")
            return []
        try:
            parsed = unpack_warehouse_packet(packet)
        except ProtocolError as error:
            LOG.warning("invalid warehouse packet: %s", error)
            return []
        mask = parsed.checksum ^ SM_TRANSCODE_WAREHOUSE
        warehouse_total = to_signed32(
            parsed.warehouse_money ^ mask
        )
        user_total = to_signed32(parsed.user_money ^ mask)
        try:
            data_money = warehouse_money(parsed.data)
        except ProtocolError:
            LOG.warning("warehouse data too short")
            return []
        if data_money != warehouse_total:
            LOG.warning(
                "warehouse money mismatch header=%d data=%d",
                warehouse_total,
                data_money,
            )
            return []
        stored = self.storage.load_warehouse(self.state.character)
        previous = (
            warehouse_money(stored)
            if stored is not None
            else WAREHOUSE_BASE_MONEY
        )
        if (
            warehouse_total < 0
            or user_total < 0
            or warehouse_total > MONEY_MAX
            or user_total > MONEY_MAX
            or self.state.character_money + previous
            != user_total + warehouse_total
        ):
            LOG.warning(
                "warehouse money rejected user=%d warehouse=%d "
                "previous_user=%d previous_warehouse=%d",
                user_total,
                warehouse_total,
                self.state.character_money,
                previous,
            )
            return []
        if not self.storage.save_warehouse(
            self.state.character, parsed.data
        ):
            LOG.warning(
                "warehouse save failed character=%s",
                self.state.character,
            )
            return []
        self.state.character_money = user_total
        self._audit_warehouse_changes(
            stored, parsed.data, previous, warehouse_total, npc
        )
        LOG.debug(
            "warehouse saved character=%s checksum=%d money=%d",
            self.state.character,
            parsed.checksum,
            warehouse_total,
        )
        return []

    def _audit_warehouse_changes(
        self,
        stored: bytes | None,
        data: bytes,
        previous_money: int,
        new_money: int,
        npc,
    ) -> None:
        if self.drop_ledger is None:
            return
        try:
            old_items = (
                parse_warehouse_items(stored)
                if stored is not None
                else ()
            )
            new_items = parse_warehouse_items(data)
        except ProtocolError as error:
            LOG.warning("invalid warehouse items: %s", error)
            return

        def counts(items) -> dict[tuple[int, int, int], int]:
            result: dict[tuple[int, int, int], int] = {}
            for item in items:
                key = (item.code, item.head, item.checksum)
                result[key] = result.get(key, 0) + 1
            return result

        old_counts = counts(old_items)
        new_counts = counts(new_items)
        details = {
            (item.code, item.head, item.checksum): item
            for item in (*old_items, *new_items)
        }
        for key in sorted(set(old_counts) | set(new_counts)):
            delta = new_counts.get(key, 0) - old_counts.get(key, 0)
            if not delta:
                continue
            item = details[key]
            requirement = (
                self.item_requirements.get(item.code)
                if self.item_requirements is not None
                else None
            )
            unit_price = (
                requirement.price
                if requirement is not None
                else item.price
            )
            self._audit_provenance(
                source="warehouse" if delta > 0 else "warehouse_withdraw",
                item_code=item.code,
                item_name=(
                    requirement.name
                    if requirement is not None
                    else item.name
                ),
                item_head=item.head,
                count=abs(delta),
                value=unit_price * abs(delta),
                npc_name=npc.definition.name,
                npc_serial=npc.serial,
                spot=npc.position,
            )
        money_delta = new_money - previous_money
        if money_delta:
            self._audit_provenance(
                source=(
                    "warehouse" if money_delta > 0 else "warehouse_withdraw"
                ),
                item_code=0x05010000,
                item_name="GOLD",
                item_head=0,
                count=1,
                value=abs(money_delta),
                npc_name=npc.definition.name,
                npc_serial=npc.serial,
                spot=npc.position,
            )

    def _handle_blacklist(self, packet: bytes) -> list[bytes]:
        command = unpack_command(packet)
        self.state.blacklist_report = command
        LOG.warning(
            "client blacklist report wparam=%d lparam=%d sparam=%d eparam=%d",
            command.wparam,
            command.lparam,
            command.sparam,
            command.eparam,
        )
        return []

    # -- clans -------------------------------------------------------------

    @staticmethod
    def _clan_day(timestamp: int) -> str:
        return time.strftime("%Y-%m-%d", time.localtime(timestamp))

    @staticmethod
    def _clan_args(query: bytes) -> dict[str, str]:
        args: dict[str, str] = {}
        for part in query.split(b"&"):
            key, _, value = part.partition(b"=")
            if not key:
                continue
            args[key.decode("cp949", "replace").lower()] = value.decode(
                "cp949", "replace"
            )
        return args

    @staticmethod
    def _hex_name(value: str) -> str:
        try:
            return bytes.fromhex(value).decode("cp949", "replace")
        except ValueError:
            return ""

    @staticmethod
    def _int_arg(value: str | None, default: int = 0) -> int:
        try:
            return int(value or "")
        except ValueError:
            return default

    def _clan_actor(self, args: dict[str, str]) -> str | None:
        if self.state.character:
            return self.state.character
        return args.get("chname") or None

    def _notify_clan(self, names: Iterable[str]) -> None:
        """Tell online players to reload their clan data (CLAN_UPDATE)."""
        if self.world_hub is None:
            return
        seen: set[str] = set()
        for name in names:
            key = name.casefold()
            if not name or key in seen:
                continue
            seen.add(key)
            serial = self.world_hub.find_by_name(name)
            if serial is not None:
                self.world_hub.send_to(serial, pack_clan_update(serial))

    def _handle_clan_web(self, packet: bytes) -> list[bytes]:
        parsed = parse_clan_web(packet)
        self.state.clan_web_request = parsed
        raw = parsed.data.split(b"\x00", 1)[0]
        path, _sep, query = raw.partition(b"?")
        name = path.rsplit(b"/", 1)[-1]
        base, dot, ext = name.rpartition(b".")
        if not dot:
            base, ext = name, b""
        page = base.decode("cp949", "replace").lower()
        extension = ext.decode("ascii", "replace").lower()
        payload = self._clan_page(
            page, extension, self._clan_args(query)
        )
        LOG.debug(
            "clan web request req_id=%d page=%s len=%d reply=%d",
            parsed.req_id,
            page,
            parsed.length,
            len(payload),
        )
        return pack_clan_web_parts(
            SM_TRANSCODE_CLAN_WEBREPLY, parsed.req_id, payload
        )

    def _clan_page(
        self, page: str, extension: str, args: dict[str, str]
    ) -> bytes:
        registry = self.clan_registry
        if extension == "bmp":
            if not page.isdigit():
                return b""
            return registry.read_mark(int(page)) or b""
        actor = self._clan_actor(args)
        if page == "isclanmember":
            return self._clan_page_member(args)
        if page == "ischeckclanjang":
            account = (self.state.account or "").casefold()
            if account:
                for clan in registry.clans:
                    founder = clan.member(clan.founder)
                    if (
                        founder is not None
                        and founder.account.casefold() == account
                    ):
                        return b"Code=1\r"
            return b"Code=0\r"
        if page == "ischeckclanname":
            name = args.get("clname", "")
            if not name:
                return b"Code=100\r"
            code = (
                1
                if registry.find_by_name(name)
                or not clan_name_ok(name)
                else 0
            )
            return f"Code={code}\r".encode("ascii")
        if page == "ischeckclannum":
            value = args.get("num", "")
            if not value:
                return b"Code=100\r"
            clan = registry.find_by_id(
                self._int_arg(value) % 1_000_000
            )
            if clan is None:
                return b"Code=0\r"
            return (
                f"Code=1\rCName={clan.name}\rCNote={clan.note}\r"
            ).encode("cp949", "replace")
        if page == "ischeckclanwon":
            return b"Code=1\r"
        if page == "claninsert":
            return self._clan_page_create(args)
        if page == "claninsertclanwon":
            return self._clan_page_invite(args)
        if page == "getallmyclanmember":
            return self._clan_page_members(args)
        if page == "clanremove":
            code = registry.disband(
                actor or "", args.get("clname", "")
            )
            return f"Code={code}\r".encode("ascii")
        if page == "clanwonrelease":
            targets = [
                value
                for key, value in args.items()
                if key.startswith("clwon") and key != "clwonuserid"
            ]
            code, _removed, _refused = registry.kick(
                actor or "", args.get("clname", ""), targets
            )
            return f"Code={code}\r".encode("ascii")
        if page == "clanwonselfleave":
            code = registry.leave(
                actor or "", args.get("clname", "")
            )
            return f"Code={code}\r".encode("ascii")
        if page == "clansubchipupdate":
            code, _message = registry.set_rank(
                self.state.character or "",
                args.get("chname", ""),
                CLAN_RANK_VICE,
            )
            return f"Code={code}\r".encode("ascii")
        if page == "clansubchiprelease":
            target = args.get("chname", "")
            pair = registry.find_member(target)
            if pair is None or pair[1].rank != CLAN_RANK_VICE:
                return b"Code=2\r"
            code, _message = registry.set_rank(
                self.state.character or "",
                target,
                CLAN_RANK_MEMBER,
            )
            return f"Code={1 if code == 1 else 0}\r".encode("ascii")
        if page == "clanchipchange":
            code, _message = registry.set_rank(
                self.state.character or "",
                args.get("chname", ""),
                CLAN_RANK_OWNER,
            )
            return f"Code={1 if code == 1 else 5}\r".encode("ascii")
        if page in ("iskflag", "ispflag"):
            name = args.get("chname") or actor or ""
            found = registry.find_member(name)
            return b"Code=1\r" if found else b"Code=0\r"
        if page == "sod2info":
            return self._clan_page_sod2info(args)
        return b"Code=0\r"

    def _clan_page_sod2info(self, args: dict[str, str]) -> bytes:
        ledger = self.sod_ledger
        registry = self.clan_registry
        index = self._int_arg(args.get("index"), 0)
        if index not in (1, 3):
            return b"Code=104\r"
        arena = (
            1
            if self.config.sod_rookie and self.state.world_area == 3
            else 0
        )
        if index == 1:
            tax = ledger.tax_rate(arena)
            owner_id = ledger.owner_clan(arena, 0, registry)
            top = registry.find_by_id(owner_id) if owner_id else None
            chname = args.get("chname", "")
            found = registry.find_member(chname) if chname else None
            if top is None:
                if found is not None and found[1].rank == CLAN_RANK_OWNER:
                    clan = found[0]
                    if clan.money > 0:
                        text = (
                            f"Code=4|CClanMoney={clan.money}|CTax={tax}|"
                            "CName=(no owner yet)|"
                            "CNote=The clan with the most points at the "
                            "end of the week owns the arena.|"
                            f"CZang=-|CIMG={registry.mark_number(clan)}|"
                        )
                        return text.encode("cp949", "replace")
                return (
                    f"Code=0|CClanMoney=0|CTax={tax}|"
                    "CName=(no owner yet)|"
                    "CNote=The clan with the most points at the end of "
                    "the week owns the arena.|CZang=-|CIMG=0|"
                ).encode("cp949", "replace")
            code = 0
            clan_money = 0
            if found is not None:
                clan, member = found
                if clan is top:
                    if member.rank == CLAN_RANK_OWNER:
                        code = 1
                    elif member.rank == CLAN_RANK_VICE:
                        code = 2
                    else:
                        code = 3
                elif member.rank == CLAN_RANK_OWNER:
                    code = 4 if clan.money > 0 else 5
                elif member.rank == CLAN_RANK_VICE:
                    code = 5
                else:
                    code = 6
                if code == 4:
                    clan_money = clan.money
                elif code == 1:
                    clan_money = top.money
            text = (
                f"Code={code}|CClanMoney={clan_money}|CTax={tax}|"
                f"CName={top.name}|CNote={top.note}|"
                f"CZang={top.founder}|"
                f"CIMG={registry.mark_number(top)}|"
            )
            if 1 <= code <= 3:
                text += (
                    f"TotalEMoney={ledger.season_tax(arena)}|"
                    f"TotalMoney={top.money}|"
                )
            return text.encode("cp949", "replace")
        ranked = ledger.season_clans(arena, 10, registry)
        lines: list[str] = []
        for clan_id, points in ranked:
            clan = registry.find_by_id(clan_id)
            if clan is None:
                continue
            if not lines:
                lines.append("Code=1\r")
            lines.append(
                f"CIMG={registry.mark_number(clan)}\r"
                f"CName={clan.name}\rCPoint={points}\r"
                f"CRegistDay={self._clan_day(clan.register_time)}\r"
            )
        if not lines:
            return b"Code=0"
        return "".join(lines).encode("cp949", "replace")

    def _clan_page_member(self, args: dict[str, str]) -> bytes:
        registry = self.clan_registry
        rules = registry.rules
        actor = self._clan_actor(args)
        if actor is None:
            return b"Code=100\r"
        found = registry.find_member(actor)
        if found is None:
            return (
                "Code=0\rCMoney=%d\rCNFlag=0\rCLevel=%d\r"
                "CMinCnt=%d\rCRemoveDays=%d\r"
                % (
                    rules.make_money,
                    rules.make_level,
                    rules.min_count if registry.min_rule_on() else 0,
                    rules.remove_days,
                )
            ).encode("ascii")
        clan, member = found
        now = registry.clock()
        registry.update_min_state(clan, now)
        code = (
            2
            if member.rank == CLAN_RANK_OWNER
            else 5
            if member.rank == CLAN_RANK_VICE
            else 1
        )
        zang = (
            member.name
            if member.rank == CLAN_RANK_OWNER
            else clan.founder
        )
        if member.rank == CLAN_RANK_VICE:
            sub = member.name
        else:
            sub = next(
                (
                    other.name
                    for other in clan.members
                    if other.rank == CLAN_RANK_VICE
                ),
                "",
            )
        stats = 0 if clan.below_since else 1
        sec = (
            60
            if stats
            else 864000 - registry.seconds_left(clan, now)
        )
        lines = [
            f"Code={code}\r",
            f"CName={clan.name}\r",
            f"CNote={clan.note}\r",
            f"CZang={zang}\r",
        ]
        if sub:
            lines.append(f"CSubChip={sub}\r")
        lines.append(
            f"CStats={stats}\rCMCnt={len(clan.members)}\r"
            f"CIMG={registry.mark_number(clan)}\rCSec={sec}\r"
            f"CRegiD={self._clan_day(clan.register_time)}\r"
            "CLimitD=2099-12-31\rCDelActive=1\r"
        )
        lines.append(
            "CMinCnt=%d\rCRemoveDays=%d\r"
            % (
                rules.min_count if registry.min_rule_on() else 0,
                rules.remove_days,
            )
        )
        flag = self.sod_ledger.clan_flag(clan.clan_id, registry)
        lines.append(
            f"CPFlag=0\rCKFlag=0\rCMoney={clan.money}\r"
            f"CNFlag={flag}\r"
        )
        return "".join(lines).encode("cp949", "replace")

    def _clan_page_create(self, args: dict[str, str]) -> bytes:
        registry = self.clan_registry
        chname = args.get("chname", "")
        clname = args.get("clname", "")
        if (
            not chname
            or not clname
            or (
                self.state.character
                and chname.casefold() != self.state.character.casefold()
            )
        ):
            return b"Code=100\r"
        level = self.state.character_level or self._int_arg(
            args.get("lv")
        )
        code = registry.create(
            actor=chname,
            account=self.state.account or "",
            level=level,
            job_code=(
                self.state.player_info.job_code
                if self.state.player_info is not None
                else 0
            ),
            clan_name=clname,
            note=args.get("expl", ""),
        )
        if code == 1:
            self._notify_clan([chname])
            return (
                f"Code=1\rCMoney={registry.rules.make_money}\r"
            ).encode("ascii")
        if code in (2, 3):
            return f"Code={code}\rCMoney=0\r".encode("ascii")
        return b"Code=100\r"

    def _clan_page_invite(self, args: dict[str, str]) -> bytes:
        registry = self.clan_registry
        chname = args.get("chname", "")
        clname = args.get("clname", "")
        target = args.get("clwon", "")
        if not chname or not clname or not target:
            return b"Code=100\r"
        if (
            self.world_hub is not None
            and self.world_hub.find_by_name(target) is None
        ):
            return b"Code=0\r"
        code = registry.invite(
            actor=chname,
            clan_name=clname,
            target=target,
            target_account=args.get("clwonuserid", ""),
            target_job=self._int_arg(args.get("chtype")),
            target_level=self._int_arg(args.get("chlv")),
        )
        if code == 1:
            self._notify_clan([target])
        return f"Code={code}\r".encode("ascii")

    def _clan_page_members(self, args: dict[str, str]) -> bytes:
        registry = self.clan_registry
        asked = args.get("chname", "")
        actor = self._clan_actor(args)
        if actor is None:
            return b"Code=100\r"
        found = registry.find_member(actor)
        if found is None:
            return b"Code=0\r"
        clan, member = found
        if asked and asked.casefold() != actor.casefold():
            other = registry.find_member(asked)
            if other is None or other[0] is not clan:
                return b"Code=0\r"
        zang = (
            member.name
            if member.rank == CLAN_RANK_OWNER
            else clan.founder
        )
        text = f"Code=1\rCClanName={clan.name}\rCClanZang={zang}\r"
        vices = ",".join(
            other.name
            for other in clan.members
            if other.rank == CLAN_RANK_VICE
        )
        text += f"CVices={vices}\r"
        count = 0
        for rank in (CLAN_RANK_OWNER, CLAN_RANK_VICE, CLAN_RANK_MEMBER):
            for other in clan.members:
                if other.rank != rank:
                    continue
                if (
                    len(text.encode("cp949", "replace"))
                    + 6
                    + len(other.name.encode("cp949", "replace"))
                    + 1
                    >= 2000
                ):
                    break
                text += f"CMem={other.name}\r"
                count += 1
                if count >= 99:
                    break
        return text.encode("cp949", "replace")

    def _clan_ui_payload(
        self, character: str, message: str, open_window: bool
    ) -> bytes:
        registry = self.clan_registry
        rules = registry.rules
        now = registry.clock()
        payload: dict[str, object] = {
            "open": 1 if open_window else 0,
            "msg": message,
            "rules": {
                "makeLevel": rules.make_level,
                "makeMoney": rules.make_money,
                "min": rules.min_count if registry.min_rule_on() else 0,
                "days": rules.remove_days,
                "maxOwners": rules.max_owners,
                "maxVices": rules.max_vices,
                "maxMembers": rules.max_members,
                "markVice": 1 if rules.mark_vice else 0,
            },
        }
        found = registry.find_member(character) if character else None
        if found is None:
            payload["clan"] = None
            return json.dumps(
                payload, ensure_ascii=False, separators=(",", ":")
            ).encode("cp949", "replace")
        clan, me = found
        registry.update_min_state(clan, now)
        payload["me"] = {
            "name": me.name,
            "rank": me.rank,
            "founder": 1 if registry.is_founder(clan, me) else 0,
        }
        mark = registry.mark_number(clan)
        mark_data = registry.read_mark(mark)
        payload["clan"] = {
            "name": clan.name,
            "note": clan.note,
            "founder": clan.founder,
            "regi": self._clan_day(clan.register_time),
            "count": len(clan.members),
            "owners": clan.count_rank(CLAN_RANK_OWNER),
            "vices": clan.count_rank(CLAN_RANK_VICE),
            "left": (
                registry.seconds_left(clan, now)
                if clan.below_since
                else -1
            ),
            "mark": mark,
            "markB64": (
                base64.b64encode(mark_data).decode("ascii")
                if mark_data
                else ""
            ),
        }
        members = []
        for rank in (CLAN_RANK_OWNER, CLAN_RANK_VICE, CLAN_RANK_MEMBER):
            for member in clan.members:
                if member.rank != rank:
                    continue
                serial = (
                    self.world_hub.find_by_name(member.name)
                    if self.world_hub is not None
                    else None
                )
                level = member.level
                if serial is not None and self.world_hub is not None:
                    info = self.world_hub.member_info(serial)
                    if info is not None and info.level:
                        level = info.level
                members.append(
                    {
                        "n": member.name,
                        "h": member.name.encode(
                            "cp949", "replace"
                        ).hex(),
                        "r": rank,
                        "lv": level,
                        "j": member.job_code,
                        "on": 1 if serial is not None else 0,
                        "f": (
                            1
                            if registry.is_founder(clan, member)
                            else 0
                        ),
                    }
                )
        payload["members"] = members
        return json.dumps(
            payload, ensure_ascii=False, separators=(",", ":")
        ).encode("cp949", "replace")

    def _handle_clan_mark(self, packet: bytes) -> list[bytes]:
        parsed = parse_clan_mark(packet)
        if not is_valid_clan_mark_bmp(parsed.data):
            LOG.warning(
                "rejected clan mark length=%d packet_size=%d",
                parsed.length,
                parsed.size,
            )
            return []
        self.state.clan_mark = parsed.data
        character = self.state.character or ""
        if character and self.clan_registry.set_mark(
            character, parsed.data
        ):
            LOG.debug("clan mark accepted length=%d", parsed.length)
        else:
            LOG.warning("clan mark refused for %s", character or "?")
        return []

    def _handle_clan_ui(self, packet: bytes) -> list[bytes]:
        parsed = parse_clan_web(packet)
        self.state.clan_ui_request = parsed
        raw = parsed.data.split(b"\x00", 1)[0].strip()
        fields = raw.decode("cp949", "replace").split(None, 2)
        verb = fields[0].lower() if fields else ""
        name = self._hex_name(fields[1]) if len(fields) > 1 else ""
        rank_text = fields[2] if len(fields) > 2 else ""
        registry = self.clan_registry
        character = self.state.character or ""
        found = registry.find_member(character) if character else None
        members = tuple(m.name for m in found[0].members) if found else ()
        changed = False
        message = ""
        if verb not in ("", "list"):
            if found is None:
                message = "You are not in a clan."
            elif verb == "rank" and name:
                rank = max(
                    CLAN_RANK_MEMBER,
                    min(CLAN_RANK_OWNER, self._int_arg(rank_text)),
                )
                _code, refusal = registry.set_rank(
                    character, name, rank
                )
                changed = _code == 1
                message = refusal or (
                    f"{name} is now {CLAN_RANK_NAMES[rank]}."
                )
            elif verb == "kick" and name:
                code, _removed, _refused = registry.kick(
                    character, found[0].name, [name]
                )
                changed = code == 1
                message = (
                    f"{name} has been removed from the clan."
                    if code == 1
                    else f"{name} was not removed: only the founder "
                    "removes owners, and only owners remove vice "
                    "leaders."
                )
            elif verb == "leave":
                clan_name = found[0].name
                code = registry.leave(character, clan_name)
                changed = code == 1
                if code == 1:
                    message = f"You have left clan [{clan_name}]."
                elif code == 4:
                    message = (
                        "The founder can't leave the clan: disband it "
                        "instead."
                    )
                else:
                    message = "You could not leave the clan."
            elif verb == "disband":
                founder = registry.is_founder(found[0], found[1])
                clan_name = found[0].name
                code = registry.disband(character, clan_name)
                changed = code == 1
                if code == 1:
                    message = (
                        f"Clan [{clan_name}] has been disbanded."
                        if founder
                        else f"You have left clan [{clan_name}] "
                        "(only its founder can disband it)."
                    )
                else:
                    message = "Only the clan's owners can do that."
        if changed:
            self._notify_clan((*members, name))
        payload = self._clan_ui_payload(
            character, message, parsed.req_id == 0
        )
        LOG.debug(
            "clan ui req_id=%d verb=%s name=%s len=%d reply=%d",
            parsed.req_id,
            verb,
            name,
            parsed.length,
            len(payload),
        )
        return pack_clan_web_parts(
            SM_TRANSCODE_CLAN_UIREPLY, parsed.req_id, payload
        )

    def _handle_clan_command(
        self, message: bytes
    ) -> list[bytes] | None:
        try:
            text = message.decode("utf-8").strip()
        except UnicodeDecodeError:
            text = message.decode("cp949", "replace").strip()
        if not text.casefold().startswith("/clan"):
            return None
        rest = text[5:]
        if rest and rest[0] != " ":
            return None
        parts = rest.split(None, 1)
        sub = parts[0].lower() if parts else ""
        arg = parts[1].strip() if len(parts) > 1 else ""
        registry = self.clan_registry
        character = self.state.character or ""
        replies: list[bytes] = []
        if sub in ("owner", "vice", "member") and arg:
            rank = {
                "owner": CLAN_RANK_OWNER,
                "vice": CLAN_RANK_VICE,
                "member": CLAN_RANK_MEMBER,
            }[sub]
            _code, refusal = registry.set_rank(
                character, arg, rank
            )
            if _code == 1:
                self._notify_clan([arg])
            replies.append(
                pack_server_chat_message(
                    refusal
                    or f"{arg} is now {CLAN_RANK_NAMES[rank]}."
                )
            )
        elif sub == "list":
            found = registry.find_member(character)
            if found is None:
                replies.append(
                    pack_server_chat_message("You are not in a clan.")
                )
            else:
                clan = found[0]
                replies.append(
                    pack_server_chat_message(
                        f"Clan [{clan.name}]: {len(clan.members)} "
                        f"in all, founder {clan.founder}"
                    )
                )
                for rank in (CLAN_RANK_OWNER, CLAN_RANK_VICE):
                    names = " ".join(
                        member.name
                        for member in clan.members
                        if member.rank == rank
                    )
                    replies.append(
                        pack_server_chat_message(
                            f"{CLAN_RANK_NAMES[rank]}s: {names}"
                        )
                    )
        else:
            replies.append(
                pack_server_chat_message(
                    "Clan: /clan list | /clan owner Name | "
                    "/clan vice Name | /clan member Name"
                )
            )
        return replies

    # -- records -----------------------------------------------------------

    def _handle_get_record(self, packet: bytes) -> list[bytes]:
        command = unpack_char_command(packet)
        if not self.state.authenticated or not self.state.account:
            return []
        if not self._client_check_allowed(command.wparam):
            LOG.warning(
                "client checksum rejected serial=%d name=%s",
                command.wparam,
                command.name,
            )
        stored = self.storage.account_character_name(
            self.state.account, command.name
        )
        if stored is None or not validate_character_name(stored):
            return [self._fail_record_data(command)]
        if self.state.character and self.state.character != stored:
            self.state.admin_login_pending = False
            self.state.admin_login_authenticated = False
            self.cleanup_party()
            self.cleanup_trade()
            self.state.inventory.reset()
            self.state.dialogue.reset()
            self.state.greeted_npcs.clear()
            self.state.last_shop_purchase = None
            self.state.last_move_position = None
            self.state.last_move_time = 0.0
            self.state.last_move_area = 0
        self.state.character = stored
        record = self.storage.load_character_record(
            self.state.account, command.name
        )
        if record is None:
            return [self._fail_record_data(command)]
        try:
            self._remember_character_header(parse_record_header(record))
        except ProtocolError:
            pass
        self._load_premium_buffs(record)
        self._check_record_skills(record)
        self._remember_record_items(record)
        saved_quests = self.storage.load_quest_state(stored)
        if saved_quests is None:
            self.state.quests.reset()
        else:
            self.state.quests.load_state(saved_quests)
        self._load_currency()
        self.assembler.reset()
        return [chunk.to_bytes() for chunk in record_chunks(record)]

    def _handle_record_data(self, packet: bytes) -> list[bytes]:
        if not self.state.authenticated or not self.state.account:
            return []
        try:
            chunk = unpack_record_chunk(packet)
            complete = self.assembler.feed(chunk)
        except ProtocolError:
            self.assembler.reset()
            return [self._record_result(False)]

        if complete is None:
            return []

        try:
            header = parse_record_header(complete)
        except ProtocolError:
            self.assembler.reset()
            return [self._record_result(False)]

        if header.size <= 0 or header.size > TRANS_RECORD_DATA_SIZE:
            return [self._record_result(False)]
        if not self.state.character:
            return [self._record_result(False)]
        if header.name != self.state.character:
            return [self._record_result(False)]
        if not validate_character_name(header.name):
            return [self._record_result(False)]

        payload = bytearray(complete)
        now = self.clock()
        self._sync_premium_buffs(now)
        set_record_save_time(payload, now & 0x7FFFFFFF)
        try:
            write_record_premium_buffs(
                payload, self._premium_buff_record(now)
            )
        except ProtocolError as error:
            LOG.warning("record premium buffs not saved: %s", error)
        if not self.storage.save_record(header.name, bytes(payload)):
            return [self._record_result(False)]
        self._log_thrown_items(bytes(payload))
        self._remember_character_header(header)
        self._check_record_skills(bytes(payload))
        self._remember_record_items(bytes(payload))
        self.storage.save_quest_state(
            header.name, self.state.quests.to_state()
        )
        return [self._record_result(True), *self._level_catch_up(bytes(payload))]

    def _level_catch_up(self, record: bytes) -> list[bytes]:
        """Turn experience the client is sitting on into levels.

        The client's AddExp raises one level per call, so a big grant (/expup)
        stays stuck. An ADDEXP of zero is one more call; the client only levels
        while its experience still reaches the next level, so extra ones do
        nothing. The packet must name another entity the client knows (never
        the player), so it names a nearby one.
        """
        level, low, next_exp, high = (
            struct.unpack_from("<i", record, offset)[0]
            for offset in (
                CHAR_LEVEL_OFFSET,
                CHAR_EXP_OFFSET,
                CHAR_NEXT_EXP_OFFSET,
                CHAR_EXP_HIGH_OFFSET,
            )
        )
        experience = (high << 32) | (low & 0xFFFFFFFF)
        if not 0 < next_exp <= experience or level >= CLIENT_LEVEL_MAX:
            return []
        near = self._npc_world().nearby(self.state.world_position, TALK_RADIUS)
        if not near:
            return []
        here = self.state.world_position
        serial = min(
            near,
            key=lambda npc: sum((a - b) ** 2 for a, b in zip(npc.position, here)),
        ).serial
        packet = pack_command(
            SM_TRANSCODE_ADDEXP,
            wparam=0,
            lparam=serial,
            sparam=to_signed32((serial * 13 * 2002) & 0xFFFFFFFF),
            eparam=_exp_guard(serial * 13 * 2002),
        )
        # ponytail: at most 50 per save; the next save continues from there.
        return [packet] * min(50, CLIENT_LEVEL_MAX - level)

    @staticmethod
    def _record_weight(items: tuple[RecordItem, ...]) -> int:
        total = 0
        for item in items:
            if item_category(item.code) == "potion":
                total += max(1, item.item_count)
            else:
                total += item.weight
        return total

    def record_item_loss(
        self,
        source: str,
        item: ItemSnapshot,
        *,
        reason: str = "",
        npc_name: str = "",
        dedupe: bool = True,
    ) -> RecoveryRecord | None:
        if self.recovery_log is None:
            return None
        identity = (source, item.code, item.head, item.checksum)
        if dedupe and self.recovery_log.known(identity):
            return None
        return self.recovery_log.record(
            RecoveryRecord(
                serial=self.recovery_log.new_serial(),
                audit_id=uuid.uuid4().hex,
                source=source,
                item=item,
                account=self.state.account or "",
                character=self.state.character or "",
                timestamp=self.clock(),
                spot=self.state.world_position,
                area=self.state.world_area,
                npc_name=npc_name,
                reason=reason,
            )
        )

    def _snapshot_record_item(self, item: RecordItem) -> ItemSnapshot:
        return ItemSnapshot(
            code=item.code,
            head=item.head,
            checksum=item.checksum,
            count=item.item_count,
            name=item.name,
            price=item.price,
            weight=item.weight,
            position=item.position,
            info=(
                base64.b64encode(item.info).decode("ascii")
                if item.info
                else ""
            ),
        )

    def _snapshot_shop_entry(self, entry: ShopEntry) -> ItemSnapshot:
        requirement = (
            self.item_requirements.get(entry.code)
            if self.item_requirements is not None
            else None
        )
        return ItemSnapshot(
            code=entry.code,
            head=entry.head,
            checksum=entry.checksum,
            count=entry.count,
            name=requirement.name if requirement is not None else "",
            price=requirement.price if requirement is not None else 0,
            weight=requirement.weight if requirement is not None else 0,
        )

    def _log_thrown_items(self, record: bytes) -> None:
        if self.recovery_log is None:
            return
        try:
            thrown = parse_throw_items(record)
        except ProtocolError as error:
            LOG.warning("invalid thrown items: %s", error)
            return
        if not thrown:
            return
        known: dict[tuple[int, int, int], ItemSnapshot] = {}
        for item in self.state.record_items:
            known[(item.code, item.head, item.checksum)] = (
                self._snapshot_record_item(item)
            )
        for entry in self.state.shop_ledger.entries:
            known[(entry.code, entry.head, entry.checksum)] = (
                self._snapshot_shop_entry(entry)
            )
        for item in thrown:
            key = (item.code, item.head, item.checksum)
            snapshot = known.get(key)
            if snapshot is None:
                requirement = (
                    self.item_requirements.get(item.code)
                    if self.item_requirements is not None
                    else None
                )
                snapshot = ItemSnapshot(
                    code=item.code,
                    head=item.head,
                    checksum=item.checksum,
                    name=(
                        requirement.name
                        if requirement is not None
                        else ""
                    ),
                    price=(
                        requirement.price
                        if requirement is not None
                        else 0
                    ),
                    weight=(
                        requirement.weight
                        if requirement is not None
                        else 0
                    ),
                )
            self.record_item_loss(
                "thrown",
                snapshot,
                reason="item no bloco de descartados do record",
            )

    def _remember_record_items(self, record: bytes) -> None:
        try:
            items = parse_record_items(record)
        except ProtocolError as error:
            LOG.warning("invalid record items: %s", error)
            items = ()
        self.state.record_items = items
        self.state.shop_ledger.reset()
        self.state.shop_ledger.max_slots = max(
            0, SHOP_SLOT_MAX - len(items)
        )
        if items:
            self.state.weight = self._record_weight(items)
        issues = []
        for item in items:
            slot = item.position & 0xFF
            if item.code and slot in EQUIPMENT_SLOTS:
                issues.extend(
                    self.item_requirements.check(
                        item.code,
                        self.state.character_level,
                        self.state.character_job,
                        self.state.character_stats,
                    )
                )
        self.state.equipment_issues = tuple(dict.fromkeys(issues))

    def _record_item_count(self, code: int) -> int:
        return sum(
            item.item_count
            for item in self.state.record_items
            if item.code == code
        )

    def _find_item_snapshot(self, code: int) -> ItemSnapshot | None:
        for item in self.state.record_items:
            if item.code == code:
                return self._snapshot_record_item(item)
        for entry in self.state.shop_ledger.entries:
            if entry.code == code:
                return self._snapshot_shop_entry(entry)
        for item in self.state.inventory.snapshot():
            if item.code != code:
                continue
            requirement = (
                self.item_requirements.get(code)
                if self.item_requirements is not None
                else None
            )
            return ItemSnapshot(
                code=code,
                position=item.position,
                count=1,
                name=requirement.name if requirement is not None else "",
                price=requirement.price if requirement is not None else 0,
                weight=requirement.weight if requirement is not None else 0,
            )
        return None

    def _consume_quest_item(self, code: int) -> bool:
        snapshot = self._find_item_snapshot(code)
        consumed = self._consume_item(code)
        if consumed and snapshot is not None:
            self.record_item_loss(
                "quest",
                replace(snapshot, count=1),
                reason=f"item entregue na quest 0x{code:08x}",
                dedupe=False,
            )
        return consumed

    def _consume_item(
        self, code: int, head: int = 0, checksum: int = 0
    ) -> bool:
        requirement = self.item_requirements.get(code)
        catalog_weight = requirement.weight if requirement is not None else 0
        consumed = self.state.inventory.consume(code) is not None
        consumed_weight = catalog_weight if consumed else 0
        if not consumed:
            items = list(self.state.record_items)
            for index, item in enumerate(items):
                if item.code != code:
                    continue
                if head and item.head != head:
                    continue
                if checksum and item.checksum != checksum:
                    continue
                consumed_weight = (
                    1
                    if item_category(code) == "potion"
                    else item.weight
                )
                if item.item_count > 1:
                    items[index] = replace(
                        item, item_count=item.item_count - 1
                    )
                else:
                    del items[index]
                self.state.record_items = tuple(items)
                consumed = True
                break
        if not consumed:
            if head or checksum:
                consumed = self.state.shop_ledger.remove_matching(
                    code, head, checksum
                )
            else:
                consumed = self.state.shop_ledger.remove(code)
            if consumed:
                consumed_weight = catalog_weight
        if consumed_weight:
            self.state.weight = max(
                0, self.state.weight - consumed_weight
            )
        return consumed

    def _release_sold_item(
        self, code: int, head: int, checksum: int, catalog_weight: int
    ) -> int | None:
        if self.state.shop_ledger.remove_matching(code, head, checksum):
            return catalog_weight
        items = list(self.state.record_items)
        for index, item in enumerate(items):
            if (
                item.code == code
                and item.head == head
                and item.checksum == checksum
            ):
                del items[index]
                self.state.record_items = tuple(items)
                return (
                    1
                    if item_category(code) == "potion"
                    else item.weight
                )
        if any(entry.code == code for entry in self.state.shop_ledger.entries):
            return None
        if any(item.code == code for item in self.state.record_items):
            return None
        if self.state.inventory.consume(code) is not None:
            return catalog_weight
        return None

    def _check_record_skills(self, record: bytes) -> None:
        try:
            skills = parse_record_skills(record)
        except ProtocolError as error:
            LOG.warning("invalid skill block: %s", error)
            self.state.skill_issues = ()
            return
        level_quest_log = 0
        if len(record) >= SAVE_LEVEL_QUEST_LOG_OFFSET + 4:
            level_quest_log = struct.unpack_from(
                "<I", record, SAVE_LEVEL_QUEST_LOG_OFFSET
            )[0]
        issues = skill_point_issues(
            self.state.character_level, skills, level_quest_log
        )
        self.state.skill_issues = issues
        if issues:
            LOG.warning(
                "skill point issues character=%s level=%d issues=%s",
                self.state.character or "",
                self.state.character_level,
                "; ".join(issues),
            )

    def _is_city_area(self, area: int) -> bool:
        catalog = self._npc_world().catalog
        if not catalog:
            return False
        return not any(
            definition.monster and definition.area == area
            for definition in catalog
        )

    def _premium_blessing(self, kind: str, now: int):
        if kind == "beginner":
            remaining = self.state.beginner_buff_remaining
            info = self.state.beginner_buff_info
            hpmp = self.state.beginner_buff_hpmp
            absorb = self.state.beginner_buff_absorb
        else:
            remaining = self.state.xmas_hat_remaining
            info = self.state.xmas_hat_info
            hpmp = self.state.xmas_hat_hpmp
            absorb = self.state.xmas_hat_absorb
        if remaining <= 0:
            return None
        return blessing_from_fields(
            kind,
            end_time=int(now) + int(remaining),
            info=info,
            hp_mp=hpmp,
            absorb=absorb,
        )

    def _sync_premium_buffs(self, now: int | None = None) -> None:
        if now is None:
            now = self.clock()
        now = int(now)
        state = self.state
        if state.premium_last_sync <= 0 or state.premium_last_sync > now:
            state.premium_last_sync = now
        elapsed = now - state.premium_last_sync
        if elapsed > 0:
            last_hit = state.last_monster_hit_time
            limit = now
            if last_hit > 0:
                limit = min(now, last_hit + COMBAT_PAUSE_SECONDS)
            countable = max(0, limit - state.premium_last_sync)
            if countable:
                if state.beginner_buff_running and state.beginner_buff_remaining > 0:
                    state.beginner_buff_remaining = max(
                        0, state.beginner_buff_remaining - countable
                    )
                if state.xmas_hat_running and state.xmas_hat_remaining > 0:
                    state.xmas_hat_remaining = max(
                        0, state.xmas_hat_remaining - countable
                    )
            state.premium_last_sync = now
        in_city = self._is_city_area(state.world_area)
        window = combat_window_open(state.last_monster_hit_time, now)
        state.beginner_buff_running = (
            state.beginner_buff_remaining > 0
            and not state.beginner_buff_manual_pause
            and not in_city
            and window
        )
        state.xmas_hat_running = (
            state.xmas_hat_remaining > 0
            and not state.xmas_hat_manual_pause
            and not in_city
            and window
        )

    def _register_monster_hit(self, now: int) -> list[bytes]:
        state = self.state
        previous = (
            state.beginner_buff_running,
            state.xmas_hat_running,
        )
        self._sync_premium_buffs(now)
        state.last_monster_hit_time = int(now)
        self._sync_premium_buffs(now)
        packets: list[bytes] = []
        if state.beginner_buff_remaining > 0 and (
            previous[0] != state.beginner_buff_running
        ):
            packets.append(
                self._buff_state_packet(
                    SM_TRANSCODE_BEGINNER_BUFF, "beginner", now
                )
            )
        if state.xmas_hat_remaining > 0 and (
            previous[1] != state.xmas_hat_running
        ):
            packets.append(
                self._buff_state_packet(
                    SM_TRANSCODE_XMAS_HAT, "xmas", now
                )
            )
        return packets

    def _premium_exp_bonus(self, now: int) -> int:
        self._sync_premium_buffs(now)
        return bonus_exp_percent(
            self._premium_blessing("beginner", now),
            self._premium_blessing("xmas", now),
            now,
        )

    def _premium_drop_bonus(self, now: int) -> int:
        self._sync_premium_buffs(now)
        return bonus_drop_percent(
            self._premium_blessing("beginner", now),
            self._premium_blessing("xmas", now),
            now,
        )

    def _premium_buff_record(self, now: int) -> RecordPremiumBuffs:
        self._sync_premium_buffs(now)
        state = self.state
        beginner_active = state.beginner_buff_remaining > 0
        xmas_active = state.xmas_hat_remaining > 0
        return RecordPremiumBuffs(
            beginner_time=(
                (int(now) + state.beginner_buff_remaining) & 0xFFFFFFFF
                if beginner_active
                else 0
            ),
            beginner_info=(
                state.beginner_buff_info if beginner_active else 0
            ),
            beginner_hpmp=(
                state.beginner_buff_hpmp if beginner_active else 0
            ),
            beginner_absorb=(
                state.beginner_buff_absorb if beginner_active else 0
            ),
            beginner_day=state.beginner_buff_day & 0xFFFFFFFF,
            xmas_time=(
                (int(now) + state.xmas_hat_remaining) & 0xFFFFFFFF
                if xmas_active
                else 0
            ),
            xmas_info=state.xmas_hat_info if xmas_active else 0,
            xmas_hpmp=state.xmas_hat_hpmp if xmas_active else 0,
            xmas_absorb=state.xmas_hat_absorb if xmas_active else 0,
        )

    def _load_premium_buffs(self, record: bytes) -> None:
        try:
            parsed = parse_record_premium_buffs(record)
        except ProtocolError as error:
            LOG.warning("invalid premium buff block: %s", error)
            parsed = RecordPremiumBuffs()
        try:
            save_time = parse_record_header(record).save_time
        except ProtocolError:
            save_time = 0
        now = self.clock()
        reference = save_time if save_time > 0 else now
        day = parsed.beginner_day
        self.state.beginner_buff_day = day
        beginner_remaining = (
            max(0, parsed.beginner_time - reference)
            if parsed.beginner_time > 0
            else 0
        )
        if beginner_remaining > 0:
            self.state.beginner_buff_remaining = beginner_remaining
            self.state.beginner_buff_info = parsed.beginner_info
            self.state.beginner_buff_hpmp = parsed.beginner_hpmp
            self.state.beginner_buff_absorb = parsed.beginner_absorb
        else:
            self.state.beginner_buff_remaining = 0
            self.state.beginner_buff_info = 0
            self.state.beginner_buff_hpmp = 0
            self.state.beginner_buff_absorb = 0
        xmas_remaining = (
            max(0, parsed.xmas_time - reference)
            if parsed.xmas_time > 0
            else 0
        )
        if xmas_remaining > 0:
            self.state.xmas_hat_remaining = xmas_remaining
            self.state.xmas_hat_info = parsed.xmas_info
            self.state.xmas_hat_hpmp = parsed.xmas_hpmp
            self.state.xmas_hat_absorb = parsed.xmas_absorb
        else:
            self.state.xmas_hat_remaining = 0
            self.state.xmas_hat_info = 0
            self.state.xmas_hat_hpmp = 0
            self.state.xmas_hat_absorb = 0
        self.state.beginner_buff_manual_pause = False
        self.state.xmas_hat_manual_pause = False
        self.state.beginner_buff_running = False
        self.state.xmas_hat_running = False
        self.state.last_monster_hit_time = 0
        self.state.premium_last_sync = now

    def _persist_premium_state(
        self, *, include_items: bool = False, include_weight: bool = False
    ) -> bool:
        if not self.state.character:
            return False
        raw = self.storage.load_named_record(self.state.character)
        if raw is None:
            return False
        now = self.clock()
        self._sync_premium_buffs(now)
        try:
            header = parse_record_header(raw)
            payload = bytearray(raw)
            if include_items:
                payload = bytearray(
                    replace_record_items(
                        bytes(payload), self.state.record_items
                    )
                )
            if include_weight:
                struct.pack_into(
                    "<2H",
                    payload,
                    CHAR_WEIGHT_OFFSET,
                    max(0, self.state.weight) & 0xFFFF,
                    max(0, header.weight_max) & 0xFFFF,
                )
            write_record_premium_buffs(
                payload, self._premium_buff_record(now)
            )
            set_record_save_time(payload, now & 0x7FFFFFFF)
        except (ProtocolError, ValueError) as error:
            LOG.warning("premium state save failed: %s", error)
            return False
        if not self.storage.save_record(self.state.character, bytes(payload)):
            LOG.warning("premium state save failed: record rejected")
            return False
        return True

    def _apply_beginner_blessing(self, blessing, day_word: int) -> None:
        self.state.beginner_buff_day = day_word & 0xFFFFFFFF
        self.state.beginner_buff_remaining = int(blessing.minutes) * 60
        self.state.beginner_buff_info = blessing.info_word
        self.state.beginner_buff_hpmp = blessing.hp_mp_word
        self.state.beginner_buff_absorb = blessing.absorb_word
        self.state.beginner_buff_manual_pause = False
        self.state.beginner_buff_running = False

    def _apply_xmas_blessing(self, blessing) -> None:
        self.state.xmas_hat_remaining = int(blessing.minutes) * 60
        self.state.xmas_hat_info = blessing.info_word
        self.state.xmas_hat_hpmp = blessing.hp_mp_word
        self.state.xmas_hat_absorb = blessing.absorb_word
        self.state.xmas_hat_manual_pause = False
        self.state.xmas_hat_running = False

    def _buff_state_packet(self, code: int, kind: str, now: int) -> bytes:
        state = self.state
        if kind == "beginner":
            remaining = state.beginner_buff_remaining
            info = state.beginner_buff_info
            hpmp = state.beginner_buff_hpmp
            absorb = state.beginner_buff_absorb
        else:
            remaining = state.xmas_hat_remaining
            info = state.xmas_hat_info
            hpmp = state.xmas_hat_hpmp
            absorb = state.xmas_hat_absorb
        active = remaining > 0
        return pack_command(
            code,
            wparam=remaining if active else 0,
            lparam=info if active else 0,
            sparam=hpmp if active else 0,
            eparam=absorb if active else 0,
        )

    def _buff_packet(self, code: int, blessing, now: int) -> bytes:
        seconds, info, hpmp, absorb = buff_command_values(blessing, now)
        return pack_command(
            code,
            wparam=seconds,
            lparam=info,
            sparam=hpmp,
            eparam=absorb,
        )

    def premium_buff_status(self, now: int | None = None) -> dict[str, object]:
        if now is None:
            now = self.clock()
        self._sync_premium_buffs(now)
        state = self.state
        in_city = self._is_city_area(state.world_area)
        last_hit = state.last_monster_hit_time
        beginner = buff_status_payload(
            "beginner",
            remaining=state.beginner_buff_remaining,
            info=state.beginner_buff_info,
            hp_mp=state.beginner_buff_hpmp,
            absorb=state.beginner_buff_absorb,
            manual_pause=state.beginner_buff_manual_pause,
            in_city=in_city,
            last_monster_hit_time=last_hit,
            now=now,
        )
        xmas = buff_status_payload(
            "xmas",
            remaining=state.xmas_hat_remaining,
            info=state.xmas_hat_info,
            hp_mp=state.xmas_hat_hpmp,
            absorb=state.xmas_hat_absorb,
            manual_pause=state.xmas_hat_manual_pause,
            in_city=in_city,
            last_monster_hit_time=last_hit,
            now=now,
        )
        return {
            "in_city": in_city,
            "last_monster_hit_time": last_hit,
            "combat_window_open": combat_window_open(last_hit, now),
            "pause_seconds": COMBAT_PAUSE_SECONDS,
            "beginner": beginner,
            "xmas": xmas,
            "remaining_seconds": max(
                int(beginner["remaining_seconds"]),
                int(xmas["remaining_seconds"]),
            ),
        }

    def set_premium_buff_paused(
        self, kind: str, paused: bool, now: int | None = None
    ) -> dict[str, object]:
        if kind not in ("beginner", "xmas"):
            raise ValueError("kind must be beginner or xmas")
        if now is None:
            now = self.clock()
        self._sync_premium_buffs(now)
        if kind == "beginner":
            if self.state.beginner_buff_remaining <= 0:
                raise ValueError("beginner buff is not active")
            self.state.beginner_buff_manual_pause = bool(paused)
        else:
            if self.state.xmas_hat_remaining <= 0:
                raise ValueError("xmas buff is not active")
            self.state.xmas_hat_manual_pause = bool(paused)
        self._sync_premium_buffs(now)
        self._persist_premium_state()
        return self.premium_buff_status(now)

    def _interact_npc_by_attack(self, target) -> list[bytes]:
        now = self.monotonic()
        # Debounce repeats on the same NPC only: a click on another one must open.
        if (
            target.serial == self.state.last_npc_interact_serial
            and now - self.state.last_npc_interact_time <= 1.5
        ):
            return []
        self.state.last_npc_interact_time = now
        self.state.last_npc_interact_serial = target.serial
        npc = target.definition
        if npc.event_code == BEGINNER_BUFF_EVENT_CODE:
            return self._beginner_buff_visit(target)
        # Same order as the C++ server (Svr_Damge.cpp, "NPC" branch). Mixing,
        # aging, smelting, etc. stay closed: this server does not handle the
        # packets those windows send, so opening them could lose items.
        dialogue = self.state.dialogue
        dialogue.npc_serial = target.serial
        dialogue.shop_serial = target.serial if npc.shop_items else None
        replies: list[bytes] = []
        if npc.messages:
            message = self.rng.choice(npc.messages)
            raw = message.encode("ascii", "replace")[:255]
            replies.append(pack_npc_message(target, raw))
        replies.extend(self._shop_item_packets(target))
        if npc.name == ITEM_DISTRIBUTOR_NAME:
            replies.extend(self._post_offer())
        if npc.skill_menu >= 0:
            replies.append(
                pack_command(SM_TRANSCODE_SKILL_MENU, wparam=npc.skill_menu)
            )
        if npc.warehouse:
            replies.append(pack_command(SM_TRANSCODE_OPEN_WAREHOUSE))
        if npc.clan_menu:
            replies.append(pack_command(SM_TRANSCODE_OPEN_CLANMENU))
        return replies

    def _beginner_buff_visit(self, npc) -> list[bytes]:
        now = self.clock()
        self._sync_premium_buffs(now)
        visit = beginner_visit(
            self.state.character_level,
            self.state.beginner_buff_day,
            now,
        )
        if visit.status == "level":
            return [
                pack_npc_message(
                    npc,
                    "You have grown strong, adventurer. "
                    "You no longer need my blessing.",
                )
            ]
        if visit.status == "already":
            return [
                pack_npc_message(
                    npc,
                    "I have already blessed you today. "
                    "Come back tomorrow!",
                )
            ]
        blessing = visit.blessing
        assert blessing is not None
        self._apply_beginner_blessing(blessing, visit.day_word)
        self._sync_premium_buffs(now)
        self._persist_premium_state()
        message = (
            f"{blessing.helper_name}'s {blessing.tier_name} blessing is upon "
            f"you for {blessing.minutes} minutes. Visit me again tomorrow!"
        )
        return [
            self._buff_state_packet(
                SM_TRANSCODE_BEGINNER_BUFF, "beginner", now
            ),
            pack_npc_message(npc, message),
        ]

    def _use_xmas_hat(self) -> list[bytes]:
        now = self.clock()
        self._sync_premium_buffs(now)
        blessing = xmas_hat_blessing(
            self.state.character_level or 1, now
        )
        self._apply_xmas_blessing(blessing)
        self._sync_premium_buffs(now)
        self._persist_premium_state()
        message = (
            f"> Ho ho ho! The Santa Hat gives you "
            f"{blessing.helper_name}'s {blessing.tier_name} blessing "
            "for 24 hours."
        )
        return [
            self._buff_state_packet(SM_TRANSCODE_XMAS_HAT, "xmas", now),
            pack_whisper_message(0, message),
        ]

    def _bonus_drop_roll(
        self, result, replies: list[bytes], recipients
    ) -> None:
        groups = result.definition.drop_groups
        if groups:
            group = groups[self.rng.randrange(len(groups))]
            drop = group.roll(self.rng)
            if drop is None:
                return
            if drop.money:
                packet = self._grant_money_drop(
                    result, drop.money, recipients
                )
                if packet is not None:
                    replies.append(packet)
                return
            self._grant_monster_drop(
                result, drop.code, 1, recipients
            )
            return
        entries = result.definition.drops
        if not entries:
            return
        entry = entries[self.rng.randrange(len(entries))]
        count = entry.roll(self.rng)
        if count > 0:
            self._grant_monster_drop(
                result, entry.code, count, recipients
            )

    def _drop_santa_hat(self, result, replies: list[bytes]) -> None:
        requirement = self.item_requirements.get(XMAS_HAT_ITEM_CODE)
        if requirement is None or self.drop_ledger is None:
            return
        head = (
            self.drop_ledger.new_serial()
            if self.drop_ledger is not None
            else 0
        )
        info = item_info_from_requirement(requirement, head=head)
        info.seal(head)
        self.ground_items.add(
            info.to_bytes(),
            XMAS_HAT_ITEM_CODE,
            requirement.name or requirement.code_name,
            result.position[0],
            result.position[1],
            result.position[2],
            owner=self.state.character or "",
        )
        self._audit_provenance(
            source="drop",
            item_code=XMAS_HAT_ITEM_CODE,
            item_name=requirement.name or requirement.code_name,
            item_head=head,
            count=1,
            value=requirement.price,
            delivered=False,
            mob_name=result.definition.name,
            mob_serial=result.serial,
            spot=result.position,
        )
        self._refresh_ground_items(replies, force=True)

    def _remember_character_header(self, header) -> None:
        self.state.character_level = header.level
        self.state.character_job = header.job_code
        self.state.prestige = PrestigeState()
        if (
            self.prestige_ledger is not None
            and self.state.character
        ):
            if header.level < 0 or header.level > LEVEL_MAX:
                LOG.warning(
                    "character level out of range character=%s level=%d "
                    "max=%d",
                    self.state.character,
                    header.level,
                    LEVEL_MAX,
                )
            self.prestige_ledger.observe(
                self.state.character, header.level
            )
            self.state.prestige = self.prestige_ledger.load(
                self.state.character
            )
        self.state.character_stats = {
            "strength": header.strength,
            "spirit": header.spirit,
            "talent": header.talent,
            "dexterity": header.dexterity,
            "health": header.health,
        }
        self.state.life = header.life
        self.state.life_max = header.life_max
        self.state.mana = header.mana
        self.state.mana_max = header.mana_max
        self.state.stamina = header.stamina
        self.state.stamina_max = header.stamina_max
        self.state.weight = header.weight
        self.state.weight_max = header.weight_max
        self.state.potion_space = header.potion_space
        self.state.character_money = header.money
        if self.world_hub is not None and self.state.object_serial:
            self.world_hub.update_life(
                self.state.object_serial,
                self.state.life,
                self.state.life_max,
            )


__all__ = ["GameProtocol", "SessionState"]
