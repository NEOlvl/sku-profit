"""Генератор синтетических файлов в формате WB для демо и тестов (ТЗ, этап 4).

Данные придуманы, к реальному магазину отношения не имеют. Ожидаемые итоги считаются здесь
же, независимо от кода программы, поэтому совпадение отчёта с ними является настоящей проверкой.

    python tools/make_synthetic.py demo
"""

from __future__ import annotations

import json
import random
import sys
from dataclasses import dataclass, field
from pathlib import Path

from openpyxl import Workbook

WEEK_START = "2026-10-26"
HEADERS = [
    "Номер поставки", "Предмет", "Артикул поставщика", "Баркод", "Тип документа",
    "Обоснование для оплаты", "Количество", "Вайлдберриз реализовал Товар (Пр)",
    "К перечислению Продавцу за реализованный Товар", "Услуги по доставке товара покупателю",
    "Общая сумма штрафов", "Хранение", "Платная приёмка", "Удержания", "Доплаты",
    "Возмещение издержек по перевозке/по складским операциям с товаром",
    "Возмещение за выдачу и возврат товаров на ПВЗ", "Srid",
]
SUBJECTS = ["Футболки", "Кружки", "Свечи", "Сумки", "Носки"]
N_ARTICLES = 25
NO_COST = {23, 24}          # артикулы без закупки -> W001
NO_ADS = {5, 11, 19}        # артикулы без рекламы -> I001
LOSS_ARTICLE = 3            # закупка дороже, чем платит WB
ADS_EAT_ARTICLE = 7         # реклама больше прибыли до рекламы
PENALTY_ARTICLES = {2, 9, 14, 20}
REVERSAL_ARTICLES = {1, 6, 12}
REBILL_ARTICLES = {4, 16}
PVZ_ARTICLES = {8, 18}
EXTRA_PAY_ARTICLES = {10, 15}


@dataclass
class ArticleTruth:
    sales: int = 0
    payout: int = 0
    logistics: int = 0
    penalties: int = 0
    sold: int = 0
    returned: int = 0
    ads: int = 0
    unit_cost: int | None = None

    @property
    def profit_before_ads(self) -> int | None:
        if self.unit_cost is None:
            return None
        return (self.payout - self.logistics - self.penalties
                - (self.sold - self.returned) * self.unit_cost)

    @property
    def profit(self) -> int | None:
        pb = self.profit_before_ads
        return None if pb is None else pb - self.ads


@dataclass
class Truth:
    """Ожидаемые итоги, копейки."""

    articles: dict[str, ArticleTruth] = field(default_factory=dict)
    storage: int = 0
    acceptance: int = 0
    other: int = 0            # удержания + расходы без артикула (может быть < 0)
    compensation: int = 0
    unattributed_sales: int = 0
    unattributed_payout: int = 0

    @property
    def costed(self) -> dict[str, ArticleTruth]:
        return {k: v for k, v in self.articles.items() if v.unit_cost is not None}

    @property
    def store_profit(self) -> int:
        return (sum(a.profit for a in self.costed.values())  # type: ignore[misc]
                - self.storage - self.acceptance - self.other + self.compensation)

    @property
    def sales_all(self) -> int:
        return sum(a.sales for a in self.articles.values()) + self.unattributed_sales

    @property
    def payout_all(self) -> int:
        return sum(a.payout for a in self.articles.values()) + self.unattributed_payout

    @property
    def total_to_pay(self) -> int:
        return (self.payout_all
                - sum(a.logistics + a.penalties for a in self.articles.values())
                - self.storage - self.acceptance - self.other + self.compensation)

    @property
    def losses(self) -> list[str]:
        return sorted(k for k, a in self.costed.items() if (a.profit or 0) < 0)


def _rub(kopecks: int) -> float:
    return kopecks / 100


