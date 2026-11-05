"""Чтение xlsx/csv, разбор чисел. Без сети, без побочных эффектов."""

from __future__ import annotations

import csv
import re
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

_SPACES = re.compile(r"[\s  ]+")
_MINUS = str.maketrans({"−": "-", "–": "-", "—": "-"})


class FileReadError(Exception):
    """Файл не удалось прочитать (E002/E003)."""


def parse_number(value: Any) -> Decimal | None:
    """Число из ячейки Excel или строки вида '1 234,56', '−12,5'. Пусто -> None.

    Нечисловая строка -> ValueError (вызывающий превращает в E005).
    """
    if value is None:
        return None
    if isinstance(value, bool):
        raise ValueError(str(value))  # noqa: TRY004 - вызывающий ловит именно ValueError
    if isinstance(value, (int, float, Decimal)):
        return Decimal(str(value))
    text = _SPACES.sub("", str(value)).translate(_MINUS).replace(",", ".")
    if text == "":
        return None
    try:
        return Decimal(text)
    except InvalidOperation as exc:
        raise ValueError(str(value)) from exc


def sheet_names(path: Path) -> list[str]:
    if path.suffix.lower() == ".csv":
        return ["csv"]
    if path.suffix.lower() != ".xlsx":
        raise FileReadError(f"Неподдерживаемый формат файла «{path.name}». Нужны .xlsx или .csv")
    from openpyxl import load_workbook

    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:
        raise FileReadError(f"Не удалось прочитать файл «{path.name}»: {exc}") from exc
    try:
        return list(wb.sheetnames)
    finally:
        wb.close()


def read_rows(path: Path, sheet: str | None = None) -> list[list[Any]]:
    """Все строки листа как списки значений (пустые хвосты обрезаны)."""
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return _read_csv(path)
    if suffix != ".xlsx":
        raise FileReadError(f"Неподдерживаемый формат файла «{path.name}». Нужны .xlsx или .csv")
    from openpyxl import load_workbook

    try:
        wb = load_workbook(path, read_only=True, data_only=True)
    except Exception as exc:
        raise FileReadError(f"Не удалось прочитать файл «{path.name}»: {exc}") from exc
    try:
        ws = wb[sheet] if sheet else wb[wb.sheetnames[0]]
        rows = [_trim(list(r)) for r in ws.iter_rows(values_only=True)]
    except KeyError as exc:
        raise FileReadError(f"В файле «{path.name}» нет листа «{sheet}»") from exc
    finally:
        wb.close()
    return rows


def _trim(row: list[Any]) -> list[Any]:
    while row and (row[-1] is None or row[-1] == ""):
        row.pop()
    return row


def _read_csv(path: Path) -> list[list[Any]]:
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            text = path.read_text(encoding=encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise FileReadError(f"Не удалось прочитать файл «{path.name}»: неизвестная кодировка")
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=";,\t")
    except csv.Error:
        dialect = csv.excel
    return [_trim(list(r)) for r in csv.reader(text.splitlines(), dialect)]


def find_header_row(rows: list[list[Any]], scan: int = 10) -> int:
    """Индекс строки заголовков: в первых `scan` строках больше всего непустых текстовых ячеек."""
    best, best_count = 0, -1
    for i, row in enumerate(rows[:scan]):
        count = sum(1 for c in row if isinstance(c, str) and c.strip())
        if count > best_count:
            best, best_count = i, count
    return best
