"""Нормализация значений: деньги в копейки, артикулы, хэш файла, текст для сравнения."""

from __future__ import annotations

import hashlib
import re
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

_WS = re.compile(r"[\s  ]+")


def to_kopecks(value: Decimal) -> int:
    """Рубли -> целые копейки, округление половины вверх (по модулю)."""
    q = (abs(value) * 100).quantize(Decimal(1), rounding=ROUND_HALF_UP)
    return -int(q) if value < 0 else int(q)


def collapse(text: str) -> str:
    """Обрезка по краям и схлопывание пробелов (включая неразрывные)."""
    return _WS.sub(" ", text).strip()


def fold(text: str) -> str:
    """Текст для сравнения: без регистра, ё = е, пробелы схлопнуты."""
    return collapse(text).casefold().replace("ё", "е")


def article_key(article: str) -> str:
    """Ключ сведения артикулов (ТЗ, 6.8): без регистра, ведущие нули сохраняются."""
    return collapse(article).casefold()


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()
