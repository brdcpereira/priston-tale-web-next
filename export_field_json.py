import json, re, struct
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import List, Optional, Tuple

FIELD_NAMES = (
    "fore-3", "fore-2", "fore-1", "village-2", "ruin-4", "ruin-3",
    "ruin-2", "ruin-1", "De-1", "village-1", "De-2", "De-3",
    "De-4", "dun-1", "dun-2", "dun-3", "office", "forever-fall-04",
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

print('Part 1: Base definitions and validation function')


def read_field_json(field_name: str, export_dir: Path) -> Optional[dict]:
    """Read a field JSON file with various naming conventions."""
    variations = [f"{field_name}.json", f"o_{field_name}.json"]
    for variation in variations:
        file_path = export_dir / variation
        if file_path.exists():
            try:
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if validate_json_format(data):
                    return data
                else:
                    print(f"  Invalid format in {file_path.name}")
            except Exception as e:
                print(f"  Error reading {file_path.name}: {e}")
    return None


def export_all_fields_to_json():
    """Export all field data to JSON files matching server format."""
    base_dir = Path("[project]/dist/server/GameServer/Field")
    export_dir = Path("./field_json_exports_server")
    export_dir.mkdir(exist_ok=True)

    spc_files = list(base_dir.rglob("*.spc"))
    spm_files = list(base_dir.rglob("*.spm"))
    print(f"Found {len(spc_files)} .spc, {len(spm_files)} .spm")

    all_field_data = {}
    for spc_file in spc_files:
        # Get clean field name matching server format
        fname = spc_file.name.replace(".spc", "")
        field_name = fname.replace(".ASE", "").replace(".ase", "")
        field_name = re.sub(r"^o_", "", field_name)
        field_name = re.sub(r"[^a-zA-Z0-9-]", "", field_name)

        # Try to match to known field names
        matched_name = None
        for known in FIELD_NAMES:
            if known.casefold() == field_name.casefold():
                matched_name = known
                break
        if matched_name:
            field_name = matched_name

        # Parse .spc
        script_name, positions = parse_spc_file(spc_file)
        # Simple position - use (0,0,0) if not found
        pos = positions if all(p != 0 for p in positions[:2]) else (0, 0, 0)

        npcs = [NpcPosition(name=field_name, script=script_name, position=pos, angle=(0, 0, 0), area=0)]

        # Find matching .spm
        spm_file = None
        for f in spm_files:
            if field_name in f.name:
                spm_file = f
                break

        # Parse .spm
        monsters = parse_spm_file(spm_file) if spm_file else []

        field_data = FieldData(name=field_name, area=0, npcs=npcs, monsters=monsters, player_positions=[])
        all_field_data[field_name] = asdict(field_data)
        print(f"Processed: {field_name} - NPCs: {len(npcs)}, Monsters: {len(monsters)}")

    # Write JSON files
    for field_name, data in all_field_data.items():
        output_file = export_dir / f"{field_name}.json"
        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        print(f"  Exported: {output_file.name}")

    print(f"Total: {len(all_field_data)} fields exported to {export_dir}")
    return export_dir


def validate_existing_json(export_dir: Path):
    """Validate existing JSON files against server format."""
    if not export_dir.exists():
        print("Directory not found")
        return

    json_files = list(export_dir.glob("*.json"))
    print(f"Found {len(json_files)} JSON files in {export_dir}")

    valid_count = 0
    invalid_count = 0
    for json_file in json_files:
        try:
            with open(json_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            if validate_json_format(data):
                valid_count += 1
                field_name = data.get("name", "")
                if field_name not in FIELD_NAMES:
                    print(f"  Note: {field_name} not in server FIELD_NAMES")
                print(f"  ✓ {json_file.name}")
            else:
                invalid_count += 1
                print(f"  ✗ {json_file.name} - INVALID")
        except Exception as e:
            invalid_count += 1
            print(f"  ✗ {json_file.name} - ERROR: {e}")

    print(f"Summary: {valid_count} valid, {invalid_count} invalid")


def parse_spc_file(filepath: Path) -> tuple:
    """Parse .spc file to extract script name and position data."""
    with open(filepath, "rb") as f:
        data = f.read()
    try:
        text = data.decode("cp949", errors="replace")
    except:
        text = data.decode("latin-1", errors="replace")
    script_name = ""
    ini_match = re.search(r"[a-zA-Z0-9_\-]+\.ini", text)
    if ini_match:
        script_name = ini_match.group(0)
    positions = [0, 0, 0]
    try:
        num_ints = len(data) // 4
        if num_ints > 0:
            ints = struct.unpack("<i" * num_ints, data)
            found = 0
            for val in ints:
                if val != 0 and found < 3:
                    positions[found] = val
                    found += 1
    except:
        pass
    return script_name, tuple(positions)


def parse_spm_file(filepath: Path) -> list:
    """Parse .spm file to extract monster spawn data."""
    monsters = []
    with open(filepath, "rb") as f:
        data = f.read()
    try:
        text = data.decode("cp949", errors="replace")
    except:
        text = data.decode("utf-8", errors="replace")
    for line in text.split("\r\n"):
        line = line.strip()
        if not line.startswith("*"):
            continue
        parts = line[1:].split("\t")
        if not parts:
            continue
        tag = parts[0].strip()
        if tag == "출연자":
            if len(parts) >= 3:
                try:
                    weight = int(parts[2])
                    name = parts[1].strip('"')
                    monsters.append({"name": name, "weight": weight, "min_interval": 0, "max_interval": 0, "spawn_count": 0, "actors": [name]})
                except:
                    pass
        elif tag == "출연자두목":
            if len(parts) >= 4:
                try:
                    boss_name = parts[1].strip('"')
                    boss_actor = parts[2].strip('"')
                    boss_params = tuple(int(p) for p in parts[3:])
                    monsters.append({"name": boss_name, "weight": 0, "min_interval": 0, "max_interval": 0, "spawn_count": 0, "actors": [boss_actor], "boss_params": boss_params})
                except:
                    pass
    return monsters


print("Part 1: Base definitions and validation function")

if __name__ == "__main__":
    # Export all fields to JSON
    export_dir = export_all_fields_to_json()

    # Validate existing JSON files
    print("\n=== Validating existing JSON files ===")
    validate_existing_json(export_dir)

    # Demonstrate reading a JSON file
    print("\n=== Demonstrating read_field_json function ===")
    # Test with a known field
    data = read_field_json("ruin-1", export_dir)
    if data:
        print(f"  Successfully read ruin-1.json")
        print(f"  Name: {data.get('name')}")
        print(f"  NPCs: {len(data.get('npcs', []))}")
        print(f"  Monsters: {len(data.get('monsters', []))}")
    else:
        print("  Could not read ruin-1.json")