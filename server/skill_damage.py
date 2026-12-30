"""Damage of every class's attack skills, ported from rsSetSkillAttack,
rsSetSkillRangeAttack, rsSetSkillPlus and the new classes' NC_* functions in
SrcServer/Svr_Damge.cpp; numbers from sinSkill_Info.cpp and
NewClassSkill_Data.h.

The client names the skill, its rank and a parameter in SkillCode, and sends its
own attack damage (Power), a weapon or skill figure (Power2) and Spirit
(Critical[1]). All of it is untrusted; the caller caps the result.

Not tracked here: the monster's kind (undead, demon...) so those bonuses are
missing, the fifth rank requirement of the tier 5 skills, and the stuns, slows
and poisons the skills leave on a monster.
"""

from __future__ import annotations

import random
from typing import NamedTuple

FIGHTER, MECHANICIAN, ARCHER, PIKEMAN, ATALANTA = 1, 2, 3, 4, 5
KNIGHT, MAGICIAN, PRIESTESS = 6, 7, 8
ASSASSIN, SHAMAN, MARTIAL_ARTIST = 9, 10, 11

# SKILL_PLAY_* codes
SPARK_SHIELD, MECHANIC_BOMB, GREAT_SMASH = 0x0B, 0x02, 0x05
SPARK, GRAND_SMASH, IMPULSION, MAGNETIC_SPHERE = 0x08, 0x0A, 0x0C, 0x0E
PIKEWIND, CRITICAL_HIT, JUMPING_CRASH, GROUND_PIKE = 0x12, 0x13, 0x14, 0x15
TORNADO, EXPANSION, VENOM_SPEAR, VANISH, CHAIN_LANCE = 0x16, 0x18, 0x19, 0x1A, 0x1B
ASSASSIN_EYE, CHARGING_STRIKE, SHADOW_MASTER = 0x1C, 0x1D, 0x1F
RAVING, IMPACT, TRIPLE_IMPACT, BRUTAL_SWING, ROAR = 0x23, 0x24, 0x25, 0x26, 0x27
RAGEOF_ZECRAM, AVANGING_CRASH, BONE_SMASH, DESTROYER = 0x28, 0x2A, 0x2C, 0x2D
BERSERKER, CYCLONE_STRIKE = 0x2E, 0x2F
WIND_ARROW, PERFECT_AIM, FALCON, ARROWOF_RAGE, AVALANCHE = 0x43, 0x44, 0x46, 0x47, 0x48
ELEMENTAL_SHOT, GOLDEN_FALCON, BOMB_SHOT, PERFORATION = 0x49, 0x4A, 0x4B, 0x4C
PHOENIX_SHOT, FORCE_OF_NATURE = 0x4E, 0x4F
SWORD_OF_JUSTICE, SWORD_BLAST, DOUBLE_CRASH, BRANDISH, PIERCING = 0x50, 0x51, 0x54, 0x56, 0x57
HOLY_INCANTATION, GRAND_CROSS, DIVINE_PIERCING, GODS_BLESS = 0x5B, 0x5C, 0x5D, 0x5F
VENGEANCE, SHIELD_STRIKE, VIGOR_SPEAR, TWIST_JAVELIN, SOUL_SUCKER = 0x60, 0x61, 0x64, 0x66, 0x67
FIRE_JAVELIN, SPLIT_JAVELIN, LIGHTNING_JAVELIN, STORM_JAVELIN, X_RAGE = 0x68, 0x69, 0x6B, 0x6C, 0x6E
SUMMON_MUSPELL, HEALING, HOLY_BOLT, MULTI_SPARK, DIVINE_LIGHTNING = 0x70, 0x71, 0x72, 0x73, 0x76
GREAT_HEALING, VIGOR_BALL, EXTINCTION, GLACIAL_SPIKE, CHAIN_LIGHTNING = 0x78, 0x79, 0x7B, 0x7D, 0x7F
METEO, FIRE_BOLT, FIRE_BALL, COLUMN_OF_WATER, ENCHANT_WEAPON = 0x80, 0x82, 0x84, 0x86, 0x87
DEAD_RAY, DIASTROPHISM, SPIRIT_ELEMENTAL, DANCING_SWORD = 0x88, 0x8A, 0x8B, 0x8C
FLAME_WAVE, DISTORTION, COMPULSION = 0x8E, 0x8F, 0x0D
DOWN_HIT, POWER_DASH, MORTAL_BLOW, BLOODY_BERSERKER, LAND_MINING = 0xD1, 0xD2, 0xD3, 0xD4, 0xD5
ROLLING_SMASH, POWER_ENHANCEMENT, DANCING_REAPER, FINAL_SPEAR, AMPLIFIED = 0xD7, 0xD8, 0xD9, 0xDA, 0xDB
SIDE_SPIN_ATTACK, EVADE_SHOT, THUNDER_ROPE, NATURE_SPLASH, CIRCLE_TRAP = 0xDC, 0xDD, 0xDE, 0xDF, 0xE0
SOUL_BREAKER, CRESCENT_MOON, SAINT_BLADE, GALAXY_COUP, SNIPPY_FEAR = 0xE1, 0xE2, 0xE3, 0xE6, 0xE8
SPIRIT_IMPACT, PIERCING_ICE, SUMMON_RAMIEL, SILRAPHIM, VIS_TENUS = 0xE9, 0xEA, 0xEB, 0xED, 0xEE
PRIMA_IGNIS, THIRD_ANIMA = 0xEF, 0xF2

