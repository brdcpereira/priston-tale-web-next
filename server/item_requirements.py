from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_OPEN_ITEM_ROOT = (
    Path(__file__).resolve().parents[1]
    / "[project]"
    / "dist"
    / "server"
    / "GameServer"
    / "OpenItem"
)

FAMILY_PREFIXES = {
    0x0101: "WA1",
    0x0102: "WC1",
    0x0103: "WH1",
    0x0104: "WM1",
    0x0105: "WP1",
    0x0106: "WS1",
    0x0107: "WS2",
    0x0108: "WT1",
    0x0109: "WN1",
    0x010A: "WD1",
    0x010B: "WV1",
    0x0201: "DA1",
    0x0202: "DB1",
    0x0203: "DG1",
    0x0204: "DS1",
    0x0205: "DA2",
    0x0206: "CA1",
    0x0207: "CA2",
    0x0210: "CA5",
    0x0211: "CA6",
    0x0235: "OS1",
    0x0301: "OA1",
    0x0302: "OA2",
    0x0303: "OM1",
    0x0304: "OR1",
    0x0305: "OR2",
    0x0306: "FO1",
    0x0307: "SE1",
    0x0308: "PR1",
    0x0309: "PR2",
    0x0310: "PR3",
    0x0311: "PR4",
    0x0401: "PM1",
    0x0402: "PL1",
    0x0403: "PS1",
    0x0501: "GG1",
    0x0502: "BS1",
    0x0601: "EC1",
    0x0701: "QT1",
    0x0801: "SP1",
    0x0802: "GP1",
    0x0803: "QW1",
    0x0804: "GF1",
    0x0806: "PZ1",
    0x0807: "PZ2",
    0x0808: "CH1",
    0x0809: "SD2",
    0x080A: "BC1",
    0x080B: "BI1",
    0x080C: "BI2",
    0x080D: "GP2",
    0x0901: "MA1",
    0x0902: "MA2",
    0x0A01: "WR1",
    0x0A02: "DR1",
}

# The 106-145 armour codes in sinItem_NewGear.h are not derivable from the
# generic "<family><index>" rule (DA302 is sinDA1|0x7500, for example).
_SPECIAL_CODE_NAMES = {
    0x02017300: "DA301",
    0x02017500: "DA302",
    0x02017400: "DA303",
    0x02017600: "DA304",
    0x02017700: "DA305",
    0x02017800: "DA306",
    0x02017900: "DA307",
    0x02017A00: "DA308",
    0x02017B00: "DA309",
    0x02017C00: "DA310",
    0x02057300: "DA401",
    0x02057500: "DA402",
    0x02057400: "DA403",
    0x02057600: "DA404",
    0x02057700: "DA405",
    0x02057800: "DA406",
    0x02057900: "DA407",
    0x02057A00: "DA408",
    0x02057B00: "DA409",
    0x02057C00: "DA410",
}
_SPECIAL_NAME_CODES = {
    name.upper(): code for code, name in _SPECIAL_CODE_NAMES.items()
}

REQUIREMENT_FIELDS = {
    "*레벨": "level",
    "*힘": "strength",
    "*정신력": "spirit",
    "*재능": "talent",
    "*민첩성": "dexterity",
    "*건강": "health",
    "*생명력상승": "life_restore",
    "*기력상승": "mana_restore",
    "*근력상승": "stamina_restore",
    "*라이프상승": "life_restore",
    "*마나상승": "mana_restore",
    "*스테미너상승": "stamina_restore",
    "*가격": "price",
    "*무게": "weight",
}

_RESISTANCE_KEYS = {
    "*생체": 0,
    "*대자연": 1,
    "*불": 2,
    "*냉기": 3,
    "*번개": 4,
    "*독": 5,
    "*물": 6,
    "*바람": 7,
}

