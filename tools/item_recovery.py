"""Lista e restaura itens perdidos a partir do log de recuperação.

Exemplos::

    python3 tools/item_recovery.py list
    python3 tools/item_recovery.py show 0x30000001
    python3 tools/item_recovery.py restore 0x30000001 \\
        --record /caminho/Hero.sav --output /caminho/Hero.restored.sav
"""

from __future__ import annotations

import argparse
import base64
import binascii
import json
import struct
import sys
from pathlib import Path
from typing import Sequence

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from server.item_info import ITEM_INFO_SIZE, ItemInfo  # noqa: E402
from server.item_recovery import RecoveryRecord  # noqa: E402
from server.protocol import (  # noqa: E402
    RecordItem,
    append_record_item,
)

DEFAULT_LOG = (
    ROOT / "[project]" / "dist" / "server" / "DataServer" / "item_recovery.jsonl"
)


def load_records(path: Path) -> list[RecoveryRecord]:
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        try:
            records.append(RecoveryRecord.from_dict(json.loads(line)))
        except (ValueError, json.JSONDecodeError):
            continue
    return records


def find_record(
    records: Sequence[RecoveryRecord], serial: int
) -> RecoveryRecord | None:
    for record in records:
        if record.serial == serial:
            return record
    return None


def build_record_item(snapshot) -> RecordItem:
    info = b""
    if snapshot.info:
        try:
            info = base64.b64decode(snapshot.info, validate=True)
        except (binascii.Error, ValueError):
            info = b""
    if len(info) != ITEM_INFO_SIZE:
        built = ItemInfo()
        built.set_code(snapshot.code)
        built.set_name(snapshot.name)
        built.set(60, "<i", snapshot.weight)
        built.set(64, "<i", snapshot.price)
        built.seal(snapshot.head)
        info = built.to_bytes()
    checksum = struct.unpack_from("<I", info, 16)[0]
    return RecordItem(
        item_count=snapshot.count,
        x=0,
        y=0,
        position=snapshot.position,
        info=info,
        code=snapshot.code,
        head=snapshot.head,
        checksum=checksum,
        price=snapshot.price,
        weight=snapshot.weight,
        name=snapshot.name,
    )


def restore(
    record_path: Path,
    recovery: RecoveryRecord,
    output: Path,
    *,
    force: bool = False,
) -> Path:
    if output.exists() and not force:
        raise FileExistsError(f"{output} already exists (use --force)")
    data = record_path.read_bytes()
    patched = append_record_item(data, build_record_item(recovery.item))
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_bytes(patched)
    return output


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="item_recovery.py",
        description="Lista e restaura itens do log de recuperação",
    )
    parser.add_argument("--log", type=Path, default=DEFAULT_LOG)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="lista os itens registrados")
    show = commands.add_parser("show", help="mostra um item em JSON")
    show.add_argument("serial", type=lambda value: int(value, 0))
    restore_parser = commands.add_parser(
        "restore", help="recria o record com o item restaurado"
    )
    restore_parser.add_argument("serial", type=lambda value: int(value, 0))
    restore_parser.add_argument("--record", type=Path, required=True)
    restore_parser.add_argument("--output", type=Path, required=True)
    restore_parser.add_argument("--force", action="store_true")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not args.log.is_file():
        print(f"log não encontrado: {args.log}", file=sys.stderr)
        return 1
    records = load_records(args.log)
    if args.command == "list":
        for record in records:
            item = record.item
            print(
                f"{record.serial:08x} {record.source:8s} "
                f"{item.code:08x} head={item.head} x{item.count} "
                f"{item.name} char={record.character} "
                f"ts={record.timestamp}"
            )
        return 0
    record = find_record(records, args.serial)
    if record is None:
        print(f"serial não encontrado: 0x{args.serial:08x}", file=sys.stderr)
        return 1
    if args.command == "show":
        print(
            json.dumps(record.to_dict(), indent=2, ensure_ascii=False)
        )
        return 0
    try:
        output = restore(
            args.record, record, args.output, force=args.force
        )
    except (OSError, ValueError) as error:
        print(f"falha ao restaurar: {error}", file=sys.stderr)
        return 1
    print(
        f"item 0x{record.item.code:08x} restaurado em {output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
