"""Запись Excel-отчёта (ТЗ, раздел 8). Деньги в файле числа в рублях, не текст."""

from __future__ import annotations

from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet

from ..core.calc import ADS_EAT_PROFIT, LOSS, ArticleResult, StoreResult
from ..messages import Level, Message

MONEY = "#,##0.00"
PERCENT = "0.0%"
INT = "0"

RED = PatternFill("solid", fgColor="FFC7CE")
YELLOW = PatternFill("solid", fgColor="FFEB9C")
HEADER = PatternFill("solid", fgColor="D9D9D9")
BOLD = Font(bold=True)

_LEVEL_RANK = {Level.ERROR: 0, Level.WARNING: 1, Level.INFO: 2}


def rubles(kopecks: int) -> Decimal:
    return Decimal(kopecks) / Decimal(100)


def _put(ws: Worksheet, row: int, col: int, value: Any, fmt: str | None = None) -> None:
    cell = ws.cell(row=row, column=col, value=value)
    if fmt and value is not None and not isinstance(value, str):
        cell.number_format = fmt


def _header(ws: Worksheet, titles: list[str], row: int = 1) -> None:
    for i, title in enumerate(titles, 1):
        cell = ws.cell(row=row, column=i, value=title)
        cell.font = BOLD
        cell.fill = HEADER


def _autosize(ws: Worksheet) -> None:
    widths: dict[int, int] = {}
    for row in ws.iter_rows():
        for cell in row:
            if cell.value is None:
                continue
            if cell.number_format == PERCENT and isinstance(cell.value, (Decimal, float)):
                length = len(f"{cell.value * 100:.1f}%")
            elif isinstance(cell.value, (Decimal, float, int)):
                length = len(f"{cell.value:,.2f}")
            else:
                length = len(str(cell.value))
            widths[cell.column] = max(widths.get(cell.column, 0), length)
    for col, width in widths.items():
        # запас на жирный шрифт заголовков и пропорциональный шрифт
        ws.column_dimensions[ws.cell(row=1, column=col).column_letter].width = min(
            max(int(width * 1.2) + 3, 9), 110)


def week_end(week_start: date) -> date:
    return week_start + timedelta(days=6)


def report_filename(week_start: date) -> str:
    return f"profit_{week_start.isoformat()}_{week_end(week_start).isoformat()}.xlsx"


def _sheet_summary(ws: Worksheet, res: StoreResult, week_start: date, warnings: int) -> None:
    costed = res.costed
    rows: list[tuple[str, Any, str | None]] = [
        ("Период", f"{week_start:%d.%m.%Y} — {week_end(week_start):%d.%m.%Y}", None),
        ("Артикулов в файлах", len(res.articles), INT),
        ("Артикулов с расчётом прибыли", len(costed), INT),
        ("Артикулов без закупки (исключены)", len(res.without_cost), INT),
        ("Продажи без артикула, ₽ (не входят в прибыль)", rubles(res.unattributed_sales), MONEY),
        ("Убыточных артикулов", sum(1 for a in costed if LOSS in a.flags), INT),
        ("Выручка (по артикулам с закупкой), ₽", rubles(sum(a.sales for a in costed)), MONEY),
        ("К перечислению (по артикулам с закупкой), ₽",
         rubles(sum(a.payout for a in costed)), MONEY),
        ("Прибыль артикулов, ₽", rubles(sum(a.profit or 0 for a in costed)), MONEY),
        ("Общие расходы (хранение, приёмка, прочие), ₽", rubles(res.general_costs), MONEY),
        ("Компенсации и корректировки, ₽", rubles(res.compensation + res.correction), MONEY),
        ("Прибыль магазина, ₽", rubles(res.profit), MONEY),
        ("Маржа магазина", res.margin, PERCENT),
        ("Предупреждений", warnings, INT),
    ]
    _header(ws, ["Показатель", "Значение"])
    for i, (label, value, fmt) in enumerate(rows, 2):
        _put(ws, i, 1, label)
        _put(ws, i, 2, value, fmt)
    if warnings > 0:
        ws.cell(row=len(rows) + 1, column=2).font = Font(bold=True, color="C00000")


_ARTICLE_COLUMNS = [
    "Артикул", "Предмет", "Выкуплено, шт", "Возвращено, шт", "Выручка, ₽",
    "К перечислению, ₽", "Логистика, ₽", "Штрафы, ₽", "Реклама, ₽", "Себестоимость, ₽",
    "Прибыль, ₽", "Маржа", "ДРР", "Флаги",
]


