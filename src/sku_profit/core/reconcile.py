"""Сверка с итогами WB (ТЗ, раздел 7 шаг 8 и раздел 8.3)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from ..messages import Message, error, make
from ..normalize import to_kopecks

OK = "ОК"
MISMATCH = "РАСХОЖДЕНИЕ"
NO_DATA = "нет данных"


def rub(kopecks: int) -> str:
    """Копейки -> строка рублей с двумя знаками (для текстов сообщений)."""
    sign = "-" if kopecks < 0 else ""
    k = abs(kopecks)
    return f"{sign}{k // 100}.{k % 100:02d}"


class _SummaryFile(BaseModel):
    model_config = ConfigDict(extra="forbid")
    week_start: object | None = None
    sales_rub: Decimal | None = None
    payout_for_goods_rub: Decimal | None = None
    total_to_pay_rub: Decimal | None = None
    storage_rub: Decimal | None = None
    acceptance_rub: Decimal | None = None
    deductions_rub: Decimal | None = None


@dataclass(frozen=True)
class WbSummary:
    sales: int | None = None
    payout: int | None = None
    total_to_pay: int | None = None
    # запасной источник H, A и удержаний (O), если в детализации нет этих столбцов
    storage: int | None = None
    acceptance: int | None = None
    deductions: int | None = None


def load_summary(path: Path) -> WbSummary:
    try:
        raw = _SummaryFile.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise error("E002", file=path.name, reason=str(exc)) from exc

    def k(v: Decimal | None) -> int | None:
        return None if v is None else to_kopecks(v)

    return WbSummary(
        k(raw.sales_rub), k(raw.payout_for_goods_rub), k(raw.total_to_pay_rub),
        k(raw.storage_rub), k(raw.acceptance_rub), k(raw.deductions_rub),
    )


@dataclass(frozen=True)
class ReconRow:
    name: str
    calculated: int
    wb: int | None
    diff: int | None
    status: str


def reconcile(
    sales: int,
    payout: int,
    total_to_pay: int,
    summary: WbSummary | None,
    tolerance: int,
) -> tuple[list[ReconRow], list[Message]]:
    """tolerance в копейках. Без summary: статус «нет данных», предупреждений нет."""
    items = [
        ("Продажи", sales, summary.sales if summary else None),
        ("К перечислению за товар", payout, summary.payout if summary else None),
        ("Итого к оплате", total_to_pay, summary.total_to_pay if summary else None),
    ]
    rows: list[ReconRow] = []
    messages: list[Message] = []
    for name, calc, wb in items:
        if wb is None:
            rows.append(ReconRow(name, calc, None, None, NO_DATA))
            continue
        diff = calc - wb
        if abs(diff) > tolerance:
            rows.append(ReconRow(name, calc, wb, diff, MISMATCH))
            messages.append(make("W004", name=name, diff=rub(diff), tol=rub(tolerance)))
        else:
            rows.append(ReconRow(name, calc, wb, diff, OK))
    return rows, messages