# per rank 1..10
_RAVING = (13, 16, 19, 22, 25, 28, 31, 34, 37, 40)
_IMPACT = (20, 25, 29, 33, 37, 41, 45, 49, 52, 55)
_CRITICAL_HIT_CRIT = (15, 19, 23, 26, 29, 32, 34, 36, 38, 40)
_JUMPING_CRASH = (40, 50, 60, 70, 80, 90, 100, 110, 120, 130)
_WIND_ARROW = (15, 24, 32, 39, 45, 50, 54, 57, 59, 60)
_PERFECT_AIM = (4, 6, 8, 10, 12, 14, 16, 18, 19, 20)
_PERFECT_AIM_LEVEL = (8, 8, 8, 8, 7, 7, 7, 6, 6, 6)
_AVALANCHE = (15, 19, 23, 27, 31, 35, 39, 43, 47, 51)
_TRIPLE_IMPACT = (35, 40, 25, 30, 35, 25, 30, 35, 40, 45)
_BRUTAL_SWING = (10, 16, 22, 28, 34, 40, 45, 50, 55, 60)
_BRUTAL_SWING_CRIT = (3, 7, 10, 13, 16, 19, 21, 24, 27, 30)
_RAGEOF_ZECRAM = (14, 28, 42, 56, 70, 84, 98, 112, 126, 140)
_DOUBLE_CRASH = (10, 14, 18, 22, 25, 28, 31, 34, 37, 40)
_DOUBLE_CRASH_CRIT = (3, 3, 4, 4, 5, 5, 6, 6, 7, 7)
_VIGOR_SPEAR = (
    (4,10), (6,15), (8,20), (10,25), (11,30), (12,35), (13,40), (14,45),
    (15,50), (16,55),
)
_TWIST_JAVELIN = (10, 22, 34, 46, 58, 70, 82, 94, 106, 118)
_FIRE_JAVELIN = (
    (20,30), (25,35), (30,40), (35,45), (40,50), (45,55), (50,60), (55,65),
    (60,70), (65,75),
)
_HOLY_BOLT = (
    (10,22), (13,25), (16,28), (19,31), (22,34), (25,37), (28,41), (31,45),
    (34,49), (37,53),
)
_MULTI_SPARK = (
    (5,10), (6,12), (7,14), (8,16), (9,18), (10,20), (11,21), (12,22), (13,23),
    (14,34),
)
_MULTI_SPARK_COUNT = (4, 4, 4, 5, 5, 5, 6, 6, 7, 7)
_FIRE_BOLT = (
    (10,20), (13,24), (16,28), (19,32), (21,36), (24,40), (27,44), (30,48),
    (33,52), (36,56),
)
_DEAD_RAY = (
    (65,89), (70,95), (75,101), (80,107), (85,113), (90,119), (95,125),
    (100,131), (105,137), (110,143),
)
_FALCON = (
    (10,36), (12,40), (14,44), (16,48), (18,52), (20,56), (22,60), (24,64),
    (26,68), (28,72),
)
_GOLDEN_FALCON = (120, 125, 130, 135, 140, 145, 150, 155, 160, 165)
_FALCON_TIME = (60, 80, 100, 120, 140, 160, 180, 200, 220, 240)
_GOLDEN_FALCON_TIME = (90, 110, 130, 150, 170, 190, 210, 230, 250, 270)
_DANCING_SWORD_ICE = (
    (20,26), (22,29), (24,32), (26,35), (28,38), (30,41), (32,44), (34,47),
    (36,50), (38,53),
)
_DANCING_SWORD_FIRE = (
    (20,26), (23,30), (26,34), (29,38), (32,42), (35,46), (38,50), (41,54),
    (44,58), (47,62),
)
_DANCING_SWORD_TIME = (90, 110, 130, 150, 170, 190, 210, 230, 250, 270)
_SPARK_SHIELD = (30, 42, 54, 66, 78, 90, 102, 114, 126, 138)
_SPARK_SHIELD_TIME = (90, 110, 130, 150, 170, 190, 210, 230, 250, 270)
_SPARK = (
    (30,82), (33,89), (36,96), (38,103), (40,110), (42,117), (44,123),
    (46,129), (48,135), (50,141),
)
_GRAND_SMASH = (43, 49, 55, 61, 67, 73, 79, 85, 91, 97)
_AVANGING_CRASH = (50, 55, 60, 65, 70, 75, 80, 85, 90, 95)
_BONE_SMASH = (50, 55, 60, 65, 70, 75, 80, 85, 90, 95)
_CHAIN_LANCE = (10, 15, 20, 25, 30, 35, 40, 45, 50, 55)
_ELEMENTAL_SHOT_FIRE = (
    (12,22), (17,27), (22,32), (27,37), (32,42), (37,47), (42,52), (47,57),
    (52,62), (57,67),
)
_ELEMENTAL_SHOT_LIGHTNING = (
    (5,17), (9,22), (13,27), (17,32), (21,37), (25,42), (29,47), (33,52),
    (37,57), (41,62),
)
_GRAND_CROSS = (35, 40, 45, 50, 55, 60, 65, 70, 75, 80)
_SPLIT_JAVELIN = (8, 14, 20, 26, 32, 38, 44, 50, 56, 62)
_SPLIT_JAVELIN_COUNT = (3, 3, 3, 3, 3, 3, 3, 3, 3, 3)
_VIGOR_BALL = (
    (46,71), (50,75), (54,79), (58,83), (62,87), (66,91), (70,95), (74,99),
    (78,103), (82,107),
)
_IMPULSION = (
    (140,180), (150,190), (160,200), (170,210), (180,220), (190,230),
    (200,240), (210,250), (220,260), (230,270),
)
_MAGNETIC_SPHERE = (
    (30,40), (40,50), (50,60), (60,70), (70,80), (80,90), (90,100), (100,110),
    (110,120), (120,130),
)
_MAGNETIC_SPHERE_TIME = (120, 140, 160, 180, 200, 220, 240, 260, 280, 300)
_DESTROYER = (15, 30, 45, 60, 75, 90, 105, 120, 135, 150)
_DESTROYER_CRIT = (10, 12, 14, 16, 18, 20, 22, 24, 26, 28)
_DOWN_HIT = (50, 80, 110, 140, 170, 200, 230, 260, 290, 320)
_POWER_DASH = (15, 30, 45, 60, 75, 90, 105, 120, 135, 150)
_SPIRIT_IMPACT = (
    (350,410), (390,450), (430,490), (470,530), (510,570), (550,610),
    (590,650), (630,690), (670,730), (710,770),
)
_SPIRIT_IMPACT_WEAPON = (2, 2, 2, 3, 3, 3, 4, 4, 4, 5)
_PIERCING_ICE = (
    (420,530), (470,580), (520,630), (570,680), (620,730), (670,780),
    (720,830), (770,880), (820,930), (870,980),
)
_SILRAPHIM = (
    (350,410), (390,450), (430,490), (470,530), (510,570), (550,610),
    (590,650), (630,690), (670,730), (710,770),
)
_SILRAPHIM_WEAPON = (2, 2, 2, 3, 3, 3, 4, 4, 4, 5)
_PRIMA_IGNIS = (
    (400,500), (450,550), (500,600), (550,650), (600,700), (650,750),
    (700,800), (750,850), (800,900), (850,950),
)
_PRIMA_IGNIS_WEAPON = (2, 2, 3, 3, 4, 4, 5, 5, 6, 6)
_VIS_TENUS = (10, 15, 20, 25, 30, 35, 40, 45, 50, 55)
_SNIPPY_FEAR = (115, 135, 155, 175, 195, 215, 235, 255, 275, 295)
_SNIPPY_FEAR_CRIT = (5, 8, 11, 14, 17, 20, 23, 26, 29, 32)
_SOUL_BREAKER = (45, 70, 95, 120, 145, 170, 195, 220, 245, 270)
_CRESCENT_MOON = (170, 180, 190, 200, 210, 220, 230, 240, 250, 260)
_SAINT_BLADE = (50, 85, 120, 155, 190, 225, 260, 295, 330, 365)
_EVADE_SHOT = (65, 78, 91, 104, 117, 130, 143, 156, 169, 182)
_THUNDER_ROPE = (80, 100, 120, 140, 160, 180, 200, 220, 240, 260)
_DANCING_REAPER = (60, 80, 100, 120, 140, 160, 180, 200, 220, 240)
_SIDE_SPIN_ATTACK = (40, 60, 80, 100, 120, 140, 160, 180, 200, 220)
_ROLLING_SMASH = (50, 70, 90, 110, 130, 150, 170, 190, 210, 230)
_CHARGING_STRIKE = (30, 45, 60, 75, 90, 105, 120, 135, 150, 165)
_CHARGED_STRIKE = (10, 15, 20, 25, 30, 35, 40, 45, 50, 55)
_SHADOW_MASTER = (10, 15, 20, 25, 25, 30, 35, 40, 40, 45)
_PHOENIX_SHOT = (50, 62, 74, 86, 98, 110, 122, 134, 146, 158)
_DIVINE_PIERCING = (10, 14, 18, 22, 20, 25, 30, 35, 30, 35)
_VENGEANCE = (10, 20, 30, 40, 50, 60, 70, 80, 90, 100)
_SUMMON_MUSPELL = (
    (70,95), (76,100), (82,105), (88,110), (94,115), (100,120), (106,125),
    (112,130), (118,135), (124,140),
)
_SUMMON_RAMIEL = (
    (170,210), (190,230), (210,250), (230,270), (250,290), (270,310),
    (290,330), (310,350), (330,370), (350,390),
)
_SUMMON_MUSPELL_TIME = (120, 140, 160, 180, 200, 220, 240, 260, 280, 300)
_SUMMON_RAMIEL_TIME = (120, 140, 160, 180, 200, 220, 240, 260, 280, 300)
_PIKEWIND = (
    (3,20), (5,27), (7,34), (9,41), (11,48), (13,52), (15,59), (17,66),
    (19,73), (21,80),
)
_GROUND_PIKE = (
    (10,40), (13,45), (16,50), (19,55), (22,60), (25,65), (28,70), (31,75),
    (34,80), (37,85),
)
_DIVINE_LIGHTNING = (
    (20,40), (23,44), (26,48), (29,52), (32,56), (35,60), (38,64), (41,68),
    (44,72), (47,76),
)
_DIVINE_LIGHTNING_HITS = (3, 3, 3, 4, 4, 4, 5, 5, 5, 6)
_MECHANIC_BOMB = (
    (5,29), (6,33), (7,37), (8,42), (9,47), (10,53), (11,60), (12,68), (13,77),
    (14,87),
)
_GREAT_SMASH = (8, 16, 24, 32, 40, 48, 56, 64, 72, 80)
_TORNADO = (20, 29, 37, 44, 50, 55, 59, 62, 64, 65)
_ARROWOF_RAGE = (6, 6, 6, 6, 5, 5, 5, 5, 4, 4)
_EXPANSION = (30, 35, 40, 45, 50, 55, 60, 65, 70, 75)
_SWORD_BLAST = (
    (12,16), (15,20), (18,24), (21,28), (24,32), (27,36), (30,40), (33,44),
    (36,48), (39,52),
)
_BRANDISH = (10, 16, 22, 28, 34, 40, 46, 52, 58, 64)
_PIERCING = (10, 17, 24, 31, 38, 45, 52, 59, 66, 73)
_SHIELD_STRIKE = (
    (4,20), (5,25), (6,30), (8,35), (10,40), (12,45), (14,50), (16,55),
    (18,60), (20,65),
)
_FIRE_BALL = (
    (26,50), (30,57), (34,64), (38,71), (42,78), (46,85), (50,92), (54,99),
    (58,106), (62,113),
)
_COLUMN_OF_WATER = (
    (30,56), (34,63), (38,70), (42,77), (46,84), (50,91), (54,98), (58,105),
    (62,112), (66,119),
)
_ENCHANT_WEAPON = (
    (4,8), (6,13), (8,18), (10,23), (12,28), (14,33), (16,38), (18,43),
    (20,48), (22,53),
)
_VENOM_SPEAR_HITS = (3, 3, 3, 4, 4, 4, 5, 5, 5, 5)
_BOMB_SHOT = (5, 10, 15, 20, 25, 30, 35, 40, 45, 50)
_BOMB_SHOT_AREA = (
    (15,27), (18,31), (21,35), (24,39), (27,43), (30,47), (33,51), (36,55),
    (39,59), (42,63),
)
_PERFORATION = (10, 16, 22, 28, 34, 40, 46, 52, 58, 64)
_LIGHTNING_JAVELIN = (
    (20,40), (23,46), (26,52), (29,58), (32,64), (35,70), (38,76), (41,82),
    (44,88), (47,96),
)
_STORM_JAVELIN = (22, 28, 34, 40, 46, 52, 58, 64, 70, 76)
_DIASTROPHISM = (
    (20,56), (27,64), (34,72), (41,80), (48,88), (55,96), (62,104), (69,112),
    (76,120), (83,128),
)
_CYCLONE_STRIKE = (15, 22, 29, 36, 43, 50, 57, 64, 71, 78)
_CYCLONE_STRIKE_AREA = (
    (120,150), (135,165), (150,180), (165,195), (180,210), (195,225),
    (210,240), (225,255), (240,270), (255,285),
)
_CYCLONE_STRIKE_HITS = (5, 5, 6, 6, 7, 7, 8, 8, 9, 9)
_MORTAL_BLOW = (40, 60, 80, 100, 120, 140, 160, 180, 200, 220)
_MORTAL_BLOW_AREA = (
    (150,200), (170,230), (190,260), (210,290), (230,320), (250,350),
    (270,380), (290,410), (310,440), (330,470),
)
_MORTAL_BLOW_HITS = (5, 5, 6, 6, 7, 7, 8, 8, 9, 9)
_FINAL_SPEAR = (
    (250,300), (270,350), (290,400), (310,450), (330,500), (350,550),
    (370,600), (390,650), (410,700), (430,750),
)
_GALAXY_COUP = (80, 95, 110, 125, 140, 155, 170, 185, 200, 215)
_NATURE_SPLASH = (70, 90, 110, 130, 150, 170, 190, 210, 230, 250)
_CIRCLE_TRAP = (115, 135, 155, 175, 195, 215, 235, 255, 275, 295)
_LAND_MINING = (30, 38, 46, 54, 62, 70, 78, 86, 94, 102)
_LAND_MINING_AREA = (
    (300,350), (320,380), (340,410), (360,440), (380,470), (400,500),
    (420,530), (440,560), (460,590), (480,620),
)
_LAND_MINING_HITS = (5, 5, 6, 6, 7, 7, 8, 8, 9, 9)
_SWORD_OF_JUSTICE = (100, 110, 120, 130, 140, 150, 160, 170, 180, 190)
_X_RAGE = (70, 80, 90, 100, 110, 120, 130, 140, 150, 160)
_GLACIAL_SPIKE = (
    (80,100), (90,110), (100,120), (110,130), (120,140), (130,150), (140,160),
    (150,170), (160,180), (170,190),
)
_CHAIN_LIGHTNING = (
    (100,130), (108,138), (116,146), (124,154), (132,162), (140,170),
    (148,178), (156,186), (164,194), (172,202),
)
_CHAIN_LIGHTNING_HITS = (5, 5, 6, 6, 7, 7, 8, 8, 9, 9)
_FLAME_WAVE = (
    (110,126), (120,138), (130,150), (140,162), (150,174), (160,186),
    (170,198), (180,210), (190,222), (200,234),
)
_METEO = (
    (116,146), (128,158), (140,170), (152,182), (164,194), (176,206),
    (188,218), (200,230), (212,242), (224,254),
)
_SPIRIT_ELEMENTAL = (2, 4, 6, 8, 10, 13, 16, 19, 22, 25)
_SPIRIT_ELEMENTAL_TIME = (90, 110, 130, 150, 170, 190, 210, 230, 250, 270)
_THIRD_ANIMA = (15, 30, 45, 60, 75, 90, 105, 120, 135, 150)
_THIRD_ANIMA_TIME = (120, 130, 140, 150, 160, 170, 180, 190, 200, 210)
_POWER_ENHANCEMENT = (4, 10, 16, 22, 28, 34, 40, 46, 52, 58)
_POWER_ENHANCEMENT_TIME = (120, 140, 160, 180, 200, 220, 240, 260, 280, 300)
_AMPLIFIED = (30, 40, 50, 60, 70, 80, 90, 100, 110, 120)
_AMPLIFIED_TIME = (120, 140, 160, 180, 200, 220, 240, 260, 280, 300)
_GODS_BLESS = (6, 9, 12, 15, 18, 21, 24, 27, 30, 33)
_GODS_BLESS_TIME = (120, 130, 140, 150, 160, 170, 180, 190, 200, 210)
_FORCE_OF_NATURE_TIME = (120, 140, 160, 180, 200, 220, 240, 260, 280, 300)
_BERSERKER = (20, 24, 28, 32, 36, 40, 44, 48, 52, 56)
_BERSERKER_TIME = (120, 140, 160, 180, 200, 220, 240, 260, 280, 300)
_BLOODY_BERSERKER = (110, 140, 170, 200, 230, 260, 290, 320, 350, 380)
_BLOODY_BERSERKER_TIME = (240, 280, 320, 360, 400, 440, 480, 520, 560, 600)
_VANISH = (10, 20, 30, 40, 50, 60, 70, 80, 90, 100)
_VANISH_TIME = (90, 110, 130, 150, 170, 190, 210, 230, 250, 270)
_ENCHANT_WEAPON_TIME = (60, 80, 100, 120, 140, 160, 180, 200, 220, 240)
_FORCE_OF_NATURE = (
    (12,22), (15,26), (18,30), (21,34), (24,38), (27,42), (30,46), (33,50),
    (36,54), (39,58),
)
_TWELVE = (12,) * 10
# new classes, by cast code: (job, kind, damage added %, (min, max) added,
# critical added, hit limit, magic (base, level x2, spirit divisors low/high,
# weapon multipliers low/high))
_NC = {
    # Stinger
    0x92: (
        ASSASSIN, 'hit', None,
        ((10,25),(14,30),(18,35),(22,40),(26,45),(30,50),(34,55),(38,60),(42,65),(46,70)),
        None, _TWELVE, None),
    # Running Hit
    0x93: (
        ASSASSIN, 'hit', (12,15,18,21,24,27,30,33,36,39), None, None, _TWELVE,
        None),
    # Wisp
    0x94: (ASSASSIN, 'debuff', None, None, None, _TWELVE, None),
    # Venom Talon
    0x95: (
        ASSASSIN, 'hit', (10,14,18,22,25,28,31,34,37,40), None, None, _TWELVE,
        None),
    # Soul Shock
    0x97: (ASSASSIN, 'debuff', None, None, None, _TWELVE, None),
    # Sore Sword
    0x98: (
        ASSASSIN, 'hit', (47,52,57,62,67,72,77,82,87,92), None, None, _TWELVE,
        None),
    # Beat Up
    0x99: (
        ASSASSIN, 'area', (55,60,65,70,75,80,85,90,95,100), None, None, (6,) *
        10, None),
    # Blind
    0x9B: (
        ASSASSIN, 'hit', (10,20,30,40,50,60,70,80,90,100), None, None, _TWELVE,
        None),
    # Frost Wind
    0x9C: (
        ASSASSIN, 'hit', (10,23,36,49,62,75,88,101,114,127), None, None,
        _TWELVE, None),
    # Pollution
    0x9D: (
        ASSASSIN, 'debuff', None,
        ((43,47),(46,51),(49,55),(52,59),(55,63),(58,67),(61,71),(64,75),(67,79),(70,83)),
        None, (3, 3, 3, 4, 4, 4, 5, 5, 5, 5), None),
    # Pasting Shadow
    0x9E: (
        ASSASSIN, 'hit', (15,30,45,60,75,90,105,120,135,150), None, None,
        _TWELVE, None),
    # Shadow Bomb
    0x9F: (
        ASSASSIN, 'area', (40,50,60,70,80,90,100,110,120,130),
        ((300,350),(320,380),(340,410),(360,440),(380,470),(400,500),(420,530),(440,560),(460,590),(480,620)),
        None, (5, 5, 6, 6, 7, 7, 8, 8, 9, 9), None),
    # Rising Slash
    0xA3: (
        ASSASSIN, 'hit', (120,160,200,240,280,320,360,400,440,480), None, None,
        _TWELVE, None),
    # Violent Stab
    0xA4: (
        ASSASSIN, 'hit', (40,80,120,160,200,240,280,320,360,400), None, None,
        _TWELVE, None),
    # Storm
    0xA5: (
        ASSASSIN, 'hit', (100,130,160,190,220,260,300,340,380,420), None, None,
        _TWELVE, None),
    # Dark Bolt
    0xB3: (
        SHAMAN, 'magic', None, None, None, _TWELVE,
        (((7,20),(10,23),(13,26),(16,29),(19,32),(22,35),(25,38),(28,41),(31,44),(34,47)),(0,0,0,0,0,0,0,0,0,0),(8,8,8,8,8,8,8,8,8,8),(6,6,6,6,6,6,6,6,6,6),(1,1,1,2,2,2,3,3,3,4),(1,1,1,2,2,2,3,3,3,4))),
    # Dark Wave
    0xB4: (
        SHAMAN, 'magic_area', None, None, None, _TWELVE,
        (((20,45),(24,51),(28,57),(32,63),(36,69),(40,75),(44,81),(48,87),(52,93),(56,99)),(1,1,1,2,2,2,4,4,4,6),(6,6,6,6,6,6,6,6,6,6),(4,4,4,4,4,4,4,4,4,4),(0,0,0,0,0,0,0,0,0,0),(0,0,0,0,0,0,0,0,0,0))),
    # Curse Lazy
    0xC2: (SHAMAN, 'debuff', None, None, None, _TWELVE, None),
    # Spiritual Flare
    0xA6: (
        SHAMAN, 'magic_area', None, None, None, _TWELVE,
        (((30,45),(33,53),(36,61),(39,69),(42,77),(45,85),(48,93),(51,101),(54,109),(57,117)),(1,1,1,1,1,1,1,1,1,1),(5,5,5,4,4,4,3,3,3,2),(4,4,4,3,3,3,2,2,2,1),(0,0,0,0,0,0,0,0,0,0),(0,0,0,0,0,0,0,0,0,0))),
    # Soul Manacle
    0xA7: (SHAMAN, 'debuff', None, None, None, _TWELVE, None),
    # Chasing Hunt
    0xB5: (SHAMAN, 'debuff', None, None, None, _TWELVE, None),
    # Land Of Ghost
    0xAA: (
        SHAMAN, 'magic_area', None, None, None, _TWELVE,
        (((50,75),(60,90),(70,105),(80,120),(90,135),(100,150),(110,165),(120,180),(130,195),(140,210)),(1,1,1,1,1,1,1,1,1,1),(6,6,6,6,6,6,6,6,6,6),(3,3,3,3,3,3,3,3,3,3),(1,1,1,2,2,2,3,3,3,4),(1,1,1,2,2,2,3,3,3,4))),
    # Haunt
    0xAB: (
        SHAMAN, 'magic', None,
        ((85,115),(91,123),(97,131),(103,139),(109,147),(115,155),(121,163),(127,171),(133,179),(139,187)),
        None, _TWELVE, None),
    # Scratch
    0xAC: (
        SHAMAN, 'magic', None, None, None, _TWELVE,
        (((120,164),(128,173),(136,182),(144,191),(152,200),(160,209),(168,218),(176,227),(184,236),(192,245)),(1,1,1,1,1,1,1,1,1,1),(6,6,6,6,6,6,6,6,6,6),(3,3,3,3,3,3,3,3,3,3),(1,1,1,2,2,2,3,3,3,4),(1,1,1,2,2,2,3,3,3,4))),
    # Judgement
    0xAE: (
        SHAMAN, 'magic', None, None, None, _TWELVE,
        (((120,160),(130,175),(140,190),(150,205),(160,220),(170,235),(180,250),(190,265),(200,280),(210,295)),(1,1,1,1,1,1,1,1,1,1),(3,3,3,3,3,3,3,3,3,3),(2,2,2,2,2,2,2,2,2,2),(1,1,1,2,2,2,3,3,3,4),(2,2,2,3,3,3,4,4,4,5))),
    # Mourning Of Pray
    0xB7: (
        SHAMAN, 'magic_area', None, None, None, _TWELVE,
        (((332,390),(347,406),(362,422),(377,438),(392,454),(407,470),(422,486),(437,502),(452,518),(467,534)),(2,2,2,2,2,2,2,2,2,2),(3,3,3,3,3,3,3,3,3,3),(2,2,2,2,2,2,2,2,2,2),(1,1,2,2,3,3,4,4,5,5),(1,1,2,2,3,3,4,4,5,5))),
    # Press Of Deity
    0xBA: (
        SHAMAN, 'magic_area', None, None, None, _TWELVE,
        (((450,510),(490,550),(530,590),(570,630),(610,670),(650,710),(690,750),(730,790),(770,830),(810,870)),(2,2,2,2,2,2,2,2,2,2),(2,2,2,2,2,2,2,2,2,2),(1,1,1,1,1,1,1,1,1,1),(2,2,3,3,4,4,5,5,6,6),(2,2,3,3,4,4,5,5,6,6))),
    # Ghostly Nail
    0xBB: (
        SHAMAN, 'magic', None, None, None, _TWELVE,
        (((520,630),(570,680),(620,730),(670,780),(720,830),(770,880),(820,930),(870,980),(920,1030),(970,1080)),(2,2,2,2,2,2,2,2,2,2),(2,2,2,2,2,2,2,2,2,2),(1,1,1,1,1,1,1,1,1,1),(4,5,6,7,8,9,10,11,12,13),(4,5,6,7,8,9,10,11,12,13))),
    # Low kick
    0xC3: (
        MARTIAL_ARTIST, 'hit', None,
        ((12,23),(16,28),(20,33),(24,38),(28,43),(32,48),(36,53),(40,58),(44,63),(48,68)),
        None, _TWELVE, None),
    # Double Backspin Blow
    0xC4: (
        MARTIAL_ARTIST, 'hit', (13,16,19,22,25,28,31,34,37,40), None, None,
        _TWELVE, None),
    # Hyper Punch
    0xC5: (
        MARTIAL_ARTIST, 'hit', (30,42,54,66,78,90,102,114,126,138), None, None,
        _TWELVE, None),
    # Twister Kick
    0xC7: (
        MARTIAL_ARTIST, 'hit', (13,18,23,28,33,38,43,48,53,58), None,
        (5,7,9,11,13,16,19,22,25,28), _TWELVE, None),
    # Elbow Rush
    0xC8: (
        MARTIAL_ARTIST, 'hit', (5,13,21,29,37,45,53,61,69,77), None, None,
        _TWELVE, None),
    # Tiger Cannon
    0xC9: (
        MARTIAL_ARTIST, 'hit', (35,43,51,59,67,75,83,91,99,107), None, None,
        _TWELVE, None),
    # War Cry
    0xCA: (MARTIAL_ARTIST, 'debuff', None, None, None, _TWELVE, None),
    # Leap Smash
    0xCB: (
        MARTIAL_ARTIST, 'hit', (50,55,60,65,70,75,80,85,90,95), None, None,
        _TWELVE, None),
    # Barrage
    0xBD: (
        MARTIAL_ARTIST, 'hit', (7,13,19,25,31,37,43,49,55,61), None, None,
        _TWELVE, None),
    # Shoulder Charge
    0xBF: (
        MARTIAL_ARTIST, 'hit', (15,24,33,42,51,60,69,78,87,96), None,
        (12,14,16,18,20,22,24,26,28,30), _TWELVE, None),
    # Typhoon Kick
    0xCC: (
        MARTIAL_ARTIST, 'hit', (15,28,41,54,67,80,93,106,119,132), None, None,
        _TWELVE, None),
    # Hunting Hawk
    0xCD: (
        MARTIAL_ARTIST, 'hit', (65,90,115,140,165,190,215,240,265,290), None,
        None, _TWELVE, None),
    # Line Break
    0xCE: (
        MARTIAL_ARTIST, 'area', (35,55,75,95,115,135,155,175,195,215),
        ((150,200),(170,230),(190,260),(210,290),(230,320),(250,350),(270,380),(290,410),(310,440),(330,470)),
        None, (5, 5, 6, 6, 7, 7, 8, 8, 9, 9), None),
}

