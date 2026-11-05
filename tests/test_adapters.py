from pathlib import Path

import pytest
from conftest import GOLDEN_ROWS, HEADERS, write_detail

from sku_profit.adapters.simple_ads import read_ads
from sku_profit.adapters.simple_costs import read_costs
from sku_profit.adapters.wb_detail import read_details
from sku_profit.core.classify import classify
from sku_profit.io_utils import parse_number
from sku_profit.messages import UserError
from sku_profit.models import Kind
from sku_profit.normalize import article_key


def test_golden_operations(cfg, golden_detail):
    """Нормализованные операции совпадают с таблицей раздела 10 (в копейках)."""
    ops, msgs, _ = read_details([golden_detail], cfg)
    assert msgs == []
    got = [(o.seller_article, o.kind, o.qty, o.sale_amount, o.payout_amount, o.amount)
           for o in ops]
    K, A = Kind, None
    assert got == [
        ("A1", K.SALE, 3, 300000, 240000, 0),
        ("A1", K.RETURN, 1, 100000, 80000, 0),  # возврат положительным числом
        ("A1", K.LOGISTICS, 0, 0, 0, 8000),
        ("A1", K.LOGISTICS, 0, 0, 0, 8000),
        ("A2", K.SALE, 4, 200000, 160000, 0),
        ("A2", K.LOGISTICS, 0, 0, 0, 12000),
        ("A2", K.LOGISTICS, 0, 0, 0, 12000),
        ("A2", K.PENALTY, 0, 0, 0, 5000),
        ("A3", K.SALE, 2, 160000, 128000, 0),
        ("A3", K.LOGISTICS, 0, 0, 0, 10000),
        (A, K.STORAGE, 0, 0, 0, 12000),
        (A, K.ACCEPTANCE, 0, 0, 0, 8000),
        (A, K.DEDUCTION, 0, 0, 0, 4000),
    ]


def test_pvz_is_logistics_not_return(cfg):  # T5
    assert classify("Выдача и возврат товара на ПВЗ", cfg) is Kind.LOGISTICS
    assert classify("Возврат", cfg) is Kind.RETURN


def test_unknown_reason(cfg, tmp_path):  # T6
    rows = [*GOLDEN_ROWS, ("A1", "Новая операция WB", None, None, None, None, None, None, None, 9)]
    ops, msgs, _ = read_details([write_detail(tmp_path / "d.xlsx", rows)], cfg)
    assert [m.code for m in msgs] == ["W002"]
    assert "Новая операция WB" in msgs[0].text
    unknown = [o for o in ops if o.kind is Kind.UNKNOWN]
    assert len(unknown) == 1 and unknown[0].amount == 0


def test_same_file_twice(cfg, golden_detail, tmp_path):  # T3
    copy = tmp_path / "copy.xlsx"
    copy.write_bytes(golden_detail.read_bytes())
    ops, msgs, _ = read_details([golden_detail, copy], cfg)
    assert len(ops) == len(GOLDEN_ROWS)
    assert [m.code for m in msgs] == ["W005"]


def test_duplicate_rows_across_files(cfg, tmp_path):
    a = write_detail(tmp_path / "a.xlsx", GOLDEN_ROWS[:2])
    b = write_detail(tmp_path / "b.xlsx", GOLDEN_ROWS[:3])  # r1, r2 те же srid и суммы
    ops, msgs, _ = read_details([a, b], cfg)
    assert len(ops) == 3
    assert [m.code for m in msgs] == ["W006"]


def test_missing_required_column(cfg, tmp_path):  # T11
    headers = [h for h in HEADERS if h != "Кол-во"]
    wb_path = tmp_path / "bad.xlsx"
    from openpyxl import Workbook

    wb = Workbook()
    wb.active.append(headers)
    wb.active.append(["x"] * len(headers))
    wb.save(wb_path)
    with pytest.raises(UserError) as exc:
        read_details([wb_path], cfg)
    assert exc.value.message.code == "E001"
    assert "Артикул поставщика" in exc.value.message.text


def test_non_numeric_amount(cfg, tmp_path):  # T12
    rows = [("A1", "Продажа", 1, "abc", 100, None, None, None, None, None)]
    with pytest.raises(UserError) as exc:
        read_details([write_detail(tmp_path / "d.xlsx", rows)], cfg)
    m = exc.value.message
    assert m.code == "E005" and m.row == 3  # строка 1 заголовок-название, 2 шапка, 3 данные


def test_number_formats():  # T9
    from decimal import Decimal

    for raw in ("1 234,56", "1234.56", "1 234,56", 1234.56):
        assert parse_number(raw) == Decimal("1234.56")
    assert parse_number("−12,5") == Decimal("-12.5")
    assert parse_number("") is None


def test_article_variants():  # T10
    assert article_key("A1 ") == article_key("a1") == article_key("A1")
    assert article_key("007") != article_key("7")


def test_ads_and_costs(tmp_path):
    ads = tmp_path / "ads.csv"
    ads.write_text('seller_article,spend_rub\nA1,100\n"a1 ","50,5"\nA2,"500,00"\n',
                   encoding="utf-8")
    assert read_ads(ads) == {"a1": 15050, "a2": 50000}  # дубли артикула суммируются
    costs = tmp_path / "costs.csv"
    costs.write_text("seller_article;unit_cost_rub\nA1;100\nA2;250,5\n", encoding="utf-8")
    assert read_costs(costs).by_article == {"a1": 10000, "a2": 25050}
    dup = tmp_path / "dup.csv"
    dup.write_text("seller_article;unit_cost_rub\nA1;100\na1;200\n", encoding="utf-8")
    with pytest.raises(UserError) as exc:
        read_costs(dup)
    assert exc.value.message.code == "E006"


def test_unsupported_format(cfg, tmp_path: Path):
    p = tmp_path / "x.txt"
    p.write_text("x")
    with pytest.raises(UserError) as exc:
        read_details([p], cfg)
    assert exc.value.message.code == "E003"
