"""Файл рекламы нашего формата (ТЗ, 6.5): seller_article, spend_rub. Дубли суммируются."""

from __future__ import annotations

from pathlib import Path

from ..normalize import article_key, to_kopecks
from ._table import is_blank, load_table, parse_decimal

SPEC = {
    "seller_article": (["seller_article", "Артикул продавца", "Артикул"], True),
    "spend_rub": (["spend_rub", "Расход, ₽", "Расход"], True),
}


def read_ads(path: Path) -> dict[str, int]:
    """Ключ артикула -> расход, копейки."""
    result: dict[str, int] = {}
    for row_no, row in load_table(path, SPEC).rows:
        if is_blank(row["seller_article"]):
            continue
        spend = parse_decimal(row["spend_rub"], column="spend_rub", file=path.name, row=row_no)
        key = article_key(str(row["seller_article"]))
        result[key] = result.get(key, 0) + abs(to_kopecks(spend))
    return result