# The job a skill belongs to: by the code's high nibble, except the fifth rank
# and the new classes.
_GROUP_JOB = {0x0: MECHANICIAN, 0x1: PIKEMAN, 0x2: FIGHTER, 0x4: ARCHER,
              0x5: KNIGHT, 0x6: ATALANTA, 0x7: PRIESTESS, 0x8: MAGICIAN}
_TIER5_JOB = {
    job: codes for job, codes in (
        (FIGHTER, (DOWN_HIT, POWER_DASH, MORTAL_BLOW, BLOODY_BERSERKER)),
        (MECHANICIAN, (LAND_MINING, ROLLING_SMASH, POWER_ENHANCEMENT)),
        (PIKEMAN, (DANCING_REAPER, FINAL_SPEAR, AMPLIFIED, SIDE_SPIN_ATTACK)),
        (ARCHER, (EVADE_SHOT, THUNDER_ROPE, NATURE_SPLASH, CIRCLE_TRAP)),
        (KNIGHT, (SOUL_BREAKER, CRESCENT_MOON, SAINT_BLADE)),
        (ATALANTA, (GALAXY_COUP, SNIPPY_FEAR)),
        (PRIESTESS, (SPIRIT_IMPACT, PIERCING_ICE, SUMMON_RAMIEL)),
        (MAGICIAN, (SILRAPHIM, VIS_TENUS, PRIMA_IGNIS, THIRD_ANIMA)),
    )
}
_JOB_OF = {code: job for job, codes in _TIER5_JOB.items() for code in codes}
_JOB_OF.update({code: entry[0] for code, entry in _NC.items()})