# JobDataBase (English/e_JobCode.h) JobBitCode by class name.
JOB_BIT_CODES = {
    "mechanician": 0x00000001,
    "fighter": 0x00000002,
    "pikeman": 0x00000004,
    "archer": 0x00000008,
    "mechanicmaster": 0x00000010,
    "warrior": 0x00000020,
    "combatant": 0x00000040,
    "huntermaster": 0x00000080,
    "metalleader": 0x00000100,
    "champion": 0x00000200,
    "lancer": 0x00000400,
    "dionsdisciple": 0x00000800,
    "metalion": 0x00001000,
    "immortalwarrior": 0x00002000,
    "lancelot": 0x00004000,
    "sagittarion": 0x00008000,
    "knight": 0x00010000,
    "atalanta": 0x00020000,
    "priestess": 0x00040000,
    "magician": 0x00080000,
    "paladin": 0x00100000,
    "valkyrie": 0x00200000,
    "saintess": 0x00400000,
    "wizard": 0x00800000,
    "holyknight": 0x01000000,
    "brunhild": 0x02000000,
    "bishop": 0x04000000,
    "royalknight": 0x08000000,
    "saintknight": 0x10000000,
    "valhalla": 0x20000000,
    "celestial": 0x40000000,
    "archmage": 0x80000000,
    # Later classes share a bit with an earlier rank in e_JobCode.h.
    "assassin": 0x00000010,
    "shaman": 0x00100000,
    "martialartist": 0x00000020,
}

JOB_BITS_BY_CODE = {
    1: 0x00000002,  # Fighter
    2: 0x00000001,  # Mechanician
    3: 0x00000008,  # Archer
    4: 0x00000004,  # Pikeman
    5: 0x00020000,  # Atalanta
    6: 0x00010000,  # Knight
    7: 0x00080000,  # Magician
    8: 0x00040000,  # Priestess
    9: 0x00000010,  # Assassin
    10: 0x00100000,  # Shaman
    11: 0x00000020,  # MartialArtist
}

_INT_RE = re.compile(r"-?\d+")
_FLOAT_RE = re.compile(r"-?(?:\d+(?:\.\d*)?|\.\d+)")
_CODE_RE = re.compile(r'"([^"]*)"')


def item_code_name(code: int) -> str | None:
    code &= 0xFFFFFFFF
    special = _SPECIAL_CODE_NAMES.get(code)
    if special is not None:
        return special
    prefix = FAMILY_PREFIXES.get((code >> 16) & 0xFFFF)
    if prefix is None:
        return None
    return f"{prefix}{(code & 0xFF00) >> 8:02d}"


PREFIX_FAMILIES = {
    prefix: family for family, prefix in FAMILY_PREFIXES.items()
}


def item_code_from_name(name: str) -> int | None:
    """Inverte ``item_code_name``: ``"PL101"`` -> ``0x04020100``."""
    token = name.strip().upper()
    if len(token) <= 3:
        return None
    special = _SPECIAL_NAME_CODES.get(token)
    if special is not None:
        return special
    prefix, digits = token[:3], token[3:]
    family = PREFIX_FAMILIES.get(prefix)
    if family is None or not digits.isdigit():
        return None
    index = int(digits)
    if not 0 <= index <= 0xFF:
        return None
    return (family << 16) | (index << 8)


def can_class_use_weapon(job_code: int, code: int) -> bool:
    family = code & 0xFFFF0000
    job = job_code & 0xFFFF
    if family == 0x010A0000:
        return job == 9
    if family == 0x01090000:
        return job == 10
    if family == 0x010B0000:
        return job == 11
    if job == 11 and (code & 0xFF000000) == 0x01000000:
        return False
    return True


def _parse_int_values(payload: str) -> list[int]:
    return [int(value) for value in _INT_RE.findall(payload)]


def _parse_float_values(payload: str) -> list[float]:
    return [float(value) for value in _FLOAT_RE.findall(payload)]


def _int_pair(payload: str) -> tuple[int, int]:
    values = _parse_int_values(payload)
    if not values:
        return (0, 0)
    return (values[0], values[1] if len(values) > 1 else 0)


def _float_pair(payload: str) -> tuple[float, float]:
    values = _parse_float_values(payload)
    if not values:
        return (0.0, 0.0)
    return (values[0], values[1] if len(values) > 1 else 0.0)


def _quoted(payload: str) -> str:
    match = _CODE_RE.search(payload)
    return match.group(1) if match else ""


