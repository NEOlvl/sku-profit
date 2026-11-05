from decimal import Decimal

from conftest import GOLDEN_ROWS, write_detail

from sku_profit.adapters.wb_detail import read_details
from sku_profit.core.calc import ADS_EAT_PROFIT, LOSS, calculate
from sku_profit.core.reconcile import MISMATCH, NO_DATA, OK, WbSummary
from sku_profit.models import Costs, Kind, Operation

R = 100  # рубль в копейках

ADS = {"a1": 150 * R, "a2": 500 * R}
COSTS = Costs(by_article={"a1": 100 * R, "a2": 250 * R})


def op(kind, article=None, qty=0, sale=0, payout=0, amount=0, sign=0, rid="x"):
    return Operation(row_id=rid, kind=kind, raw_reason=kind.value, seller_article=article,
                     qty=qty, sale_amount=sale * R, payout_amount=payout * R,
                     amount=amount * R, amount_sign=sign)


def golden_ops():
    K = Kind
    return [
        op(K.SALE, "A1", 3, 3000, 2400), op(K.RETURN, "A1", 1, 1000, 800),
        op(K.LOGISTICS, "A1", amount=80), op(K.LOGISTICS, "A1", amount=80),
        op(K.SALE, "A2", 4, 2000, 1600),
        op(K.LOGISTICS, "A2", amount=120), op(K.LOGISTICS, "A2", amount=120),
        op(K.PENALTY, "A2", amount=50),
        op(K.SALE, "A3", 2, 1600, 1280), op(K.LOGISTICS, "A3", amount=100),
        op(K.STORAGE, amount=120), op(K.ACCEPTANCE, amount=80), op(K.DEDUCTION, amount=40),
    ]


def test_golden_example():  # T1
    res = calculate(golden_ops(), ADS, COSTS)
    by = {a.article: a for a in res.articles}

    a1, a2, a3 = by["A1"], by["A2"], by["A3"]
    assert (a1.sales, a1.payout, a1.logistics, a1.penalties) == (2000*R, 1600*R, 160*R, 0)
    assert (a1.ads, a1.cost, a1.profit_before_ads, a1.profit) == (150*R, 200*R, 1240*R, 1090*R)
    assert (a1.margin, a1.drr, a1.flags) == (Decimal("0.545"), Decimal("0.075"), [])

    assert (a2.logistics, a2.penalties, a2.cost) == (240*R, 50*R, 1000*R)
    assert (a2.profit_before_ads, a2.profit) == (310*R, -190*R)
    assert (a2.margin, a2.drr) == (Decimal("-0.095"), Decimal("0.250"))
    assert a2.flags == [LOSS, ADS_EAT_PROFIT]

    assert not a3.has_cost and a3.profit is None

    assert (res.storage, res.acceptance, res.other, res.general_costs) == (120*R, 80*R, 40*R, 240*R)
    assert res.profit == 660 * R
    assert res.margin == Decimal("0.165")
    assert (res.total_sales_all, res.total_payout_all, res.total_to_pay) == (
        5600*R, 4480*R, 3690*R)
    # ровно W001 и I001 для A3; хранение, приёмка и удержание без артикула W003 не дают
    assert [(m.code, m.article) for m in res.messages] == [("I001", "A3"), ("W001", "A3")]
    assert [a.article for a in res.articles] == ["A2", "A1", "A3"]  # убытки сверху, без закупки в конце


def test_golden_via_adapter(cfg, golden_detail):
    ops, *_ = read_details([golden_detail], cfg)
    res = calculate(ops, ADS, COSTS, WbSummary(5600*R, 4480*R, 3690*R))
    assert res.profit == 660 * R
    assert [r.status for r in res.recon] == [OK, OK, OK]