# single-target strikes: (damage added %, critical chance added), per rank
_STRIKES = {
    RAVING: (_RAVING, None),
    IMPACT: (_IMPACT, None),
    CRITICAL_HIT: (None, _CRITICAL_HIT_CRIT),
    JUMPING_CRASH: (_JUMPING_CRASH, None),
    WIND_ARROW: (_WIND_ARROW, None),
    AVALANCHE: (_AVALANCHE, None),
    TRIPLE_IMPACT: (_TRIPLE_IMPACT, None),
    BRUTAL_SWING: (_BRUTAL_SWING, None),
    RAGEOF_ZECRAM: (_RAGEOF_ZECRAM, None),
    DOUBLE_CRASH: (_DOUBLE_CRASH, _DOUBLE_CRASH_CRIT),
    TWIST_JAVELIN: (_TWIST_JAVELIN, None),
    GRAND_SMASH: (_GRAND_SMASH, None),
    AVANGING_CRASH: (_AVANGING_CRASH, None),
    BONE_SMASH: (_BONE_SMASH, None),
    CHAIN_LANCE: (_CHAIN_LANCE, None),
    GRAND_CROSS: (_GRAND_CROSS, None),
    DESTROYER: (_DESTROYER, _DESTROYER_CRIT),
    DOWN_HIT: (_DOWN_HIT, None),
    POWER_DASH: (_POWER_DASH, None),
    SNIPPY_FEAR: (_SNIPPY_FEAR, _SNIPPY_FEAR_CRIT),
    SOUL_BREAKER: (_SOUL_BREAKER, None),
    CRESCENT_MOON: (_CRESCENT_MOON, None),
    SAINT_BLADE: (_SAINT_BLADE, None),
    EVADE_SHOT: (_EVADE_SHOT, None),
    THUNDER_ROPE: (_THUNDER_ROPE, None),
    DANCING_REAPER: (_DANCING_REAPER, None),
    SIDE_SPIN_ATTACK: (_SIDE_SPIN_ATTACK, None),
    ROLLING_SMASH: (_ROLLING_SMASH, None),
    SHADOW_MASTER: (_SHADOW_MASTER, None),
    PHOENIX_SHOT: (_PHOENIX_SHOT, None),
    DIVINE_PIERCING: (_DIVINE_PIERCING, None),
    VENGEANCE: (_VENGEANCE, None),
}

