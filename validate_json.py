import json
import re
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import List, Optional, Tuple

FIELD_NAMES = (
    "fore-3", "fore-2", "fore-1", "village-2", "ruin-4", "ruin-3",
    "ruin-2", "ruin-1", "De-1", "village-1", "De-2", "De-3",
    "De-4", "dun-1", "dun-2", "dun-3", "office", "forever-fall-04",
    "forever-fall-03", "forever-fall-02", "forever-fall-01", "pilai",
    "dun-4", "dun-5", "Tcave", "Mcave", "Dcave", "iron-1", "iron-2",
    "ice_ura", "sod-1", "ice1", "quest_IV", "castle", "Greedy", "ice_2",
    "Boss", "lostisland", "lost_temple", "fall_game", "dun-7", "dun-8",
    "Dun-6a", "dun-9", "o_fore-3", "o_fore-2", "o_fore-1",
    "o_village-2", "o_ruin-4", "o_ruin-3", "o_ruin-2", "o_ruin-1",
    "o_De-1", "o_village-1", "o_De-2", "o_De-3", "o_De-4", "o_dun-1",
    "o_dun-2", "o_dun-3", "o_office", "o_forever-fall-04",
    "o_forever-fall-03", "o_forever-fall-02", "o_forever-fall-01",
    "o_pilai", "o_ice_ura", "o_castle", "o_SeaA", "o_Stemple",
    "o_village-2f", "ancientW", "mine-1", "sod-2", "Slab", "swamp",
    "SeaA", "HeartOfFire", "CrystalNest", "LandofNurwn", "Oblivion",
    "Stemple", "endless_4", "R_Ground", "SpritsIsland", "SpritsIsland2",
    "WindForest", "WindForest2", "SpritsValley", "WindVillage",
    "LLDungeon1", "LLDungeon2", "LLCave1", "LLCave2",
)

@dataclass
class NpcPosition:
    name: str
    script: str
    position: Tuple[int, int, int]
    angle: Tuple[int, int, int]
    area: int

@dataclass
class MonsterSpawn:
    name: str
    weight: int
    min_interval: int
    max_interval: int
    spawn_count: int
    actors: List[str]
    boss_params: Optional[Tuple[int, ...]] = None

@dataclass
class FieldData:
    name: str
    area: int
    npcs: List[NpcPosition]
    monsters: List[MonsterSpawn]
    player_positions: List[Tuple[int, int, int]]

def validate_json_format(data: dict) -> bool:
    required_keys = {'name', 'area', 'npcs', 'monsters', 'player_positions'}
    if not required_keys.issubset(data.keys()):
        return False
    for npc in data.get('npcs', []):
        if not isinstance(npc, dict):
            return False
        if not all(k in npc for k in ['name', 'script', 'position', 'angle', 'area']):
            return False
        if not isinstance(npc['position'], list) or len(npc['position']) != 3:
            return False
        if not isinstance(npc['angle'], list) or len(npc['angle']) != 3:
            return False
    for monster in data.get('monsters', []):
        if not isinstance(monster, dict):
            return False
        if not all(k in monster for k in ['name', 'weight', 'min_interval', 'max_interval', 'spawn_count', 'actors']):
            return False
        if not isinstance(monster['actors'], list):
            return False
        if 'boss_params' in monster and not isinstance(monster['boss_params'], list):
            return False
    for pos in data.get('player_positions', []):
        if not isinstance(pos, list) or len(pos) != 3:
            return False
    return True

print('Base scripts created successfully')