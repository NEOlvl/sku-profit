"""Сквозной запуск: файлы -> адаптеры -> ядро -> Excel (ТЗ, раздел 5)."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path

from .adapters.simple_ads import read_ads
from .adapters.simple_costs import read_costs
from .adapters.wb_detail import read_details
from .config import AppConfig, ColumnsConfig
from .core.calc import StoreResult, calculate
from .core.reconcile import load_summary
from .messages import Message
from .normalize import to_kopecks
from .report.excel import write_report

log = logging.getLogger("sku_profit")


@dataclass
class RunResult:
    report_path: Path
    store: StoreResult
    messages: list[Message]


def run(
    week_start: date,
    detail_paths: Sequence[Path],
    ads_path: Path,
    costs_path: Path,
    columns: ColumnsConfig,
    app: AppConfig,
    summary_path: Path | None = None,
    out_dir: Path | None = None,
    tolerance_rub: Decimal | None = None,
) -> RunResult:
    details = read_details(detail_paths, columns)
    log.info("Детализация прочитана: файлов %d, операций %d", len(detail_paths), len(details.ops))
    ads = read_ads(ads_path)
    costs = read_costs(costs_path)
    summary = load_summary(summary_path) if summary_path else None

    tolerance = to_kopecks(tolerance_rub if tolerance_rub is not None
                           else app.reconcile.tolerance_rub)
    store = calculate(details.ops, ads, costs, summary, tolerance, present=details.present)
    messages = [*details.messages, *store.messages]

    path = write_report(store, messages, week_start, out_dir or app.report.out_dir,
                        app.report.warnings_limit)
    log.info("Отчёт записан: %s", path)
    return RunResult(report_path=path, store=store, messages=messages)
