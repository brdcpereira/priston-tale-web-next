"""Tabela de experiência reaproveitada para os 1000 níveis.

O cliente continua com a ``LevelTable.h`` de 200 níveis. Em vez de reescrever
a tabela, o servidor mapeia cada grupo de 5 níveis do novo cap (1000) para uma
linha antiga: ``row = ceil(level / 5)``, limitada a 200. Assim o nível 1000 usa
a linha 200 e a curva original é preservada.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Sequence
from pathlib import Path

EXP_TABLE_MAX = 200
LEVEL_MAX = 1000
LEVELS_PER_ROW = LEVEL_MAX // EXP_TABLE_MAX
DEFAULT_LEVEL_TABLE = (
    Path(__file__).resolve().parents[1]
    / "[project]"
    / "src"
    / "LevelTable.h"
)


def parse_level_table(text: str) -> tuple[int, ...]:
    """Extrai os valores da tabela, ignorando comentários ``//``."""
    rows: list[int] = []
    for raw in text.splitlines():
        line = raw.split("//", 1)[0]
        rows.extend(int(number) for number in re.findall(r"-?\d+", line))
    if not rows:
        raise ValueError("empty level table")
    return tuple(rows)


def table_row(level: int) -> int:
    """Linha da tabela antiga (1..200) usada por um nível do cap 1000."""
    if level < 1:
        level = 1
    row = (level + LEVELS_PER_ROW - 1) // LEVELS_PER_ROW
    return max(1, min(EXP_TABLE_MAX, row))


class ExperienceTable:
    def __init__(self, rows: Sequence[int]) -> None:
        if not rows:
            raise ValueError("experience table requires rows")
        self.rows = tuple(int(row) for row in rows)

    @classmethod
    def load(
        cls, path: str | Path = DEFAULT_LEVEL_TABLE
    ) -> ExperienceTable:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
        return cls(parse_level_table(text))

    def required(self, level: int) -> int:
        """EXP necessária para o nível informado (teto no nível 1000)."""
        index = table_row(level) - 1
        return self.rows[min(index, len(self.rows) - 1)]


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if not args:
        print("uso: python3 -m server.experience <nível> [nível...]")
        return 2
    table = ExperienceTable.load()
    for value in args:
        level = int(value)
        print(
            f"level={level} row={table_row(level)} "
            f"exp={table.required(level)}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
