"""Формулы прибыли (ТЗ, раздел 7, шаги 6-9). Деньги в копейках, доли в Decimal."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal

from ..messages import Message, make
from ..models import Costs, Operation
from .aggregate import ArticleAgg, aggregate
from .reconcile import ReconRow, WbSummary, reconcile, rub

LOSS = "Убыток"
ADS_EAT_PROFIT = "Реклама съедает прибыль"
NEGATIVE_SALES = "Отрицательные продажи"


def ratio(num: int, den: int) -> Decimal | None:
    """Доля с точностью до 0,1 % (ROUND_HALF_UP); при den <= 0 не считается."""
    if den <= 0:
        return None
    return (Decimal(num) / Decimal(den)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)


@dataclass
class ArticleResult:
    key: str
    article: str
    subject: str | None
    sold_qty: int
    returned_qty: int
    sales: int
    payout: int
    logistics: int
    penalties: int
    ads: int
    cost: int | None = None            # C; None = нет закупки
    profit_before_ads: int | None = None
    profit: int | None = None
    margin: Decimal | None = None
    drr: Decimal | None = None
    flags: list[str] = field(default_factory=list)

    @property
    def has_cost(self) -> bool:
        return self.cost is not None


@dataclass
class StoreResult:
    articles: list[ArticleResult]
    storage: int
    acceptance: int
    other: int
    compensation: int
    correction: int
    profit: int                 # прибыль магазина
    margin: Decimal | None
    total_sales_all: int        # продажи по всем артикулам
    total_payout_all: int
    total_to_pay: int
    recon: list[ReconRow]
    messages: list[Message]
    # «Продажи без артикула» (строка в Итоге): не в прибыли и не в общих расходах
    unattributed_sales: int = 0
    unattributed_payout: int = 0
    unattributed_rows: int = 0

    @property
    def general_costs(self) -> int:
        return self.storage + self.acceptance + self.other

    @property
    def costed(self) -> list[ArticleResult]:
        return [a for a in self.articles if a.has_cost]

    @property
    def without_cost(self) -> list[ArticleResult]:
        return [a for a in self.articles if not a.has_cost]


def _unit_cost(agg: ArticleAgg, costs: Costs) -> int | None:
    if agg.key in costs.by_article:
        return costs.by_article[agg.key]
    if agg.barcode and agg.barcode in costs.by_barcode:
        return costs.by_barcode[agg.barcode]
    return None


def calculate(
    ops: Iterable[Operation],
    ads: dict[str, int],
    costs: Costs,
    summary: WbSummary | None = None,
    tolerance: int = 100,
    present: set[str] | None = None,
) -> StoreResult:
    """ads: ключ артикула -> копейки; tolerance в копейках (по умолчанию 1 ₽).

    present: логические столбцы, найденные в детализации. Если столбца хранения, приёмки или
    удержаний нет, а в сводке задан запасной итог, берётся он (ТЗ 6.7). None = все есть.
    """
    agg = aggregate(ops)
    if summary is not None and present is not None:
        if "storage_amount" not in present and summary.storage is not None:
            agg.storage = summary.storage
        if "acceptance_amount" not in present and summary.acceptance is not None:
            agg.acceptance = summary.acceptance
        if "deduction_amount" not in present and summary.deductions is not None:
            agg.deductions = summary.deductions
    messages: list[Message] = []
    results: list[ArticleResult] = []

    for a in agg.articles.values():
        ad_key = a.key
        r_ads = ads.get(ad_key, 0)
        res = ArticleResult(
            key=a.key, article=a.display, subject=a.subject,
            sold_qty=a.sold_qty, returned_qty=a.returned_qty,
            sales=a.sales, payout=a.payout, logistics=a.logistics, penalties=a.penalties,
            ads=r_ads,
        )
        if ad_key not in ads:
            messages.append(make("I001", article=a.display))
        if a.sales < 0:
            res.flags.append(NEGATIVE_SALES)
            messages.append(make("W007", article=a.display))

        unit = _unit_cost(a, costs)
        if unit is None:
            messages.append(make("W001", article=a.display))
        else:
            res.cost = (a.sold_qty - a.returned_qty) * unit
            res.profit_before_ads = a.payout - a.logistics - a.penalties - res.cost
            res.profit = res.profit_before_ads - r_ads
            res.margin = ratio(res.profit, a.sales)
            res.drr = ratio(r_ads, a.sales)
            if res.profit < 0:
                res.flags.append(LOSS)
            if r_ads > 0 and r_ads > res.profit_before_ads:
                res.flags.append(ADS_EAT_PROFIT)
        results.append(res)

    # убытки сверху; артикулы без закупки в конце; порядок детерминирован
    results.sort(key=lambda r: (not r.has_cost, r.profit or 0, r.article.casefold()))

    costed = [r for r in results if r.has_cost]
    general = agg.storage + agg.acceptance + agg.other  # O может быть отрицательным
    store_profit = (sum(r.profit or 0 for r in costed) - general
                    + agg.compensation + agg.correction)
    store_margin = ratio(store_profit, sum(r.sales for r in costed))

    sales_all = sum(r.sales for r in results) + agg.unattributed_sales
    payout_all = sum(r.payout for r in results) + agg.unattributed_payout
    to_pay = (payout_all - sum(r.logistics for r in results) - sum(r.penalties for r in results)
              - general + agg.compensation + agg.correction)

    for reason, (n, total) in sorted(agg.unattributed_expenses.items()):
        messages.append(make("W003", reason=reason, n=n, sum=rub(total)))
    if agg.unattributed_sales_rows:
        messages.append(make("W009", n=agg.unattributed_sales_rows,
                             sales=rub(agg.unattributed_sales),
                             payout=rub(agg.unattributed_payout)))
    recon, recon_msgs = reconcile(sales_all, payout_all, to_pay, summary, tolerance)
    messages.extend(recon_msgs)
    messages.sort(key=lambda m: (m.level.value, m.code, m.article or "", m.text))

    return StoreResult(
        articles=results, storage=agg.storage, acceptance=agg.acceptance, other=agg.other,
        compensation=agg.compensation, correction=agg.correction,
        profit=store_profit, margin=store_margin,
        total_sales_all=sales_all, total_payout_all=payout_all, total_to_pay=to_pay,
        recon=recon, messages=messages,
        unattributed_sales=agg.unattributed_sales, unattributed_payout=agg.unattributed_payout,
        unattributed_rows=agg.unattributed_sales_rows,
    )