def _sheet_articles(ws: Worksheet, articles: list[ArticleResult]) -> None:
    _header(ws, _ARTICLE_COLUMNS)
    row = 1
    for a in articles:
        row += 1
        values: list[tuple[Any, str | None]] = [
            (a.article, None), (a.subject, None), (a.sold_qty, INT), (a.returned_qty, INT),
            (rubles(a.sales), MONEY), (rubles(a.payout), MONEY), (rubles(a.logistics), MONEY),
            (rubles(a.penalties), MONEY), (rubles(a.ads), MONEY), (rubles(a.cost or 0), MONEY),
            (rubles(a.profit or 0), MONEY), (a.margin, PERCENT), (a.drr, PERCENT),
            (", ".join(a.flags) or None, None),
        ]
        for col, (value, fmt) in enumerate(values, 1):
            _put(ws, row, col, value, fmt)
        fill = RED if LOSS in a.flags else YELLOW if ADS_EAT_PROFIT in a.flags else None
        if fill:
            for col in range(1, len(values) + 1):
                ws.cell(row=row, column=col).fill = fill

    total_row = row + 1
    ws.cell(row=total_row, column=1, value="Итого").font = BOLD
    sums = [
        (3, sum(a.sold_qty for a in articles), INT),
        (4, sum(a.returned_qty for a in articles), INT),
        (5, rubles(sum(a.sales for a in articles)), MONEY),
        (6, rubles(sum(a.payout for a in articles)), MONEY),
        (7, rubles(sum(a.logistics for a in articles)), MONEY),
        (8, rubles(sum(a.penalties for a in articles)), MONEY),
        (9, rubles(sum(a.ads for a in articles)), MONEY),
        (10, rubles(sum(a.cost or 0 for a in articles)), MONEY),
        (11, rubles(sum(a.profit or 0 for a in articles)), MONEY),
    ]
    for col, value, fmt in sums:
        _put(ws, total_row, col, value, fmt)
        ws.cell(row=total_row, column=col).font = BOLD


def _sheet_reconciliation(ws: Worksheet, res: StoreResult) -> None:
    _header(ws, ["Показатель", "Расчёт программы, ₽", "WB, ₽", "Расхождение, ₽", "Статус"])
    for i, r in enumerate(res.recon, 2):
        _put(ws, i, 1, r.name)
        _put(ws, i, 2, rubles(r.calculated), MONEY)
        _put(ws, i, 3, rubles(r.wb) if r.wb is not None else "не задано", MONEY)
        _put(ws, i, 4, rubles(r.diff) if r.diff is not None else None, MONEY)
        _put(ws, i, 5, r.status)

    start = len(res.recon) + 4
    ws.cell(row=start - 1, column=1, value="Разложение итогового к оплате").font = BOLD
    _header(ws, ["Статья", "Сумма, ₽"], row=start)
    logistics = sum(a.logistics for a in res.articles)
    penalties = sum(a.penalties for a in res.articles)
    parts = [
        ("К перечислению", res.total_payout_all),
        ("Логистика", -logistics),
        ("Штрафы", -penalties),
        ("Хранение", -res.storage),
        ("Платная приёмка", -res.acceptance),
        ("Прочие удержания и общая логистика", -res.other),
        ("Компенсации и доплаты", res.compensation),
        ("Корректировки", res.correction),
    ]
    for i, (label, value) in enumerate(parts, start + 1):
        _put(ws, i, 1, label)
        _put(ws, i, 2, rubles(value), MONEY)
    last = start + len(parts) + 1
    ws.cell(row=last, column=1, value="Итого к оплате").font = BOLD
    _put(ws, last, 2, rubles(sum(v for _, v in parts)), MONEY)
    ws.cell(row=last, column=2).font = BOLD


def _sheet_warnings(ws: Worksheet, messages: list[Message], limit: int) -> None:
    _header(ws, ["Код", "Уровень", "Сообщение", "Артикул", "Файл", "Строка"])
    ordered = sorted(messages, key=lambda m: (_LEVEL_RANK[m.level], m.code, m.article or "",
                                              m.text))
    shown, rest = ordered[:limit], ordered[limit:]
    for i, m in enumerate(shown, 2):
        for col, value in enumerate([m.code, m.level.value, m.text, m.article, m.file, m.row], 1):
            _put(ws, i, col, value, INT if col == 6 else None)
    if rest:
        _put(ws, len(shown) + 2, 3, f"ещё {len(rest)}…")


def write_report(
    res: StoreResult,
    messages: list[Message],
    week_start: date,
    out_dir: Path,
    warnings_limit: int = 1000,
) -> Path:
    """Пишет profit_<начало>_<конец>.xlsx в out_dir и возвращает путь."""
    wb = Workbook()
    stamp = datetime(week_start.year, week_start.month, week_start.day)
    wb.properties.created = wb.properties.modified = stamp  # воспроизводимость

    sheets = [wb.active] + [wb.create_sheet() for _ in range(3)]
    sheets[0].title, sheets[1].title = "Итог", "По артикулам"
    sheets[2].title, sheets[3].title = "Сверка", "Предупреждения"

    warnings = sum(1 for m in messages if m.level is Level.WARNING)
    _sheet_summary(sheets[0], res, week_start, warnings)
    _sheet_articles(sheets[1], res.costed)
    _sheet_reconciliation(sheets[2], res)
    _sheet_warnings(sheets[3], messages, warnings_limit)

    for ws in sheets:
        ws.freeze_panes = "A2"
        _autosize(ws)

    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / report_filename(week_start)
    wb.save(path)
    return path