# magic: (table, level divisor, spirit divisor low and high, weapon divisor)
_MAGIC = {
    FIRE_BOLT: (_FIRE_BOLT, 0, 8, 6, 3),
    DEAD_RAY: (_DEAD_RAY, 2, 4, 2, 1),
    HOLY_BOLT: (_HOLY_BOLT, 0, 8, 6, 3),
    MULTI_SPARK: (_MULTI_SPARK, 0, 8, 6, 3),
    VIGOR_BALL: (_VIGOR_BALL, 2, 6, 3, 0),
    DIVINE_LIGHTNING: (_DIVINE_LIGHTNING, 2, 6, 3, 0),
    GLACIAL_SPIKE: (_GLACIAL_SPIKE, 2, 6, 3, 0),
    CHAIN_LIGHTNING: (_CHAIN_LIGHTNING, 3, 6, 3, 3),
    FIRE_BALL: (_FIRE_BALL, 2, 6, 4, 0),
    COLUMN_OF_WATER: (_COLUMN_OF_WATER, 2, 6, 3, 0),
    DIASTROPHISM: (_DIASTROPHISM, 2, 6, 3, 0),
    FLAME_WAVE: (_FLAME_WAVE, 2, 6, 3, 0),
    METEO: (_METEO, 3, 6, 3, 3),
}
# the fifth rank's single-target magic: (table, level divisor, weapon multiplier)
_TIER5_MAGIC = {
    SPIRIT_IMPACT: (_SPIRIT_IMPACT, 2, _SPIRIT_IMPACT_WEAPON),
    PIERCING_ICE: (_PIERCING_ICE, 2, (2,) * 10),
    SILRAPHIM: (_SILRAPHIM, 1, _SILRAPHIM_WEAPON),
    PRIMA_IGNIS: (_PRIMA_IGNIS, 1, _PRIMA_IGNIS_WEAPON),
}

