"""Генератор синтетики даёт независимый эталон; программа обязана с ним совпасть."""

import sys
from datetime import date

import pytest
from conftest import ROOT

from sku_profit.config import AppConfig, load_columns
from sku_profit.core.calc import ADS_EAT_PROFIT, LOSS
from sku_profit.normalize import article_key
from sku_profit.pipeline import run

sys.path.insert(0, str(ROOT / "tools"))
import make_synthetic


@pytest.mark.parametrize("seed", [42, 7, 2026])
def test_program_matches_independent_truth(tmp_path, seed):
    truth = make_synthetic.generate(tmp_path / "in", seed)
    d = tmp_path / "in"
    res = run(
        date(2026, 10, 26), [d / "detail_part1.xlsx", d / "detail_part2.xlsx"],
        d / "ads.csv", d / "costs.csv", load_columns(ROOT / "columns.wb.yaml"), AppConfig(),
        summary_path=d / "wb_summary.yaml", out_dir=tmp_path / "out",
    )
    store = res.store

    assert store.profit == truth.store_profit
    assert (store.total_sales_all, store.total_payout_all, store.total_to_pay) == (
        truth.sales_all, truth.payout_all, truth.total_to_pay)
    assert [r.status for r in store.recon] == ["ОК", "ОК", "ОК"]
    assert store.other == truth.other
    assert store.compensation == truth.compensation

    got = {a.key: a.profit for a in store.costed}
    want = {article_key(k): v.profit for k, v in truth.costed.items()}
    assert got == want
    assert len(store.articles) == make_synthetic.N_ARTICLES
    assert sorted(a.article for a in store.articles if LOSS in a.flags) == truth.losses
    assert any(ADS_EAT_PROFIT in a.flags for a in store.articles)

    codes = {m.code for m in res.messages}
    assert codes == {"W001", "W002", "W003", "W009", "I001"}   # и ни одного W004/W005/W006/E*


def test_week_is_split_over_two_files(tmp_path):
    make_synthetic.generate(tmp_path, 42)
    assert (tmp_path / "detail_part1.xlsx").exists() and (tmp_path / "detail_part2.xlsx").exists()


def test_generator_is_deterministic(tmp_path):
    a = make_synthetic.generate(tmp_path / "a", 42)
    b = make_synthetic.generate(tmp_path / "b", 42)
    assert a.store_profit == b.store_profit
    assert (tmp_path / "a" / "ads.csv").read_text() == (tmp_path / "b" / "ads.csv").read_text()
