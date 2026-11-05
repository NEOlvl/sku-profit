"""Синтетический файл в формате WB (только для проверки inspect, не реальные данные)."""

import sys
from pathlib import Path

from openpyxl import Workbook

out = Path(sys.argv[1] if len(sys.argv) > 1 else "tests/data/sample_wb_detail.xlsx")
out.parent.mkdir(parents=True, exist_ok=True)

headers = [
    "Номер поставки", "Предмет", "Артикул поставщика", "Баркод", "Тип документа",
    "Обоснование для оплаты", "Кол-во", "Вайлдберриз реализовал Товар (Пр)",
    "Размер кВВ, %", "К перечислению Продавцу за реализованный Товар",
    "Услуги по доставке товара покупателю", "Общая сумма штрафов", "Хранение",
    "Удержания", "Srid",
]
rows = [
    ["S1", "Футболки", "A1", "2001", "Продажа", "Продажа", 3, "3 000,00", 20, 2400, None, None, None, None, "r1"],
    ["S1", "Футболки", "A1", "2001", "Возврат", "Возврат", 1, 1000, 20, -800, None, None, None, None, "r2"],
    ["S1", "Футболки", "A1", "2001", "", "Логистика", None, None, None, None, 80, None, None, None, "r3"],
    ["S1", "Футболки", "A1", "2001", "", "Выдача и возврат товара на ПВЗ", None, None, None, None, 80, None, None, None, "r4"],
    ["S2", "Кружки", "A2", "2002", "Продажа", "Продажа", 4, 2000, 20, 1600, None, None, None, None, "r5"],
    ["S2", "Кружки", "A2", "2002", "", "Штраф", None, None, None, None, None, 50, None, None, "r6"],
    [None, None, None, None, "", "Хранение", None, None, None, None, None, None, 120, None, None],
    [None, None, None, None, "", "Удержание", None, None, None, None, None, None, None, 40, None],
    [None, None, None, None, "", "Новая операция WB", None, None, None, None, None, None, None, 10, None],
]

wb = Workbook()
ws = wb.active
ws.append(["Еженедельный отчёт №1 (синтетика)"])
ws.append(headers)
for r in rows:
    ws.append(r)
wb.save(out)
print(out)