@dataclass(frozen=True)
class ItemRequirement:
    code: int
    code_name: str
    name: str = ""
    local_name: str = ""
    level: int = 0
    strength: int = 0
    spirit: int = 0
    talent: int = 0
    dexterity: int = 0
    health: int = 0
    life_restore: int = 0
    mana_restore: int = 0
    stamina_restore: int = 0
    price: int = 0
    weight: int = 0
    unique: bool = False
    durability: tuple[int, int] = (0, 0)
    resistances: tuple[int, ...] = (0,) * 16
    damage: tuple[int, int, int, int] = (0, 0, 0, 0)
    shooting_range: int = 0
    attack_speed: int = 0
    attack_rating: tuple[int, int] = (0, 0)
    critical_hit: int = 0
    absorb: tuple[float, float] = (0.0, 0.0)
    defence: tuple[int, int] = (0, 0)
    block_rating: tuple[float, float] = (0.0, 0.0)
    speed: tuple[float, float] = (0.0, 0.0)
    potion_space: int = 0
    magic_mastery: float = 0.0
    mana_regen: tuple[float, float] = (0.0, 0.0)
    life_regen: tuple[float, float] = (0.0, 0.0)
    stamina_regen: tuple[float, float] = (0.0, 0.0)
    increase_life: tuple[int, int] = (0, 0)
    increase_mana: tuple[int, int] = (0, 0)
    increase_stamina: tuple[int, int] = (0, 0)
    job_mask: int = 0
    random_job_masks: tuple[int, ...] = ()
    special_absorb: tuple[float, float] = (0.0, 0.0)
    special_defence: tuple[int, int] = (0, 0)
    special_speed: tuple[float, float] = (0.0, 0.0)
    special_block_rating: float = 0.0
    special_attack_speed: int = 0
    special_critical_hit: int = 0
    special_shooting_range: int = 0
    special_magic_mastery: tuple[float, float] = (0.0, 0.0)
    special_mana_regen: tuple[float, float] = (0.0, 0.0)
    special_life_regen: float = 0.0
    special_stamina_regen: float = 0.0
    special_level_mana: int = 0
    special_level_life: int = 0
    special_attack_rating: tuple[int, int] = (0, 0)
    special_damage: tuple[int, int] = (0, 0)


