"""Группировка операций по артикулам и общим расходам (ТЗ, раздел 7, шаги 3-5)."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field

from ..models import Kind, Operation
from ..normalize import article_key, collapse

NO_ARTICLE_REASON = "нет артикула и баркода"


@dataclass
class ArticleAgg:
    key: str
    display: str
    barcode: str | None = None
    subject: str | None = None
    sold_qty: int = 0
    returned_qty: int = 0
    sales: int = 0       # S: продажи минус возвраты
    payout: int = 0      # P
    logistics: int = 0   # L: логистика минус «Логистика сторно»
    penalties: int = 0   # F


@dataclass
class Aggregates:
    articles: dict[str, ArticleAgg] = field(default_factory=dict)
    storage: int = 0       # H
    acceptance: int = 0    # A
    deductions: int = 0    # часть O: удержания
    other_rest: int = 0    # часть O: логистика (с учётом сторно) и штрафы без артикула; бывает < 0
    compensation: int = 0  # K: компенсации и доплаты
    correction: int = 0    # CORR (со знаком)
    # расходные строки без артикула (W003): причина -> [строк, сумма со знаком расхода]
    unattributed_expenses: dict[str, list[int]] = field(default_factory=dict)
    # продажи и возвраты без артикула (W009): в прибыль и O не входят, учтены в сверке
    unattributed_sales: int = 0
    unattributed_payout: int = 0
    unattributed_sales_rows: int = 0

    @property
    def other(self) -> int:
        """O: удержания + логистика/штрафы без артикула. Может быть отрицательным."""
        return self.deductions + self.other_rest


def aggregate(ops: Iterable[Operation]) -> Aggregates:
    agg = Aggregates()

    def get(op: Operation) -> ArticleAgg:
        assert op.seller_article
        key = article_key(op.seller_article)
        item = agg.articles.get(key)
        if item is None:
            item = agg.articles[key] = ArticleAgg(
                key=key, display=collapse(op.seller_article), barcode=op.barcode)
        if item.subject is None and op.subject:
            item.subject = op.subject
        if item.barcode is None and op.barcode:
            item.barcode = op.barcode
        return item

    def note_expense(op: Operation, signed: int) -> None:
        if op.seller_article or not signed:
            return
        reason = op.no_article_reason or NO_ARTICLE_REASON
        entry = agg.unattributed_expenses.setdefault(reason, [0, 0])
        entry[0] += 1
        entry[1] += signed

    for op in ops:
        kind = op.kind
        agg.compensation += op.additional_payment  # «Доплаты» по всем строкам
        if kind in (Kind.SALE, Kind.RETURN):
            sign = 1 if kind is Kind.SALE else -1
            if op.seller_article:
                a = get(op)
                if kind is Kind.SALE:
                    a.sold_qty += op.qty
                else:
                    a.returned_qty += op.qty
                a.sales += sign * op.sale_amount
                a.payout += sign * op.payout_amount
            else:
                agg.unattributed_sales += sign * op.sale_amount
                agg.unattributed_payout += sign * op.payout_amount
                agg.unattributed_sales_rows += 1
        elif kind is Kind.LOGISTICS:
            if op.seller_article:
                get(op).logistics += op.amount
            else:
                agg.other_rest += op.amount
                note_expense(op, op.amount)
        elif kind is Kind.LOGISTICS_REVERSAL:
            if op.seller_article:
                get(op).logistics -= op.amount
            else:
                agg.other_rest -= op.amount
                note_expense(op, -op.amount)
        elif kind is Kind.PENALTY:
            if op.seller_article:
                get(op).penalties += op.amount
            else:
                agg.other_rest += op.amount
                note_expense(op, op.amount)
        elif kind is Kind.STORAGE:  # всегда общие, даже если артикул указан
            agg.storage += op.amount
            note_expense(op, op.amount)
        elif kind is Kind.ACCEPTANCE:
            agg.acceptance += op.amount
            note_expense(op, op.amount)
        elif kind is Kind.DEDUCTION:
            agg.deductions += op.amount
            note_expense(op, op.amount)
        elif kind is Kind.COMPENSATION:
            agg.compensation += op.amount
        elif kind is Kind.CORRECTION:
            agg.correction += op.amount * op.amount_sign
        # INCLUDED и UNKNOWN: суммы никуда не входят
    return agg
