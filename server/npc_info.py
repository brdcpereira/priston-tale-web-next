"""Leitura das definições legadas de monstros (``*.inf``).

O catálogo do servidor usa :class:`~server.world.NpcDefinition`; este módulo
converte os campos do ``.inf`` que têm equivalente direto:

- ``*속성`` (kind) -> ``monster``
- ``*모양파일`` (model) -> ``model_name``
- ``*Name``/``*이름`` -> ``name`` (o nome em inglês tem prioridade)
- ``*레벨`` -> ``level``
- ``*생명력`` -> ``life_max``
- ``*공격력`` -> ``attack_power`` (usa o maior valor quando é uma faixa)
- ``*방어력`` -> ``defence``
- ``*공격범위`` -> ``stop_distance``
- ``*시야`` -> ``aggro_radius``
- ``*이동속도`` -> ``move_speed``
- ``*경험치`` -> ``exp_reward``
- ``*리스폰시간``/``*리젠시간``/``*RespawnTime`` (opcional) -> ``respawn_seconds``

Campos sem equivalente (resistências, skills, ``*골드``) são ignorados por
enquanto. ``attack_interval`` fica 0: o ataque de monstros continua opt-in pelo
``world.json``. As linhas ``*아이템`` viram ``DropGroup`` (nomes resolvidos para
códigos; ``돈 min max`` vira faixa de dinheiro).

O mesmo formato serve para os scripts ``.npc``: :func:`parse_npc_script`
extrai nome, modelo, nível, itens de loja (``*무기판매``, ``*방어구판매``,
``*잡화판매``) e armazém (``*아이템보관``), resolvendo os nomes de item para
código numérico.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from .drops import CHANCE_MAX, DropGroup
from .item_requirements import item_code_from_name
from .world import NpcDefinition

KIND_KEY = "속성"
MODEL_KEY = "모양파일"
NAME_KEY = "이름"
NAME_EN_KEY = "Name"
LEVEL_KEY = "레벨"
LIFE_KEY = "생명력"
ATTACK_KEY = "공격력"
DEFENCE_KEY = "방어력"
RANGE_KEY = "공격범위"
SIGHT_KEY = "시야"
SPEED_KEY = "이동속도"
EXP_KEY = "경험치"
EVENT_CODE_KEY = "이벤트코드"
RESPAWN_TIME_KEYS = (
    "리스폰시간",
    "리젠시간",
    "재생시간",
    "부활시간",
    "RespawnTime",
    "RespawnSeconds",
)
ITEM_KEY = "아이템"
MONEY_TOKEN = "돈"
STORAGE_KEY = "아이템보관"
WEAPON_SALES_KEY = "무기판매"
ARMOR_SALES_KEY = "방어구판매"
MISC_SALES_KEY = "잡화판매"

SKILL_MASTER_KEY = "스킬수련"
CHANGE_JOB_KEY = "직업전환"
CLAN_KEY = "클랜기능"
CHAT_KEY = "대화"
CHAT_EN_KEY = "E_CHAT"
LINK_KEY = "연결파일"

MONSTER_KIND = "적"
STUN_KEYS = ("스턴율", "스턴률")
BOSS_KEY = "두목"
ABSORB_KEY = "흡수율"
RESIST_KEYS = {"resist_fire": "불", "resist_ice": "얼음", "resist_lightning": "번개"}


def tokenize_inf_line(line: str) -> list[str]:
    """Separa uma linha do ``.inf`` respeitando aspas e ``//`` fora delas."""
    tokens: list[str] = []
    current: list[str] = []
    quoted = False
    index = 0
    while index < len(line):
        char = line[index]
        if char == '"':
            quoted = not quoted
            index += 1
            continue
        if not quoted and line.startswith("//", index):
            break
        if not quoted and char.isspace():
            if current:
                tokens.append("".join(current))
                current = []
            index += 1
            continue
        current.append(char)
        index += 1
    if current:
        tokens.append("".join(current))
    return tokens


def parse_inf_entries(text: str) -> dict[str, list[list[str]]]:
    """Agrupa os valores de cada chave ``*`` preservando a ordem."""
    entries: dict[str, list[list[str]]] = {}
    for raw in text.splitlines():
        tokens = tokenize_inf_line(raw)
        if not tokens or not tokens[0].startswith("*"):
            continue
        entries.setdefault(tokens[0][1:], []).append(tokens[1:])
    return entries


def _first(
    entries: dict[str, list[list[str]]], key: str
) -> list[str]:
    values = entries.get(key)
    return values[0] if values else []


def _integers(tokens: list[str]) -> list[int]:
    numbers: list[int] = []
    for token in tokens:
        try:
            numbers.append(int(token.rstrip("%")))  # "5%"
        except ValueError:
            continue
    return numbers


def _integer(
    entries: dict[str, list[list[str]]], key: str, default: int = 0
) -> int:
    numbers = _integers(_first(entries, key))
    return numbers[0] if numbers else default


def _drop_groups(
    entries: dict[str, list[list[str]]],
) -> tuple[DropGroup, ...]:
    groups: list[DropGroup] = []
    for values in entries.get(ITEM_KEY, []):
        if not values:
            continue
        probability = _integers(values[:1])
        if not probability:
            continue
        chance = max(0, min(CHANCE_MAX, probability[0]))
        if len(values) > 1 and values[1] == MONEY_TOKEN:
            amounts = _integers(values[2:4])
            if not amounts:
                continue
            low = min(amounts)
            high = max(amounts)
            groups.append(
                DropGroup(
                    chance=chance, money_min=low, money_max=high
                )
            )
            continue
        codes: list[int] = []
        for token in values[1:]:
            code = item_code_from_name(token)
            if code is not None and code not in codes:
                codes.append(code)
        if codes:
            groups.append(DropGroup(chance=chance, items=tuple(codes)))
    return tuple(groups)


