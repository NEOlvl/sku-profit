"""Утилита `inspect` (этап 0): разбор реального файла детализации WB.

Печатает только в консоль, ничего не сохраняет.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from .io_utils import find_header_row, parse_number, read_rows, sheet_names

REASON_HINT = "обоснование"
ARTICLE_HINTS = ("артикул поставщика", "артикул продавца", "артикул")
BARCODE_HINT = "баркод"


def _col(headers: list[str], *hints: str) -> int | None:
    low = [h.strip().lower() for h in headers]
    for hint in hints:
        for i, h in enumerate(low):
            if hint in h:
                return i
    return None


def _cell(row: list[Any], i: int | None) -> Any:
    return row[i] if i is not None and i < len(row) else None


def _is_blank(v: Any) -> bool:
    return v is None or (isinstance(v, str) and not v.strip())


def _numeric_columns(headers: list[str], data: list[list[Any]]) -> list[int]:
    result = []
    for i in range(len(headers)):
        filled = ok = 0
        for row in data:
            v = _cell(row, i)
            if _is_blank(v):
                continue
            filled += 1
            try:
                if parse_number(v) is not None:
                    ok += 1
            except ValueError:
                pass
        if filled and ok / filled >= 0.9 and not _looks_like_id(headers[i]):
            result.append(i)
    return result


def _looks_like_id(header: str) -> bool:
    h = header.lower()
    return any(k in h for k in ("srid", "номер", "код", "баркод", "id", "дата", "%"))


def _fmt(d: Decimal) -> str:
    return f"{d:,.2f}".replace(",", " ")


def inspect_file(path: Path, sheet: str | None = None, rows_limit: int = 20) -> None:
    names = sheet_names(path)
    print(f"Файл: {path.name}")
    print(f"Листы: {', '.join(names)}")
    use = sheet or names[0]
    print(f"Разбираю лист: {use}")

    rows = read_rows(path, use)
    if not rows:
        print("Лист пустой.")
        return
    h_idx = find_header_row(rows)
    headers = [str(c).strip() if c is not None else "" for c in rows[h_idx]]
    data = [r for r in rows[h_idx + 1 :] if any(not _is_blank(c) for c in r)]
    print(f"Строка заголовков: {h_idx + 1}; строк данных: {len(data)}\n")

    print("Столбцы:")
    for i, h in enumerate(headers, 1):
        print(f"  {i:>3}. {h or '(без названия)'}")

    print(f"\nПервые {rows_limit} строк данных:")
    for r in data[:rows_limit]:
        print("  " + " | ".join("" if c is None else str(c) for c in r))

    num_cols = _numeric_columns(headers, data)
    reason_i = _col(headers, REASON_HINT)
    article_i = _col(headers, *ARTICLE_HINTS)
    barcode_i = _col(headers, BARCODE_HINT)

    print("\nСуммы по числовым столбцам (все строки):")
    for i in num_cols:
        total = Decimal(0)
        for r in data:
            v = _cell(r, i)
            if not _is_blank(v):
                total += parse_number(v) or Decimal(0)
        print(f"  {headers[i]}: {_fmt(total)}")

    if reason_i is None:
        print("\nСтолбец «Обоснование для оплаты» не найден: проверьте заголовки выше.")
    else:
        print(f"\nУникальные значения «{headers[reason_i]}» (строк и суммы по столбцам сумм):")
        counts: dict[str, int] = defaultdict(int)
        sums: dict[str, dict[int, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
        negatives: dict[str, set[int]] = defaultdict(set)
        for r in data:
            key = str(_cell(r, reason_i) or "(пусто)").strip()
            counts[key] += 1
            for i in num_cols:
                v = _cell(r, i)
                if _is_blank(v):
                    continue
                n = parse_number(v) or Decimal(0)
                sums[key][i] += n
                if n < 0:
                    negatives[key].add(i)
        for key in sorted(counts, key=lambda k: -counts[k]):
            print(f"  «{key}»: {counts[key]} строк")
            for i in num_cols:
                s = sums[key].get(i, Decimal(0))
                if s != 0:
                    mark = " (есть отрицательные)" if i in negatives[key] else ""
                    print(f"      {headers[i]}: {_fmt(s)}{mark}")

    if article_i is None:
        print("\nСтолбец артикула не найден.")
    else:
        no_article = [
            r for r in data if _is_blank(_cell(r, article_i)) and _is_blank(_cell(r, barcode_i))
        ]
        print(f"\nСтрок без артикула и баркода: {len(no_article)} из {len(data)}")
