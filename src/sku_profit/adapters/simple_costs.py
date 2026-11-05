"""Таблица себестоимости (ТЗ, 6.6): seller_article, unit_cost_rub, необязательный barcode."""

from __future__ import annotations

from pathlib import Path

from ..messages import error
from ..models import Costs
from ..normalize import article_key, collapse, to_kopecks
from ._table import is_blank, load_table, parse_decimal

SPEC = {
    "seller_article": (["seller_article", "Артикул продавца", "Артикул"], True),
    "unit_cost_rub": (["unit_cost_rub", "Закупка, ₽", "Закупка"], True),
    "barcode": (["barcode", "Баркод"], False),
}


def read_costs(path: Path) -> Costs:
    costs = Costs()
    for row_no, row in load_table(path, SPEC).rows:
        if is_blank(row["seller_article"]):
            continue
        article = collapse(str(row["seller_article"]))
        key = article_key(article)
        if key in costs.by_article:
            raise error("E006", article=article)
        value = abs(to_kopecks(parse_decimal(
            row["unit_cost_rub"], column="unit_cost_rub", file=path.name, row=row_no)))
        costs.by_article[key] = value
        if not is_blank(row.get("barcode")):
            costs.by_barcode[collapse(str(row["barcode"]))] = value
    return costs