def generate(out_dir: Path, seed: int = 42) -> Truth:
    rng = random.Random(seed)
    out_dir.mkdir(parents=True, exist_ok=True)
    truth = Truth()
    rows: list[dict] = []

    def row(reason: str, art: str | None = None, bc: str | None = None, **cols) -> None:
        rows.append({"reason": reason, "art": art, "bc": bc, **cols})

    costs: dict[str, int] = {}
    for i in range(N_ARTICLES):
        art, bc = f"ART-{i + 1:03d}", f"46000000{i + 1:05d}"
        price = rng.randrange(50_000, 400_000, 1000)       # цена продажи, копейки
        unit_payout = price * 78 // 100                     # после комиссии WB
        t = truth.articles[art] = ArticleTruth()
        if i not in NO_COST:
            share = 115 if i == LOSS_ARTICLE else rng.randint(38, 52)  # 115 %: закупка дороже
            t.unit_cost = unit_payout * share // 100 // 100 * 100
            costs[art] = t.unit_cost
        subject = SUBJECTS[i % len(SUBJECTS)]

        def common(art=art, bc=bc, subject=subject) -> dict:
            return {"art": art, "bc": bc, "subj": subject}

        for _ in range(rng.randint(2, 9)):
            qty = rng.randint(1, 3)
            extra = {}
            if i in EXTRA_PAY_ARTICLES and not truth.compensation % 2:
                extra["add"] = _rub(rng.randrange(3000, 9000, 100))
                truth.compensation += round(extra["add"] * 100)
            row("Продажа", qty=qty, sale=_rub(price * qty), payout=_rub(unit_payout * qty),
                **common(), **extra)
            t.sold += qty
            t.sales += price * qty
            t.payout += unit_payout * qty
            fee = rng.randrange(6000, 18000, 50)
            logistic_no_article = rng.random() < 0.25     # артикул восстановится по баркоду
            row("Логистика", deliv=_rub(fee),
                **({"bc": bc} if logistic_no_article else common()))
            t.logistics += fee
        if t.sold >= 2 and rng.random() < 0.3:
            row("Возврат", qty=1, sale=_rub(price), payout=_rub(unit_payout), **common())
            t.returned += 1
            t.sales -= price
            t.payout -= unit_payout
            fee = rng.randrange(6000, 18000, 50)
            row("Логистика", deliv=_rub(fee), **common())
            t.logistics += fee
        if i in PENALTY_ARTICLES:
            amount = rng.randrange(10_000, 50_000, 100)
            row("Штраф", pen=_rub(amount), **common())
            t.penalties += amount
        if i in REVERSAL_ARTICLES:
            row("Логистика сторно", deliv=_rub(5000), **common())
            t.logistics -= 5000
        if i in REBILL_ARTICLES:
            amount = rng.randrange(4000, 12000, 100)
            row("Перевыставление расходов по логистике", rebill=_rub(amount), **common())
            t.logistics += amount
        if i in PVZ_ARTICLES:
            amount = rng.randrange(2000, 6000, 100)
            row("Возмещение за выдачу и возврат товаров на ПВЗ", ppvz=_rub(amount), **common())
            t.logistics += amount

    # общие расходы без артикула
    row("Хранение", stor=_rub(145_000)); truth.storage += 145_000
    row("Платная приёмка", acc=_rub(62_000)); truth.acceptance += 62_000
    row("Удержание", ded=_rub(31_000)); truth.other += 31_000
    row("Логистика", bc="4600000099999", deliv=_rub(8500)); truth.other += 8500    # баркод неизвестен
    row("Штраф", pen=_rub(20_000)); truth.other += 20_000                          # нет артикула и баркода
    row("Логистика сторно", deliv=_rub(3000)); truth.other -= 3000                  # O бывает меньше нуля
    row("Компенсация подмененного товара", ded=_rub(35_000)); truth.compensation += 35_000
    row("Возмещение расходов по эквайрингу", ded=_rub(12_000))                      # уже внутри «К перечислению»
    row("Новая операция WB", ded=_rub(5_500))                                       # W002, не учитывается
    row("Продажа", bc="4600000088888", qty=1, sale=_rub(150_000), payout=_rub(117_000))
    truth.unattributed_sales += 150_000                                             # W009
    truth.unattributed_payout += 117_000

    # реклама: у остальных 3-12 % выручки; у «съеденного» артикула больше прибыли до рекламы
    ads: dict[str, int] = {}
    for i, (art, t) in enumerate(truth.articles.items()):
        if i in NO_ADS:
            continue
        if i == ADS_EAT_ARTICLE and t.profit_before_ads is not None:
            t.ads = max(t.profit_before_ads, 0) + 20_000
        else:
            t.ads = max(t.sales, 0) * rng.randint(3, 12) // 100 // 100 * 100
        ads[art] = t.ads

    _write_details(out_dir, rows, rng)
    _write_csv(out_dir / "ads.csv", "seller_article,spend_rub", {a: v for a, v in ads.items()})
    _write_csv(out_dir / "costs.csv", "seller_article,unit_cost_rub", costs)
    (out_dir / "wb_summary.yaml").write_text(
        f"week_start: {WEEK_START}\n"
        f"sales_rub: {_rub(truth.sales_all):.2f}\n"
        f"payout_for_goods_rub: {_rub(truth.payout_all):.2f}\n"
        f"total_to_pay_rub: {_rub(truth.total_to_pay):.2f}\n", encoding="utf-8")
    (out_dir / "expected.json").write_text(json.dumps({
        "store_profit_rub": _rub(truth.store_profit),
        "total_to_pay_rub": _rub(truth.total_to_pay),
        "loss_articles": truth.losses,
        "profit_by_article_rub": {k: _rub(a.profit) for k, a in truth.costed.items()},
    }, ensure_ascii=False, indent=2), encoding="utf-8")
    return truth


def _write_csv(path: Path, header: str, data: dict[str, int]) -> None:
    lines = [header] + [f"{a},{_rub(v):.2f}" for a, v in data.items()]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_details(out_dir: Path, rows: list[dict], rng: random.Random) -> None:
    """Неделя на стыке месяцев: WB формирует два отчёта (до 31.10 и за 01.11)."""
    part2_idx = set(rng.sample(range(len(rows)), max(1, len(rows) // 6)))
    parts: list[list[tuple[int, dict]]] = [[], []]
    for n, r in enumerate(rows, 1):
        parts[1 if n - 1 in part2_idx else 0].append((n, r))
    keys = ["supply", "subj", "art", "bc", "doc", "reason", "qty", "sale", "payout", "deliv",
            "pen", "stor", "acc", "ded", "add", "rebill", "ppvz", "srid"]
    for idx, part in enumerate(parts, 1):
        wb = Workbook()
        ws = wb.active
        ws.append([f"Еженедельный отчёт, часть {idx} (синтетика)"])
        ws.append(HEADERS)
        for n, r in part:
            r = {**r, "srid": f"S{n:05d}",
                 "doc": {"Продажа": "Продажа", "Возврат": "Возврат"}.get(r["reason"])}
            ws.append([r.get(k) for k in keys])
        wb.save(out_dir / f"detail_part{idx}.xlsx")


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "demo")
    seed = int(sys.argv[2]) if len(sys.argv) > 2 else 42
    t = generate(target, seed)
    print(f"Синтетические файлы записаны в {target}/ (неделя с {WEEK_START}, seed {seed})")
    print("Ожидаемые итоги записаны в expected.json")
