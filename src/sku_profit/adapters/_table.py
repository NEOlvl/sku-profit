"""Общий разбор таблицы: поиск строки заголовков и столбцов по алиасам."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from ..io_utils import FileReadError, parse_number, read_rows
from ..messages import error
from ..normalize import fold

HEADER_SCAN_ROWS = 10


@dataclass
class Table:
    rows: list[tuple[int, dict[str, Any]]]  # (номер строки в файле, {логическое поле: значение})
    present: set[str]  # логические поля, найденные в файле


def is_blank(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def parse_decimal(value: Any, *, column: str, file: str, row: int) -> Decimal:
    """Число из ячейки; пусто = 0; нечисловое = E005."""
    try:
        return parse_number(value) or Decimal(0)
    except ValueError as exc:
        raise error("E005", value=value, column=column, file=file, row=row) from exc


def load_table(
    path: Path,
    spec: Mapping[str, tuple[Sequence[str], bool]],
    sheet: str | None = None,
) -> Table:
    """spec: логическое поле -> (алиасы по порядку, обязательное)."""
    try:
        rows = read_rows(path, sheet)
    except FileReadError as exc:
        text = str(exc)
        code = "E003" if "Неподдерживаемый" in text else "E002"
        raise error(code, file=path.name, reason=text) from exc

    aliases = {k: [fold(a) for a in v[0]] for k, v in spec.items()}

    def locate(row: list[Any]) -> dict[str, int]:
        cells = [fold(str(c)) if not is_blank(c) else "" for c in row]
        found: dict[str, int] = {}
        for logical, names in aliases.items():
            for name in names:
                if name in cells:
                    found[logical] = cells.index(name)
                    break
        return found

    best_idx, best = 0, {}
    for i, row in enumerate(rows[:HEADER_SCAN_ROWS]):
        found = locate(row)
        if len(found) > len(best):
            best_idx, best = i, found

    for logical, (names, required) in spec.items():
        if required and logical not in best:
            header = rows[best_idx] if rows else []
            found_headers = ", ".join(str(c).strip() for c in header if not is_blank(c))
            raise error("E001", file=path.name, logical=names[0], found=found_headers or "—")

    out: list[tuple[int, dict[str, Any]]] = []
    for r_idx in range(best_idx + 1, len(rows)):
        row = rows[r_idx]
        if all(is_blank(c) for c in row):
            continue
        out.append((r_idx + 1, {k: (row[i] if i < len(row) else None) for k, i in best.items()}))
    return Table(rows=out, present=set(best))
