"""ТЗ 3.1: сторно, INCLUDED, amount_column, доплаты, артикул по баркоду, запасной источник."""

from pathlib import Path

from openpyxl import Workbook

from sku_profit.adapters.wb_detail import read_details
from sku_profit.core.calc import calculate
from sku_profit.core.classify import classify_rule
from sku_profit.core.reconcile import WbSummary
from sku_profit.models import Costs, Kind, Operation

R = 100

COLS = {  # короткий ключ -> заголовок
    "art": "Артикул поставщика", "bc": "Баркод", "reason": "Обоснование для оплаты",
    "qty": "Количество", "sale": "Вайлдберриз реализовал Товар (Пр)",
    "payout": "К перечислению Продавцу за реализованный Товар",
    "deliv": "Услуги по доставке товара покупателю", "pen": "Общая сумма штрафов",
    "stor": "Хранение", "add": "Доплаты",
    "rebill": "Возмещение издержек по перевозке/по складским операциям с товаром",
    "ppvz": "Возмещение за выдачу и возврат товаров на ПВЗ", "srid": "Srid",
}


def write_rows(path: Path, rows: list[dict], drop: tuple[str, ...] = ()) -> Path:
    keys = [k for k in COLS if k not in drop]
    wb = Workbook()
    wb.active.append([COLS[k] for k in keys])
    for i, row in enumerate(rows, 1):
        wb.active.append([row.get(k, f"s{i}" if k == "srid" else None) for k in keys])
    wb.save(path)
    return path


def op(kind, article=None, amount=0, **kw):
    return Operation(row_id="x", kind=kind, raw_reason=kind.value, seller_article=article,
                     amount=amount * R, **kw)


COSTS = Costs(by_article={"a1": 10 * R})


def test_rule_order_and_columns(cfg):
    cases = {
        "Логистика сторно": (Kind.LOGISTICS_REVERSAL, None),
        "Логистика": (Kind.LOGISTICS, None),
        "Возмещение издержек по перевозке/по складским операциям с товаром":
            (Kind.LOGISTICS, "rebill_logistic_cost"),
        "Перевыставление расходов по логистике": (Kind.LOGISTICS, "rebill_logistic_cost"),
        "Возмещение за выдачу и возврат товаров на ПВЗ": (Kind.LOGISTICS, "ppvz_reward"),
        "Выдача и возврат товара на ПВЗ": (Kind.LOGISTICS, None),
        "Возмещение расходов по эквайрингу": (Kind.INCLUDED, None),
        "Компенсация подмененного товара": (Kind.COMPENSATION, None),
    }
    for reason, expected in cases.items():
        assert classify_rule(reason, cfg) == expected, reason


def test_pvz_switch(cfg):
    reason = "Возмещение за выдачу и возврат товаров на ПВЗ"
    cfg.pvz_included_in_payout = True
    assert classify_rule(reason, cfg) == (Kind.INCLUDED, None)


def test_reversal_subtracted(cfg, tmp_path):  # T19
    rows = [
        {"art": "A1", "reason": "Продажа", "qty": 1, "sale": 100, "payout": 80},
        {"art": "A1", "reason": "Логистика", "deliv": 50},
        {"art": "A1", "reason": "Логистика сторно", "deliv": 20},
    ]
    ops, msgs, _ = read_details([write_rows(tmp_path / "d.xlsx", rows)], cfg)
    assert msgs == []
    res = calculate(ops, {}, COSTS)
    assert res.articles[0].logistics == 30 * R
    assert res.articles[0].profit == (80 - 30 - 10) * R


def test_reversal_without_article_makes_other_negative():
    ops = [op(Kind.SALE, "A1", qty=1, sale_amount=100*R, payout_amount=80*R),
           op(Kind.LOGISTICS_REVERSAL, None, 50), op(Kind.LOGISTICS, None, 20)]
    res = calculate(ops, {}, COSTS)
    assert res.other == -30 * R                       # O может быть отрицательным
    assert res.total_to_pay == (80 + 30) * R          # общие расходы уменьшили удержания
    assert res.profit == (80 - 10 + 30) * R
    w003 = [m for m in res.messages if m.code == "W003"]
    assert len(w003) == 1 and "): 2 строк," in w003[0].text and "сумма -30.00" in w003[0].text


def test_barcode_recovery(cfg, tmp_path):  # T20
    rows = [
        {"art": "A1", "bc": "111", "reason": "Продажа", "qty": 1, "sale": 100, "payout": 80},
        {"art": "A1", "bc": "333", "reason": "Продажа", "qty": 1, "sale": 100, "payout": 80},
        {"art": "A3", "bc": "333", "reason": "Продажа", "qty": 1, "sale": 100, "payout": 80},
        {"bc": "111", "reason": "Логистика", "deliv": 40},   # -> A1
        {"bc": "999", "reason": "Логистика", "deliv": 25},   # баркода нет в словаре
        {"bc": "333", "reason": "Логистика", "deliv": 15},   # у баркода два артикула
        {"reason": "Логистика", "deliv": 5},                 # ни артикула, ни баркода
    ]
    ops, *_ = read_details([write_rows(tmp_path / "d.xlsx", rows)], cfg)
    assert [o.seller_article for o in ops[3:]] == ["A1", None, None, None]
    res = calculate(ops, {}, COSTS)
    a1 = next(a for a in res.articles if a.article == "A1")
    assert a1.logistics == 40 * R
    assert res.other == 45 * R
    w003 = {m.text.split("(")[1].split(")")[0]: m.text for m in res.messages if m.code == "W003"}
    assert set(w003) == {"баркод не найден", "баркод неоднозначен", "нет артикула и баркода"}
    assert "сумма 25.00" in w003["баркод не найден"]