def parse_requirement_text(
    code: int, code_name: str, text: str
) -> ItemRequirement:
    values: dict[str, int] = {}
    name = ""
    local_name = ""
    unique = False
    durability = (0, 0)
    resistances = [0] * 16
    damage = (0, 0, 0, 0)
    shooting_range = 0
    attack_speed = 0
    attack_rating = (0, 0)
    critical_hit = 0
    absorb = (0.0, 0.0)
    defence = (0, 0)
    block_rating = (0.0, 0.0)
    speed = (0.0, 0.0)
    potion_space = 0
    magic_mastery = 0.0
    mana_regen = (0.0, 0.0)
    life_regen = (0.0, 0.0)
    stamina_regen = (0.0, 0.0)
    increase_life = (0, 0)
    increase_mana = (0, 0)
    increase_stamina = (0, 0)
    job_mask = 0
    random_job_masks: list[int] = []
    special_absorb = (0.0, 0.0)
    special_defence = (0, 0)
    special_speed = (0.0, 0.0)
    special_block_rating = 0.0
    special_attack_speed = 0
    special_critical_hit = 0
    special_shooting_range = 0
    special_magic_mastery = (0.0, 0.0)
    special_mana_regen = (0.0, 0.0)
    special_life_regen = 0.0
    special_stamina_regen = 0.0
    special_level_mana = 0
    special_level_life = 0
    special_attack_rating = (0, 0)
    special_damage = (0, 0)

    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("//"):
            continue
        parts = line.split(None, 1)
        key = parts[0]
        payload = parts[1] if len(parts) > 1 else ""
        if key.casefold() == "*name":
            name = _quoted(payload) or payload.strip().strip('"')
            continue
        if key == "*이름":
            local_name = _quoted(payload) or payload.strip().strip('"')
            continue
        if key == "*유니크":
            if not payload.strip():
                unique = True
            else:
                nums = _parse_int_values(payload)
                unique = bool(nums[0]) if nums else True
            continue
        if key.startswith("**"):
            if key == "**특화":
                for token in payload.split():
                    bit = JOB_BIT_CODES.get(token.casefold())
                    if bit is not None:
                        job_mask = bit
            elif key == "**특화랜덤":
                for token in payload.split():
                    bit = JOB_BIT_CODES.get(token.casefold())
                    if bit is not None and bit not in random_job_masks:
                        random_job_masks.append(bit)
            elif key == "**흡수력":
                special_absorb = _float_pair(payload)
            elif key == "**방어력":
                special_defence = _int_pair(payload)
            elif key == "**이동속도":
                special_speed = _float_pair(payload)
            elif key == "**블럭율":
                nums = _parse_float_values(payload)
                special_block_rating = nums[0] if nums else 0.0
            elif key == "**공격속도":
                nums = _parse_int_values(payload)
                special_attack_speed = nums[0] if nums else 0
            elif key == "**크리티컬":
                nums = _parse_int_values(payload)
                special_critical_hit = nums[0] if nums else 0
            elif key == "**사정거리":
                nums = _parse_int_values(payload)
                special_shooting_range = nums[0] if nums else 0
            elif key == "**마법숙련도":
                special_magic_mastery = _float_pair(payload)
            elif key in ("**마나추가", "**기력추가"):
                nums = _parse_int_values(payload)
                special_level_mana = nums[0] if nums else 0
            elif key in ("**라이프추가", "**생명력추가"):
                nums = _parse_int_values(payload)
                special_level_life = nums[0] if nums else 0
            elif key == "**명중력":
                special_attack_rating = _int_pair(payload)
            elif key == "**공격력":
                nums = _parse_int_values(payload)
                special_damage = (
                    nums[0] if nums else 0,
                    nums[1] if len(nums) > 1 else 0,
                )
            elif key in ("**마나재생", "**기력재생"):
                special_mana_regen = _float_pair(payload)
            elif key in ("**라이프재생", "**생명력재생"):
                nums = _parse_float_values(payload)
                special_life_regen = nums[0] if nums else 0.0
            elif key in ("**스테미나재생", "**근력재생"):
                nums = _parse_float_values(payload)
                special_stamina_regen = nums[0] if nums else 0.0
            continue
        field_name = REQUIREMENT_FIELDS.get(key)
        if field_name is not None:
            numbers = _parse_int_values(payload)
            if numbers:
                values[field_name] = numbers[0]
            continue
        if key == "*내구력":
            durability = _int_pair(payload)
        elif key in _RESISTANCE_KEYS:
            index = _RESISTANCE_KEYS[key]
            pair = _int_pair(payload)
            resistances[index * 2] = pair[0]
            resistances[index * 2 + 1] = pair[1]
        elif key == "*공격력":
            nums = _parse_int_values(payload)
            damage = tuple((nums + [0, 0, 0, 0])[:4])  # type: ignore[assignment]
        elif key == "*사정거리":
            nums = _parse_int_values(payload)
            shooting_range = nums[0] if nums else 0
        elif key == "*공격속도":
            nums = _parse_int_values(payload)
            attack_speed = nums[0] if nums else 0
        elif key == "*명중력":
            attack_rating = _int_pair(payload)
        elif key in ("*크리티컬", "*크리티컬힛"):
            nums = _parse_int_values(payload)
            critical_hit = nums[0] if nums else 0
        elif key == "*흡수력":
            absorb = _float_pair(payload)
        elif key == "*방어력":
            defence = _int_pair(payload)
        elif key == "*블럭율":
            block_rating = _float_pair(payload)
        elif key == "*이동속도":
            speed = _float_pair(payload)
        elif key == "*보유공간":
            nums = _parse_int_values(payload)
            potion_space = nums[0] if nums else 0
        elif key in ("*마법숙련도", "*마법기술숙련도"):
            nums = _parse_float_values(payload)
            magic_mastery = nums[0] if nums else 0.0
        elif key in ("*마나재생", "*기력재생"):
            mana_regen = _float_pair(payload)
        elif key in ("*라이프재생", "*생명력재생"):
            life_regen = _float_pair(payload)
        elif key in ("*스테미나재생", "*근력재생"):
            stamina_regen = _float_pair(payload)
        elif key in ("*마나추가", "*기력추가"):
            increase_mana = _int_pair(payload)
        elif key in ("*라이프추가", "*생명력추가"):
            increase_life = _int_pair(payload)
        elif key in ("*스테미나추가", "*근력추가"):
            increase_stamina = _int_pair(payload)

    return ItemRequirement(
        code,
        code_name,
        name=name or local_name,
        local_name=local_name,
        unique=unique,
        durability=durability,
        resistances=tuple(resistances),
        damage=damage,
        shooting_range=shooting_range,
        attack_speed=attack_speed,
        attack_rating=attack_rating,
        critical_hit=critical_hit,
        absorb=absorb,
        defence=defence,
        block_rating=block_rating,
        speed=speed,
        potion_space=potion_space,
        magic_mastery=magic_mastery,
        mana_regen=mana_regen,
        life_regen=life_regen,
        stamina_regen=stamina_regen,
        increase_life=increase_life,
        increase_mana=increase_mana,
        increase_stamina=increase_stamina,
        job_mask=job_mask,
        random_job_masks=tuple(random_job_masks),
        special_absorb=special_absorb,
        special_defence=special_defence,
        special_speed=special_speed,
        special_block_rating=special_block_rating,
        special_attack_speed=special_attack_speed,
        special_critical_hit=special_critical_hit,
        special_shooting_range=special_shooting_range,
        special_magic_mastery=special_magic_mastery,
        special_mana_regen=special_mana_regen,
        special_life_regen=special_life_regen,
        special_stamina_regen=special_stamina_regen,
        special_level_mana=special_level_mana,
        special_level_life=special_level_life,
        special_attack_rating=special_attack_rating,
        special_damage=special_damage,
        **values,
    )