def test_two_files_same_week(cfg, tmp_path):  # T2
    a = write_detail(tmp_path / "a.xlsx", GOLDEN_ROWS[:6])
    b = write_detail(tmp_path / "b.xlsx", GOLDEN_ROWS[6:])
    ops, msgs, _ = read_details([a, b], cfg)
    assert msgs == []  # srid совпадают по номеру, но операции и суммы разные: это не дубли
    res = calculate(ops, ADS, COSTS)
    whole = calculate(read_details([write_detail(tmp_path / "w.xlsx")], cfg)[0], ADS, COSTS)
    assert res.total_to_pay == whole.total_to_pay == 3690 * R
    assert res.profit == whole.profit == 660 * R


def test_no_cost_excluded_but_in_reconciliation():  # T4
    res = calculate(golden_ops(), ADS, COSTS)
    assert res.profit == 660 * R                       # A3 не влияет на прибыль
    assert res.total_sales_all == 5600 * R             # но есть в сверке
    assert [a.article for a in res.without_cost] == ["A3"]


def test_general_rows_without_article_give_no_w003():  # T7
    """Хранение, приёмка, удержания без артикула: артикула нет по определению."""
    general = [op(Kind.STORAGE, amount=120), op(Kind.ACCEPTANCE, amount=80),
               op(Kind.DEDUCTION, amount=40)]
    res = calculate(general, {}, COSTS)
    assert "W003" not in {m.code for m in res.messages}
    assert (res.storage, res.acceptance, res.other) == (120 * R, 80 * R, 40 * R)

    # а логистика без артикула и без баркода по-прежнему даёт W003
    res = calculate([*general, op(Kind.LOGISTICS, amount=10)], {}, COSTS)
    w003 = [m for m in res.messages if m.code == "W003"]
    assert len(w003) == 1
    assert "(нет артикула и баркода): 1 строк, сумма 10.00" in w003[0].text
    assert (res.storage, res.acceptance, res.other) == (120 * R, 80 * R, 50 * R)


def test_return_without_sale(cfg):  # T8
    ops = [op(Kind.RETURN, "A1", 1, 500, 400)]
    res = calculate(ops, {}, COSTS)
    a = res.articles[0]
    assert a.sales == -500 * R and a.margin is None and a.drr is None
    assert "W007" in {m.code for m in res.messages}
    assert a.cost == -100 * R            # (0 - 1) шт × 100 ₽
    assert a.profit == -300 * R          # -400 - 0 - (-100)


def test_zero_sales_no_ratio():  # T15
    res = calculate([op(Kind.LOGISTICS, "A1", amount=10)], {"a1": 5 * R}, COSTS)
    a = res.articles[0]
    assert a.sales == 0 and a.margin is None and a.drr is None
    assert res.margin is None


def test_negative_total_to_pay():  # T14
    ops = [op(Kind.SALE, "A1", 1, 100, 80), op(Kind.STORAGE, amount=500)]
    res = calculate(ops, {}, COSTS)
    assert res.total_to_pay == -420 * R


def test_reconcile_mismatch():  # T13
    wb = WbSummary(5600*R, 4480*R, 3688*R)
    res = calculate(golden_ops(), ADS, COSTS, wb)
    assert [r.status for r in res.recon] == [OK, OK, MISMATCH]
    assert res.recon[2].diff == 2 * R
    res = calculate(golden_ops(), ADS, COSTS, wb, tolerance=2*R)  # граница допуска включена
    assert res.recon[2].status == OK
    res = calculate(golden_ops(), ADS, COSTS, WbSummary(None, None, 3000*R))
    assert [r.status for r in res.recon] == [NO_DATA, NO_DATA, MISMATCH]
    assert any(m.code == "W004" for m in res.messages)


def test_correction_and_compensation():
    ops = [op(Kind.SALE, "A1", 1, 100, 80), op(Kind.COMPENSATION, amount=30),
           op(Kind.CORRECTION, amount=20, sign=-1), op(Kind.CORRECTION, amount=5, sign=0)]
    res = calculate(ops, {}, COSTS)
    assert (res.compensation, res.correction) == (30 * R, -20 * R)
    assert res.total_to_pay == (80 + 30 - 20) * R


def test_reproducible():  # T16
    a = calculate(golden_ops(), ADS, COSTS)
    b = calculate(golden_ops(), ADS, COSTS)
    assert a == b