# area skills whose damage is only the rank's table: the level added to the high end
_AREA_TABLE = {
    PIKEWIND: (_PIKEWIND, 0),
    GROUND_PIKE: (_GROUND_PIKE, 0),
    SWORD_BLAST: (_SWORD_BLAST, 2),
    SHIELD_STRIKE: (_SHIELD_STRIKE, 5),
    IMPULSION: (_IMPULSION, 0),
    ENCHANT_WEAPON: (_ENCHANT_WEAPON, 0),
}
# area skills that add a percentage to a weapon roll: (table, aimed one too)
_AREA_WEAPON = {
    TORNADO: (_TORNADO, False),
    BRANDISH: (_BRANDISH, False),
    PIERCING: (_PIERCING, False),
    STORM_JAVELIN: (_STORM_JAVELIN, False),
    PERFORATION: (_PERFORATION, False),
    PHOENIX_SHOT: (_PHOENIX_SHOT, False),
    SWORD_OF_JUSTICE: (_SWORD_OF_JUSTICE, False),
    X_RAGE: (_X_RAGE, False),
    GALAXY_COUP: (_GALAXY_COUP, True),
    NATURE_SPLASH: (_NATURE_SPLASH, True),
    CIRCLE_TRAP: (_CIRCLE_TRAP, True),
}
# weapon roll + % on the aimed one, the rank's table around: (%, table, hit limit)
_AREA_AIMED = {
    CYCLONE_STRIKE: (_CYCLONE_STRIKE, _CYCLONE_STRIKE_AREA, _CYCLONE_STRIKE_HITS),
    MORTAL_BLOW: (_MORTAL_BLOW, _MORTAL_BLOW_AREA, _MORTAL_BLOW_HITS),
    LAND_MINING: (_LAND_MINING, _LAND_MINING_AREA, _LAND_MINING_HITS),
}
_SPLASH_CRITS = (PERFORATION, *_AREA_AIMED)

_FIRE = (FIRE_BOLT, FIRE_BALL, FLAME_WAVE, METEO, RAGEOF_ZECRAM, FIRE_JAVELIN)
_LIGHTNING = (CHAIN_LIGHTNING, ELEMENTAL_SHOT, SPARK_SHIELD, MAGNETIC_SPHERE)
_ICE = (COLUMN_OF_WATER,)
# elements only the blows around carry, not the aimed one
_SPLASH_ELEMENT = {
    BOMB_SHOT: "fire",
    SPARK: "lightning",
    IMPULSION: "lightning",
    LIGHTNING_JAVELIN: "lightning",
    DIVINE_LIGHTNING: "lightning",
    ENCHANT_WEAPON: "lightning",
    GROUND_PIKE: "ice",
    GLACIAL_SPIKE: "ice",
}
# only a share of these blows meets the resistance
_RESIST_DIVISOR = {METEO: 2, DIVINE_LIGHTNING: 10}


class Strike(NamedTuple):
    power: int
    critical: int
    element: str | None = None
    part: int | None = None  # how much of it the resistance answers; None: all


def _unpack(skill_code: int) -> tuple[int, int, int]:
    """(skill, rank from 0 or -1 when invalid, parameter)."""
    point = ((skill_code >> 8) & 0xF) - 1
    return skill_code & 0xFF, point if 0 <= point < 10 else -1, (skill_code >> 12) & 0xF


def skill_allowed(skill_code: int, character_level: int) -> bool:
    """rsCheckSkillLevel: the level each rank of skills opens at."""
    skill = skill_code & 0xFF
    if skill >= 0xC0 or skill in (PIKEWIND, ENCHANT_WEAPON):
        return True
    slot = skill & 0xF
    need = 59 if slot == 0 or slot >= 0xD else 39 if slot >= 9 else 19 if slot >= 5 else 9
    return character_level >= need


def _wrong_job(skill: int, job: int) -> bool:
    """A job of 0 is one the server does not know: not checked."""
    wanted = _JOB_OF.get(skill, _GROUP_JOB.get(skill >> 4))
    return bool(job) and skill != ENCHANT_WEAPON and wanted not in (None, job)


def _roll(rng: random.Random, low: int, high: int) -> int:
    return rng.randint(low, max(low, high))


