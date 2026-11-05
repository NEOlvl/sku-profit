from pathlib import Path

import pytest
from openpyxl import Workbook

from sku_profit.config import ColumnsConfig, load_columns

ROOT = Path(__file__).resolve().parent.parent

HEADERS = [
    "Номер поставки", "Предмет", "Артикул поставщика", "Баркод", "Тип документа",
    "Обоснование для оплаты", "Кол-во", "Вайлдберриз реализовал Товар (Пр)",
    "К перечислению Продавцу за реализованный Товар", "Услуги по доставке товара покупателю",
    "Общая сумма штрафов", "Хранение", "Платная приёмка", "Удержания", "Srid",
]
# столбцы: article, reason, qty, sale, payout, delivery, penalty, storage, acceptance, deduction
GOLDEN_ROWS = [
    ("A1", "Продажа", 3, 3000, 2400, None, None, None, None, None),
    ("A1", "Возврат", 1, 1000, -800, None, None, None, None, None),
    ("A1", "Логистика", None, None, None, 80, None, None, None, None),
    ("A1", "Логистика", None, None, None, 80, None, None, None, None),
    ("A2", "Продажа", 4, 2000, 1600, None, None, None, None, None),
    ("A2", "Логистика", None, None, None, 120, None, None, None, None),
    ("A2", "Логистика", None, None, None, 120, None, None, None, None),
    ("A2", "Штраф", None, None, None, None, 50, None, None, None),
    ("A3", "Продажа", 2, 1600, 1280, None, None, None, None, None),
    ("A3", "Логистика", None, None, None, 100, None, None, None, None),
    (None, "Хранение", None, None, None, None, None, 120, None, None),
    (None, "Платная приёмка", None, None, None, None, None, None, 80, None),
    (None, "Удержание", None, None, None, None, None, None, None, 40),
]


def write_detail(path: Path, rows=GOLDEN_ROWS, headers=HEADERS, title=True) -> Path:
    wb = Workbook()
    ws = wb.active
    if title:
        ws.append(["Еженедельный отчёт (синтетика)"])
    ws.append(headers)
    for i, (art, reason, qty, sale, payout, deliv, pen, stor, acc, ded) in enumerate(rows, 1):
        ws.append([None, None, art, None, None, reason, qty, sale, payout, deliv, pen, stor, acc,
                   ded, f"r{i}"])
    wb.save(path)
    return path


@pytest.fixture
def cfg() -> ColumnsConfig:
    cfg = load_columns(ROOT / "columns.wb.yaml")
    return cfg


@pytest.fixture
def golden_detail(tmp_path: Path) -> Path:
    return write_detail(tmp_path / "detail.xlsx")