def _stun_percent(entries: dict[str, list[list[str]]]) -> int:
    """Chance of a hit reaction: bosses none, unstated 100 as the game does."""
    if BOSS_KEY in entries:
        return 0
    for key in STUN_KEYS:
        if key in entries:
            return _integer(entries, key, 100)
    return 100


def parse_monster_inf(text: str) -> NpcDefinition:
    """Converte o texto de um ``.inf`` de monstro em ``NpcDefinition``."""
    entries = parse_inf_entries(text)
    kind = _first(entries, KIND_KEY)
    name_en = " ".join(_first(entries, NAME_EN_KEY))
    name = name_en or " ".join(_first(entries, NAME_KEY))
    model = _first(entries, MODEL_KEY)
    attacks = _integers(_first(entries, ATTACK_KEY))
    respawn_seconds = 0
    for key in RESPAWN_TIME_KEYS:
        if key in entries:
            respawn_seconds = max(0, _integer(entries, key, 0))
            break
    return NpcDefinition(
        name=name or "Monster",
        model_name=model[0] if model else "",
        monster=not kind or kind[0] == MONSTER_KIND,
        level=_integer(entries, LEVEL_KEY, 1),
        life_max=_integer(entries, LIFE_KEY, 100),
        attack_power=max(attacks, default=0),
        defence=_integer(entries, DEFENCE_KEY, 0),
        stop_distance=_integer(entries, RANGE_KEY, 0),
        aggro_radius=_integer(entries, SIGHT_KEY, 0),
        move_speed=_integer(entries, SPEED_KEY, 0),
        exp_reward=_integer(entries, EXP_KEY, 0),
        event_code=_integer(entries, EVENT_CODE_KEY, 0),
        respawn_seconds=respawn_seconds,
        drop_groups=_drop_groups(entries),
        stun_percent=_stun_percent(entries),
        absorption=_integer(entries, ABSORB_KEY, 0),
        attack_power_min=min(attacks, default=0),
        **{
            name: _integer(entries, key, 0)
            for name, key in RESIST_KEYS.items()
        },
    )


def decode_inf(data: bytes, encoding: str | None = None) -> str:
    """Decodifica um ``.inf``; sem ``encoding`` tenta UTF-8 e depois CP949."""
    if encoding is not None:
        return data.decode(encoding)
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        return data.decode("cp949", errors="replace")


def load_monster_inf(
    path: str | Path, *, encoding: str | None = None
) -> NpcDefinition:
    """Lê um ``.inf`` do disco e devolve a definição do monstro."""
    return parse_monster_inf(
        decode_inf(Path(path).read_bytes(), encoding)
    )


def _messages(
    entries: dict[str, list[list[str]]], key: str
) -> tuple[str, ...]:
    lines = (" ".join(" ".join(v).split()) for v in entries.get(key, []))
    return tuple(line for line in lines if line)


def _linked_messages(path: Path, link: str) -> tuple[str, ...]:
    """Falas em inglês (``*E_CHAT``) do ``.zhoon`` ligado ao script."""
    wanted = link.replace("\\", "/").rsplit("/", 1)[-1].casefold()
    folder = path.parent / "name"
    if not wanted or not folder.is_dir():
        return ()
    for file in folder.iterdir():
        if file.name.casefold() == wanted:
            entries = parse_inf_entries(decode_inf(file.read_bytes()))
            return _messages(entries, CHAT_EN_KEY)
    return ()


def parse_npc_script(text: str) -> NpcDefinition:
    """Converte um script ``.npc`` em ``NpcDefinition``."""
    entries = parse_inf_entries(text)
    kind = _first(entries, KIND_KEY)
    name_en = " ".join(_first(entries, NAME_EN_KEY))
    name = name_en or " ".join(_first(entries, NAME_KEY))
    model = _first(entries, MODEL_KEY)
    shop_items: list[int] = []
    shop_kinds: list[int] = []
    for tab, key in enumerate(
        (WEAPON_SALES_KEY, ARMOR_SALES_KEY, MISC_SALES_KEY), start=1
    ):
        for values in entries.get(key, []):
            for token in values:
                code = item_code_from_name(token)
                if code is not None and code not in shop_items:
                    shop_items.append(code)
                    shop_kinds.append(tab)
    return NpcDefinition(
        name=name or "NPC",
        model_name=model[0] if model else "",
        monster=bool(kind) and kind[0] == MONSTER_KIND,
        level=_integer(entries, LEVEL_KEY, 1),
        event_code=_integer(entries, EVENT_CODE_KEY, 0),
        shop_items=tuple(shop_items),
        shop_kinds=tuple(shop_kinds),
        warehouse=bool(entries.get(STORAGE_KEY)),
        skill_menu=(
            _integer(entries, CHANGE_JOB_KEY, 0)
            if SKILL_MASTER_KEY in entries
            else -1
        ),
        clan_menu=CLAN_KEY in entries,
        messages=_messages(entries, CHAT_KEY),
    )


def load_npc_script(
    path: str | Path, *, encoding: str | None = None
) -> NpcDefinition:
    """Lê um ``.npc`` do disco e devolve a definição do NPC."""
    path = Path(path)
    text = decode_inf(path.read_bytes(), encoding)
    definition = parse_npc_script(text)
    link = " ".join(_first(parse_inf_entries(text), LINK_KEY))
    messages = _linked_messages(path, link)
    return replace(definition, messages=messages) if messages else definition