def _magic(
    skill: int,
    point: int,
    spirit: int,
    weapon: tuple[int, int],
    level: int,
    rng: random.Random,
    boost: int = 0,
) -> int:
    table, level_div, spirit_low, spirit_high, weapon_div = _MAGIC[skill]
    low, high = (value + value * boost // 100 for value in table[point])
    if level_div:
        low += level // level_div
        high += level // level_div
    if weapon_div:
        low += weapon[0] // weapon_div
        high += weapon[1] // weapon_div
    return _roll(rng, low + spirit // spirit_low, high + spirit // spirit_high)


def _new_class_magic(entry, point, level, spirit, weapon) -> tuple[int, int]:
    """NC_MagicPower."""
    _, _, _, flat, _, _, magic = entry
    if not magic:
        return flat[point]
    base, per_level, spirit_low, spirit_high, weapon_low, weapon_high = magic
    low, high = base[point]
    add = level * per_level[point] // 2
    low += add + spirit // spirit_low[point] + weapon[0] * weapon_low[point]
    high += add + spirit // spirit_high[point] + weapon[1] * weapon_high[point]
    return low, high


def attack_skill(
    skill_code: int,
    power: int,
    critical: int,
    *,
    attack: tuple[int, int],
    weapon: tuple[int, int],
    spirit: int,
    character_level: int,
    rng: random.Random,
    job: int = 0,
    motion: int = 0,
    monster_life: int = 0,
    boss: bool = False,
    buffs: dict | None = None,
    now: float = 0.0,
) -> Strike | None:
    """rsSetSkillAttack: what a skill makes of one blow at one monster.

    ``power`` is the roll of ``attack``. None when the blow must not land. A code
    that is not listed stays the weapon blow it came as.
    """
    skill, point, param = _unpack(skill_code)
    if point < 0 or _wrong_job(skill, job):
        return None
    buffs = buffs or {}
    element = "fire" if skill == RAGEOF_ZECRAM else None

    if skill in _NC:
        entry = _NC[skill]
        _, kind, percent, flat, crits, _, _ = entry
        if kind == "hit":
            if percent:
                power += power * percent[point] // 100
            if flat:
                power += _roll(rng, *flat[point])
            return Strike(power, critical + (crits[point] if crits else 0))
        if kind == "magic":
            low, high = _new_class_magic(entry, point, character_level, spirit, weapon)
            return Strike(_roll(rng, low, high), 0)
        return None
    if skill in (HEALING, GREAT_HEALING, HOLY_INCANTATION, ASSASSIN_EYE):
        return None  # no damage of their own

    if skill in _STRIKES:
        percent, crits = _STRIKES[skill]
        if percent:
            power += power * percent[point] // 100
        if crits:
            critical += crits[point]
        if skill == AVALANCHE:
            critical >>= 1
        elif skill == TRIPLE_IMPACT and motion == 2:
            critical = 0
        elif skill == BRUTAL_SWING:
            critical += critical * _BRUTAL_SWING_CRIT[point] // 100
        elif skill == AVANGING_CRASH and 0 < weapon[0] <= 10:
            # Power2 carries the Brutal Swing rank
            critical += _BRUTAL_SWING_CRIT[min(weapon[0], 9)] // 2
    elif skill == CHARGING_STRIKE:
        table = _CHARGED_STRIKE if weapon[0] else _CHARGING_STRIKE
        power += power * table[point] // 100
    elif skill == PERFECT_AIM:
        power += _PERFECT_AIM[point] + character_level // _PERFECT_AIM_LEVEL[point]
    elif skill == VIGOR_SPEAR:
        power += _roll(rng, *_VIGOR_SPEAR[point]) + character_level // 2
    elif skill == FIRE_JAVELIN:
        fire = _roll(rng, *_FIRE_JAVELIN[point])
        return Strike(power + fire + character_level // 3, critical, "fire", fire)
    elif skill == ELEMENTAL_SHOT:
        if param == 0:
            fire = _roll(rng, *_ELEMENTAL_SHOT_FIRE[point])
            return Strike(power + fire, 0, "fire", fire)
    elif skill == SPLIT_JAVELIN:
        if not 0 <= weapon[0] <= _SPLIT_JAVELIN_COUNT[point]:
            return None
        rolls = (_roll(rng, *attack) for _ in range(weapon[0]))
        return Strike(
            sum(one + one * _SPLIT_JAVELIN[point] // 100 for one in rolls), 0
        )
    elif skill in (FIRE_BOLT, DEAD_RAY, HOLY_BOLT, MULTI_SPARK, VIGOR_BALL):
        if skill == VIGOR_BALL and not (attack[0] > weapon[0] and attack[1] > weapon[1]):
            return None
        boost = _buff(buffs, SPIRIT_ELEMENTAL, now) or 0
        if skill not in (FIRE_BOLT, DEAD_RAY):
            boost = 0
        power = _magic(skill, point, spirit, weapon, character_level, rng, boost)
        if skill == MULTI_SPARK:
            power *= min(param, _MULTI_SPARK_COUNT[point])
        return Strike(power, 0, "fire" if skill == FIRE_BOLT else None)
    elif skill in _TIER5_MAGIC:
        table, level_div, times = _TIER5_MAGIC[skill]
        low, high = table[point]
        level = character_level // level_div
        power = _roll(
            rng,
            low + spirit // 2 + level + weapon[0] * times[point],
            high + spirit + level + weapon[1] * times[point],
        )
        return Strike(power, critical if skill == PRIMA_IGNIS else 0)
    elif skill == VIS_TENUS:
        percent = _VIS_TENUS[point] // (4 if boss else 1)
        return Strike(max(1, monster_life * percent // 100), 0)
    elif skill == IMPULSION:
        return Strike(_roll(rng, *_IMPULSION[point]), 0)
    elif skill in (FALCON, SPARK_SHIELD, MAGNETIC_SPHERE, SUMMON_MUSPELL, DANCING_SWORD):
        # these blows exist only while their buff does, with its numbers
        held = _buff(buffs, skill, now)
        if held is None:
            return None
        if skill == DANCING_SWORD:
            if attack[0] < weapon[0] or attack[1] < weapon[1]:
                return None
            element, low, high = held
            return Strike(
                _roll(
                    rng,
                    low + weapon[0] // 3 + spirit // 8,
                    high + weapon[1] // 3 + spirit // 6,
                ),
                0,
                element,
            )
        if skill == FALCON:
            nature = _buff(buffs, FORCE_OF_NATURE, now)
            return Strike(_roll(rng, *held) + (nature[1] if nature else 0), 0)
        element = None if skill == SUMMON_MUSPELL else "lightning"
        return Strike(_roll(rng, *held), 0, element)
    return Strike(power, critical, element)


def skill_damage(
    skill_code: int,
    spirit: int,
    extra: tuple[int, int],
    character_level: int,
    rng: random.Random,
    *,
    attack: tuple[int, int] = (0, 0),
    job: int = 0,
    targets: int = 0,
    buffs: dict | None = None,
    now: float = 0.0,
) -> tuple[int, int] | None:
    """rsSetSkillRangeAttack: (damage to each one around, to the aimed one).

    ``attack`` is the character's damage and ``extra`` the Power2 the skill
    sends. None when the area skill does no damage or must not land.
    """
    skill, point, param = _unpack(skill_code)
    if point < 0 or _wrong_job(skill, job):
        return None
    level = character_level
    buffs = buffs or {}

    def weapon_roll() -> int:
        return _roll(rng, *attack)

    def plus(value: int, percent: int) -> int:
        return value + value * percent // 100

    if skill in _NC:
        entry = _NC[skill]
        _, kind, percent, flat, _, hits, _ = entry
        if targets > hits[point] + 1:
            return None
        if kind == "area":
            power = weapon_roll()
            if percent:
                power = plus(power, percent[point])
            if flat:
                power += _roll(rng, *flat[point])
        elif kind == "magic_area":
            low, high = _new_class_magic(entry, point, level, spirit, extra)
            power = _roll(rng, low, high)
        elif kind == "debuff":
            power = 1
        else:
            return None
        return power, power
    if skill in _AREA_TABLE:
        if skill == ENCHANT_WEAPON and _buff(buffs, ENCHANT_WEAPON, now) is None:
            return None
        table, level_div = _AREA_TABLE[skill]
        low, high = table[point]
        return _roll(rng, low, high + (level // level_div if level_div else 0)), 0
    if skill in _AREA_WEAPON:
        table, aimed = _AREA_WEAPON[skill]
        power = plus(weapon_roll(), table[point])
        return power, power if aimed else 0
    if skill in _AREA_AIMED:
        percent, table, hits = _AREA_AIMED[skill]
        if targets > hits[point] + 1:
            return None
        return _roll(rng, *table[point]), plus(weapon_roll(), percent[point])
    if skill in (FIRE_BALL, COLUMN_OF_WATER, DIASTROPHISM, FLAME_WAVE, METEO,
                 DIVINE_LIGHTNING, GLACIAL_SPIKE, CHAIN_LIGHTNING):
        if skill == DIVINE_LIGHTNING and targets > _DIVINE_LIGHTNING_HITS[point]:
            return None
        if skill == CHAIN_LIGHTNING and targets > _CHAIN_LIGHTNING_HITS[point]:
            return None
        if skill == DIASTROPHISM and (attack[0] < extra[0] or attack[1] < extra[1]):
            return None
        boost = 0
        if _JOB_OF.get(skill, _GROUP_JOB.get(skill >> 4)) == MAGICIAN:
            boost = _buff(buffs, SPIRIT_ELEMENTAL, now) or 0
        power = _magic(skill, point, spirit, extra, level, rng, boost)
        if skill in (FIRE_BALL, COLUMN_OF_WATER):
            return power * 70 // 100, power
        return power, 0
    if skill == SPARK:
        return _roll(rng, *_SPARK[point]) + level // 5, 0
    if skill == MECHANIC_BOMB:
        power = _roll(rng, *_MECHANIC_BOMB[point]) >> 1
        return power, power
    if skill == GREAT_SMASH:
        power = _roll(rng, attack[0], attack[1] + spirit // 5)
        power = (power + _GREAT_SMASH[point]) >> 1
        return power, power
    if skill == ARROWOF_RAGE:
        return weapon_roll() + level // _ARROWOF_RAGE[point], 0
    if skill == RAGEOF_ZECRAM:
        return plus(weapon_roll(), _RAGEOF_ZECRAM[point]) >> 1, 0
    if skill == EXPANSION:
        return plus(plus(weapon_roll(), _EXPANSION[point]), 5 * (point + 1)), 0
    if skill == VENOM_SPEAR:
        if targets > _VENOM_SPEAR_HITS[point]:
            return None
        return _roll(rng, extra[0] >> 1, extra[1] >> 1), 0
    if skill == ELEMENTAL_SHOT:
        if param != 1:
            return None
        return _roll(rng, *_ELEMENTAL_SHOT_LIGHTNING[point]), weapon_roll()
    if skill == BOMB_SHOT:
        aimed = plus(weapon_roll(), _BOMB_SHOT[point])
        return _roll(rng, *_BOMB_SHOT_AREA[point]), aimed
    if skill == LIGHTNING_JAVELIN:
        low, high = _LIGHTNING_JAVELIN[point]
        aimed = _roll(rng, attack[0], attack[1] + level // 3)
        return _roll(rng, low, high + level // 3), aimed
    if skill == FINAL_SPEAR:
        if targets > 13:
            return None
        power = weapon_roll() + _roll(rng, *_FINAL_SPEAR[point])
        return power, power
    if skill in (SOUL_SUCKER, EXTINCTION):
        # ponytail: they take a share of the monster's life and spare or pick
        # the undead, which the server cannot tell apart: a weapon blow meanwhile
        return weapon_roll(), 0
    return None


def range_critical(skill_code: int, around: bool) -> bool:
    """Whether this blow of an area skill may still crit."""
    skill = skill_code & 0xFF
    return skill in _SPLASH_CRITS if around else skill == LIGHTNING_JAVELIN


def skill_element(skill_code: int, around: bool = False) -> str | None:
    """Which of a monster's resistances answers this skill.

    ``around`` is a blow on one of the monsters an area skill lists.
    """
    skill = skill_code & 0xFF
    if skill in _FIRE:
        return "fire"
    if skill in _LIGHTNING:
        return "lightning"
    if skill in _ICE:
        return "ice"
    return _SPLASH_ELEMENT.get(skill) if around else None


def resisted(power: int, monster, element: str | None, part: int) -> int:
    """monster_takes' resistance rule, on only ``part`` of the blow."""
    if not element:
        return power
    resistance = getattr(monster, "resist_" + element)
    return max(0, power - part * max(-100, min(100, resistance)) // 100)


def resist_part(skill_code: int, power: int) -> int | None:
    """The share of an area blow the resistance answers; None: all of it."""
    divisor = _RESIST_DIVISOR.get(skill_code & 0xFF)
    return power // divisor if divisor else None


def _buff(buffs: dict, code: int, now: float):
    held = buffs.get(code)
    return held[1] if held and now < held[0] else None


# buff: (seconds per rank, value per rank) for the plain ones
_BUFFS = {
    SPIRIT_ELEMENTAL: (_SPIRIT_ELEMENTAL_TIME, _SPIRIT_ELEMENTAL),
    THIRD_ANIMA: (_THIRD_ANIMA_TIME, _THIRD_ANIMA),
    POWER_ENHANCEMENT: (_POWER_ENHANCEMENT_TIME, _POWER_ENHANCEMENT),
    AMPLIFIED: (_AMPLIFIED_TIME, _AMPLIFIED),
    GODS_BLESS: (_GODS_BLESS_TIME, _GODS_BLESS),
    BERSERKER: (_BERSERKER_TIME, _BERSERKER),
    BLOODY_BERSERKER: (_BLOODY_BERSERKER_TIME, _BLOODY_BERSERKER),
    VANISH: (_VANISH_TIME, _VANISH),
    FORCE_OF_NATURE: (_FORCE_OF_NATURE_TIME, _FORCE_OF_NATURE),
    ENCHANT_WEAPON: (_ENCHANT_WEAPON_TIME, (True,) * 10),
    FALCON: (_FALCON_TIME, _FALCON),
    MAGNETIC_SPHERE: (_MAGNETIC_SPHERE_TIME, _MAGNETIC_SPHERE),
    SUMMON_MUSPELL: (_SUMMON_MUSPELL_TIME, _SUMMON_MUSPELL),
    SUMMON_RAMIEL: (_SUMMON_RAMIEL_TIME, _SUMMON_RAMIEL),
}


def cast_buff(
    buffs: dict, skill_code: int, sparam: int, job: int, now: float
) -> None:
    """Remember a buff the damage depends on (rsRecvProcessSkill).

    ponytail: only the caster's own; party-wide ones do not reach the others.
    """
    skill, point, _ = _unpack(skill_code)
    if point < 0 or _wrong_job(skill, job):
        return
    ranked = 0 < sparam <= 10  # the rank of the skill this one builds on
    if skill in _BUFFS:
        seconds, values = _BUFFS[skill]
        value = values[point]
    elif skill == GOLDEN_FALCON and ranked:
        seconds = _GOLDEN_FALCON_TIME
        value = tuple(v * _GOLDEN_FALCON[point] // 100 for v in _FALCON[sparam - 1])
    elif skill == SPARK_SHIELD:
        seconds = _SPARK_SHIELD_TIME
        value = (0, 0)
        if ranked:
            value = tuple(v * _SPARK_SHIELD[point] // 100 for v in _SPARK[sparam - 1])
    elif skill == DANCING_SWORD:
        seconds = _DANCING_SWORD_TIME
        element, table = (
            ("fire", _DANCING_SWORD_FIRE) if sparam & 0xFF else ("ice", _DANCING_SWORD_ICE)
        )
        value = (element, *table[point])
    else:
        return
    # the upgraded form takes the slot of the one it replaces
    slot = {GOLDEN_FALCON: FALCON, BLOODY_BERSERKER: BERSERKER,
            SUMMON_RAMIEL: SUMMON_MUSPELL}.get(skill, skill)
    buffs[slot] = (now + seconds[point], value)


def buffed(
    strike: Strike, buffs: dict, skill_code: int, job: int, now: float
) -> Strike:
    """rsSetSkillPlus: the running buffs on a single-target blow."""
    skill = skill_code & 0xFF
    power = strike.power
    for code in (POWER_ENHANCEMENT, AMPLIFIED, THIRD_ANIMA, VANISH):
        percent = _buff(buffs, code, now)
        if percent and (code != THIRD_ANIMA or (skill and job == MAGICIAN)):
            power += power * percent // 100
    buffs.pop(VANISH, None)  # the blow that leaves hiding spends it
    power += _buff(buffs, BERSERKER, now) or 0
    nature = _buff(buffs, FORCE_OF_NATURE, now)
    if nature and skill != FALCON:
        power += nature[0]
    power += _buff(buffs, GODS_BLESS, now) or 0
    return strike._replace(power=power)


def critical_hit(
    power: int,
    chance: int,
    character_level: int,
    monster_level: int,
    rng: random.Random,
) -> int:
    """GetCritical: 170% damage, the chance moved by the level gap."""
    if chance <= 0:
        return power
    if character_level > 0:
        chance += int((character_level - monster_level) * 25 / 100)
    return power * 170 // 100 if rng.randrange(100) < min(chance, 70) else power


def monster_takes(
    power: int,
    monster,
    character_level: int,
    element: str | None,
    rng: random.Random,
) -> int:
    """What is left of a blow after the monster (rsRecvAttackData_Old)."""
    gap = monster.level - character_level
    if character_level > 0 and gap > 20:
        gap += rng.randrange(gap - 20) if gap > 20 else 0
        if gap > 25:
            cap = 20 if character_level < 10 else character_level * 2
            if cap < power:
                power = rng.randint(cap // 2, cap)
    if element:
        resistance = getattr(monster, "resist_" + element)
        power -= power * max(-100, min(100, resistance)) // 100
    power -= power * monster.absorption // 100
    quarter = monster.life_max // 4
    if character_level > 0 and monster.level > character_level and power > quarter:
        power = rng.randint(monster.life_max // 8, quarter)
    return max(0, power)