def _extract_code_key(text: str) -> str:
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("*코드"):
            parts = line.split(None, 1)
            return _quoted(parts[1]) if len(parts) > 1 else ""
    return ""


def _code_from_key(key: str) -> int | None:
    if not key:
        return None
    return item_code_from_name(key)


@dataclass
class ItemRequirementCatalog:
    root: Path = DEFAULT_OPEN_ITEM_ROOT
    _cache: dict[int, ItemRequirement | None] = field(
        default_factory=dict, init=False
    )
    _path_cache: dict[Path, ItemRequirement | None] = field(
        default_factory=dict, init=False
    )
    _stem_paths: dict[str, Path] | None = field(
        default=None, init=False, repr=False
    )
    _code_paths: dict[int, Path] | None = field(
        default=None, init=False, repr=False
    )
    _name_index: dict[str, Path] | None = field(
        default=None, init=False, repr=False
    )
    _all: tuple[ItemRequirement, ...] | None = field(
        default=None, init=False, repr=False
    )

    def _files(self) -> list[Path]:
        try:
            return sorted(
                (path for path in self.root.glob("*.txt") if path.is_file()),
                key=lambda path: path.name.casefold(),
            )
        except OSError:
            return []

    def _build_stem_paths(self) -> dict[str, Path]:
        if self._stem_paths is None:
            self._stem_paths = {
                path.stem.upper(): path for path in self._files()
            }
        return self._stem_paths

    def _resolve_path(self, code_name: str) -> Path | None:
        direct = self.root / f"{code_name}.txt"
        if direct.is_file():
            return direct
        return self._build_stem_paths().get(code_name.upper())

    @staticmethod
    def _path_priority(path: Path, code_name: str) -> tuple:
        name = path.name.casefold()
        upper = path.name.upper()
        return (
            0
            if path.stem.upper() == code_name.upper()
            else 1,
            1 if upper.startswith("_U") else 0,
            1 if path.name.startswith("_") else 0,
            1 if path.name[:2] == "2_" else 0,
            len(path.name),
            name,
        )

    def _build_code_paths(self) -> dict[int, Path]:
        if self._code_paths is not None:
            return self._code_paths
        indexed: list[tuple[tuple, int, Path]] = []
        for path in self._files():
            try:
                text = path.read_text(encoding="cp949", errors="replace")
            except OSError:
                continue
            key = _extract_code_key(text)
            code = _code_from_key(key)
            if code is None:
                continue
            indexed.append(
                (self._path_priority(path, key), code, path)
            )
        indexed.sort(key=lambda entry: entry[0])
        result: dict[int, Path] = {}
        for _priority, code, path in indexed:
            result.setdefault(code, path)
        self._code_paths = result
        return result

    def _build_name_index(self) -> dict[str, Path]:
        if self._name_index is not None:
            return self._name_index
        entries: list[tuple[tuple, str, Path]] = []
        for path in self._files():
            try:
                text = path.read_text(encoding="cp949", errors="replace")
            except OSError:
                continue
            key = _extract_code_key(text)
            name = ""
            local_name = ""
            for raw in text.splitlines():
                line = raw.strip()
                if not line or line.startswith("//"):
                    continue
                if line.casefold().startswith("*name"):
                    name = _quoted(line)
                elif line.startswith("*이름"):
                    local_name = _quoted(line)
                if key and name and local_name:
                    break
            tokens = {
                token
                for token in (key, name, local_name)
                if token
            }
            if not tokens:
                continue
            priority = self._path_priority(path, key)
            for token in tokens:
                entries.append((priority, token.casefold(), path))
        entries.sort(key=lambda entry: (entry[0], entry[1]))
        index: dict[str, Path] = {}
        for _priority, token, path in entries:
            index.setdefault(token, path)
        self._name_index = index
        return index

    def _requirement_from_path(
        self,
        path: Path,
        *,
        code: int | None = None,
        code_name: str | None = None,
    ) -> ItemRequirement | None:
        if path in self._path_cache:
            cached = self._path_cache[path]
            if cached is not None and (
                code is None or cached.code == (code & 0xFFFFFFFF)
            ):
                return cached
        try:
            text = path.read_text(encoding="cp949", errors="replace")
        except OSError:
            self._path_cache[path] = None
            return None
        key = _extract_code_key(text)
        if code is None:
            code = _code_from_key(key)
        if code is None:
            self._path_cache[path] = None
            return None
        if code_name is None:
            code_name = key.upper() if key else item_code_name(code)
        if not code_name:
            code_name = path.stem.upper()
        requirement = parse_requirement_text(code, code_name, text)
        self._path_cache[path] = requirement
        return requirement

    def get(self, code: int) -> ItemRequirement | None:
        code &= 0xFFFFFFFF
        if code in self._cache:
            return self._cache[code]
        code_name = item_code_name(code)
        if code_name is None:
            self._cache[code] = None
            return None
        path = self._resolve_path(code_name)
        if path is None:
            path = self._build_code_paths().get(code)
        if path is None:
            self._cache[code] = None
            return None
        requirement = self._requirement_from_path(
            path, code=code, code_name=code_name
        )
        self._cache[code] = requirement
        return requirement

    def find(self, query: str) -> ItemRequirement | None:
        token = query.strip()
        if not token:
            return None
        if re.fullmatch(r"0[xX][0-9a-fA-F]+|\d+", token):
            try:
                code = int(token, 0) if token.lower().startswith("0x") else int(token, 10)
            except ValueError:
                code = None
            if code is not None:
                requirement = self.get(code)
                if requirement is not None:
                    return requirement
        code = item_code_from_name(token)
        if code is not None:
            requirement = self.get(code)
            if requirement is not None:
                return requirement
        path = self._build_name_index().get(token.casefold())
        if path is None:
            return None
        requirement = self._requirement_from_path(path)
        if requirement is not None:
            self._cache.setdefault(requirement.code, requirement)
        return requirement

    def all_requirements(self) -> tuple[ItemRequirement, ...]:
        if self._all is not None:
            return self._all
        result: list[ItemRequirement] = []
        for code, path in sorted(
            self._build_code_paths().items(),
            key=lambda pair: (item_code_name(pair[0]) or "", pair[0]),
        ):
            requirement = self._requirement_from_path(path, code=code)
            if requirement is None:
                continue
            self._cache.setdefault(code, requirement)
            result.append(requirement)
        self._all = tuple(result)
        return self._all

    def check(
        self,
        code: int,
        level: int,
        job_code: int,
        attributes: Mapping[str, int] | None = None,
    ) -> tuple[str, ...]:
        requirement = self.get(code)
        if requirement is None:
            return ()
        issues = []
        if level > 0 and requirement.level > level:
            issues.append(
                f"level:{requirement.level}>{level}:0x{code & 0xFFFFFFFF:08x}"
            )
        if job_code > 0 and not can_class_use_weapon(job_code, code):
            issues.append(
                f"class:{job_code}:0x{code & 0xFFFFFFFF:08x}"
            )
        if attributes is not None:
            for name in (
                "strength",
                "spirit",
                "talent",
                "dexterity",
                "health",
            ):
                required = getattr(requirement, name)
                current = int(attributes.get(name, 0))
                if required > 0 and current < required:
                    issues.append(
                        f"{name}:{required}>{current}:0x{code & 0xFFFFFFFF:08x}"
                    )
        return tuple(issues)


__all__ = [
    "DEFAULT_OPEN_ITEM_ROOT",
    "FAMILY_PREFIXES",
    "ItemRequirement",
    "ItemRequirementCatalog",
    "JOB_BITS_BY_CODE",
    "JOB_BIT_CODES",
    "can_class_use_weapon",
    "item_code_from_name",
    "item_code_name",
    "parse_requirement_text",
]