def test_sales_without_article(cfg, tmp_path):
    rows = [
        {"art": "A1", "reason": "Продажа", "qty": 1, "sale": 100, "payout": 80},
        {"reason": "Продажа", "qty": 2, "sale": 300, "payout": 240},
        {"reason": "Возврат", "qty": 1, "sale": 100, "payout": 80},
    ]
    ops, _, _ = read_details([write_rows(tmp_path / "d.xlsx", rows)], cfg)
    res = calculate(ops, {}, COSTS, WbSummary(sales=400*R, payout=320*R))
    assert [a.article for a in res.articles] == ["A1"]
    assert (res.unattributed_sales, res.unattributed_payout, res.unattributed_rows) == (
        200*R, 160*R, 2)
    assert res.other == 0                              # не в общих расходах
    assert res.profit == (80 - 10) * R                 # и не в прибыли
    assert res.total_sales_all == 300*R                # но в сверке
    assert "W009" in {m.code for m in res.messages}
    assert [r.status for r in res.recon[:2]] == ["РАСХОЖДЕНИЕ", "РАСХОЖДЕНИЕ"]


def test_own_amount_column_and_w008_once_per_file(cfg, tmp_path):
    rows = [
        {"art": "A1", "reason": "Перевыставление расходов по логистике", "rebill": 70},
        {"art": "A1", "reason": "Возмещение за выдачу и возврат товаров на ПВЗ", "ppvz": 30},
    ]
    full = write_rows(tmp_path / "full.xlsx", rows)
    ops, msgs, _ = read_details([full], cfg)
    assert msgs == [] and [o.amount for o in ops] == [70 * R, 30 * R]

    no_cols = write_rows(tmp_path / "nocols.xlsx", rows, drop=("rebill", "ppvz"))
    ops, msgs, _ = read_details([no_cols], cfg)
    assert [o.amount for o in ops] == [0, 0]
    assert [m.code for m in msgs] == ["W008"]          # один раз на файл
    assert "2 строк" in msgs[0].text


def test_included_not_deducted(cfg, tmp_path):
    rows = [
        {"art": "A1", "reason": "Продажа", "qty": 1, "sale": 100, "payout": 80},
        {"art": "A1", "reason": "Возмещение расходов по эквайрингу", "deliv": 50},
    ]
    ops, msgs, _ = read_details([write_rows(tmp_path / "d.xlsx", rows)], cfg)
    assert msgs == [] and ops[1].kind is Kind.INCLUDED and ops[1].amount == 0
    assert calculate(ops, {}, COSTS).total_to_pay == 80 * R


def test_additional_payment_in_compensation(cfg, tmp_path):
    rows = [
        {"art": "A1", "reason": "Продажа", "qty": 1, "sale": 100, "payout": 80, "add": 30},
        {"art": "A1", "reason": "Логистика", "deliv": 10, "add": 5},
    ]
    ops, _, _ = read_details([write_rows(tmp_path / "d.xlsx", rows)], cfg)
    res = calculate(ops, {}, COSTS)
    assert res.compensation == 35 * R
    assert res.total_to_pay == (80 - 10 + 35) * R


def test_summary_fallback_for_missing_columns(cfg, tmp_path):
    rows = [{"art": "A1", "reason": "Продажа", "qty": 1, "sale": 100, "payout": 80}]
    ops, _, present = read_details([write_rows(tmp_path / "d.xlsx", rows, drop=("stor",))], cfg)
    assert "storage_amount" not in present
    summary = WbSummary(storage=12 * R, acceptance=7 * R, deductions=3 * R)
    res = calculate(ops, {}, COSTS, summary, present=present)
    # в файле нет столбцов хранения, приёмки и удержаний: все три из сводки
    assert (res.storage, res.acceptance, res.other) == (12 * R, 7 * R, 3 * R)

    # столбец хранения есть в файле: значение из строк (0) важнее сводки
    full = write_rows(tmp_path / "f.xlsx", rows)
    ops, _, present = read_details([full], cfg)
    res = calculate(ops, {}, COSTS, summary, present=present)
    assert (res.storage, res.acceptance, res.other) == (0, 7 * R, 3 * R)

    # без present сводка не подменяет данные
    res = calculate(ops, {}, COSTS, summary)
    assert (res.storage, res.acceptance, res.other) == (0, 0, 0)
