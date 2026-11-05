"""Нормализованная модель: контракт между адаптерами и ядром (ТЗ, раздел 6.1)."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Kind(str, Enum):
    SALE = "SALE"
    RETURN = "RETURN"
    LOGISTICS = "LOGISTICS"
    LOGISTICS_REVERSAL = "LOGISTICS_REVERSAL"
    PENALTY = "PENALTY"
    STORAGE = "STORAGE"
    ACCEPTANCE = "ACCEPTANCE"
    DEDUCTION = "DEDUCTION"
    COMPENSATION = "COMPENSATION"
    CORRECTION = "CORRECTION"
    INCLUDED = "INCLUDED"  # уже внутри «К перечислению», второй раз не вычитается
    UNKNOWN = "UNKNOWN"


@dataclass
class Costs:
    """Закупка за единицу, копейки."""

    by_article: dict[str, int] = field(default_factory=dict)  # ключ артикула
    by_barcode: dict[str, int] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class Operation:
    """Одна операция. Все суммы неотрицательные, целые копейки; направление задаёт kind."""

    row_id: str
    kind: Kind
    raw_reason: str
    seller_article: str | None = None
    barcode: str | None = None
    subject: str | None = None
    qty: int = 0
    sale_amount: int = 0
    payout_amount: int = 0
    amount: int = 0
    amount_sign: int = 0  # только для CORRECTION: +1, -1 или 0 (не определён)
    srid: str | None = None
    additional_payment: int = 0  # «Доплаты», любая строка; входит в K
    no_article_reason: str | None = None  # почему артикул не восстановлен по баркоду (6.10)
