"""Этап 3: Excel-отчёт, CLI run, коды возврата (T11-T18 на уровне отчёта и CLI)."""

import socket
import time
from datetime import date
from pathlib import Path

import pytest
from conftest import ROOT
from openpyxl import Workbook, load_workbook
from test_v31 import write_rows

from sku_profit import cli
from sku_profit.config import AppConfig, ReportCfg, load_columns
from sku_profit.pipeline import run

WEEK = "2026-10-26"
REPORT = "profit_2026-10-26_2026-11-01.xlsx"


@pytest.fixture
def inputs(tmp_path, golden_detail) -> dict[str, Path]:
    ads = tmp_path / "ads.csv"
    ads.write_text("seller_article,spend_rub\nA1,150\nA2,500\n", encoding="utf-8")
    costs = tmp_path / "costs.csv"
    costs.write_text("seller_article,unit_cost_rub\nA1,100\nA2,250\n", encoding="utf-8")
    summary = tmp_path / "wb_summary.yaml"
    summary.write_text("week_start: 2026-10-26\nsales_rub: 5600.00\n"
                       "payout_for_goods_rub: 4480.00\ntotal_to_pay_rub: 3690.00\n",
                       encoding="utf-8")
    return {"detail": golden_detail, "ads": ads, "costs": costs, "summary": summary}


def argv(inputs, out: Path, *extra: str) -> list[str]:
    return ["run", "--week-start", WEEK, "--detail", str(inputs["detail"]),
            "--ads", str(inputs["ads"]), "--costs", str(inputs["costs"]),
            "--summary", str(inputs["summary"]), "--out", str(out),
            "--columns", str(ROOT / "columns.wb.yaml"), *extra]


def sheets(path: Path) -> dict[str, list[list]]:
    wb = load_workbook(path)
    return {ws.title: [[c.value for c in row] for row in ws.iter_rows()] for ws in wb}


def test_golden_report(inputs, tmp_path, capsys):
    out = tmp_path / "out"
    assert cli.main(argv(inputs, out)) == 0
    path = out / REPORT
    assert path.exists()
    wb = load_workbook(path)
    assert wb.sheetnames == ["Итог", "По артикулам", "Сверка", "Предупреждения"]
    assert all(ws.freeze_panes == "A2" for ws in wb)
    data = sheets(path)

    summary = {row[0]: row[1] for row in data["Итог"][1:]}
    assert summary["Период"] == "26.10.2026 — 01.11.2026"
    assert summary["Прибыль магазина, ₽"] == 660
    assert summary["Маржа магазина"] == pytest.approx(0.165)
    assert summary["Артикулов с расчётом прибыли"] == 2
    assert summary["Артикулов без закупки (исключены)"] == 1
    assert summary["Убыточных артикулов"] == 1
    assert summary["Общие расходы (хранение, приёмка, прочие), ₽"] == 240
    assert summary["Предупреждений"] == 1                  # только W001 (I001 не считается)
    assert isinstance(summary["Прибыль магазина, ₽"], (int, float))  # число, не текст

    rows = data["По артикулам"]
    assert [r[0] for r in rows[1:]] == ["A2", "A1", "Итого"]   # убыток сверху
    assert rows[1][10] == -190 and rows[2][10] == 1090 and rows[3][10] == 900
    assert rows[1][13] == "Убыток, Реклама съедает прибыль"
    assert rows[1][11] == pytest.approx(-0.095) and rows[2][12] == pytest.approx(0.075)
    ws = wb["По артикулам"]
    assert ws["A2"].fill.fgColor.rgb.endswith("FFC7CE")        # убыток: светло-красный
    assert ws["E2"].number_format == "#,##0.00" and ws["L2"].number_format == "0.0%"

    recon = data["Сверка"]
    assert [r[4] for r in recon[1:4]] == ["ОК", "ОК", "ОК"]
    assert [r[1] for r in recon[1:4]] == [5600, 4480, 3690]
    assert recon[-1] == ["Итого к оплате", 3690, None, None, None]

    warns = data["Предупреждения"]
    assert [r[0] for r in warns[1:]] == ["W001", "I001"]
    assert warns[1][3] == "A3"

    out_text = capsys.readouterr().out
    assert "[W001]" in out_text and "[I001]" in out_text
    assert "Отчёт:" in out_text


def test_reproducible(inputs, tmp_path):  # T16
    cli.main(argv(inputs, tmp_path / "o1"))
    cli.main(argv(inputs, tmp_path / "o2"))
    assert sheets(tmp_path / "o1" / REPORT) == sheets(tmp_path / "o2" / REPORT)


def test_no_network(inputs, tmp_path, monkeypatch):  # T17
    def boom(*a, **k):
        raise AssertionError("сетевой вызов запрещён")

    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    assert cli.main(argv(inputs, tmp_path / "out")) == 0


def test_exit_code_user_errors(inputs, tmp_path, capsys):
    out = tmp_path / "out"
    bad = tmp_path / "bad.xlsx"
    wb = Workbook()
    wb.active.append(["Что-то", "Другое"])
    wb.save(bad)
    assert cli.main(argv({**inputs, "detail": bad}, out)) == 1           # T11 через CLI
    assert "[E001]" in capsys.readouterr().err

    assert cli.main(argv({**inputs, "ads": tmp_path / "нет.csv"}, out)) == 1
    assert "[E002]" in capsys.readouterr().err

    bad_args = ["run", "--week-start", "26.10.2026", "--detail", "x", "--ads", "x", "--costs", "x"]
    assert cli.main(bad_args) == 1

    cfg = tmp_path / "config.yaml"
    cfg.write_text("неизвестный_ключ: 1\n", encoding="utf-8")
    assert cli.main(argv(inputs, out, "--config", str(cfg))) == 1
    assert "[E002]" in capsys.readouterr().err


def test_exit_code_internal_error(inputs, tmp_path, monkeypatch, capsys):
    def broken(*a, **k):
        raise RuntimeError("сбой")

    monkeypatch.setattr(cli, "run", broken)
    assert cli.main(argv(inputs, tmp_path / "out")) == 2
    assert "Внутренняя ошибка" in capsys.readouterr().err


def test_negative_total_and_zero_sales(inputs, tmp_path):  # T14, T15
    rows = [
        {"art": "A1", "reason": "Логистика", "deliv": 10},      # у A1 нет продаж
        {"reason": "Хранение", "stor": 500},
    ]
    detail = write_rows(tmp_path / "d.xlsx", rows)
    cfg = load_columns(ROOT / "columns.wb.yaml")
    res = run(date(2026, 10, 26), [detail], inputs["ads"], inputs["costs"], cfg, AppConfig(),
              out_dir=tmp_path / "out")
    data = sheets(res.report_path)
    assert data["Сверка"][-1] == ["Итого к оплате", -510, None, None, None]   # не ошибка
    a1 = data["По артикулам"][1]
    assert a1[0] == "A1" and a1[11] is None and a1[12] is None                 # маржа и ДРР пусты


def test_warnings_limit(inputs, tmp_path):
    cfg = load_columns(ROOT / "columns.wb.yaml")
    app = AppConfig(report=ReportCfg(warnings_limit=1))
    res = run(date(2026, 10, 26), [inputs["detail"]], inputs["ads"], inputs["costs"], cfg, app,
              out_dir=tmp_path / "out")
    warns = sheets(res.report_path)["Предупреждения"]
    assert len(warns) == 3 and warns[-1][2] == "ещё 1…"   # W001 показан, I001 свёрнут


def test_performance_100k_rows(inputs, tmp_path):  # T18
    detail = tmp_path / "big.xlsx"
    wb = Workbook(write_only=True)
    ws = wb.create_sheet()
    keys = ["art", "bc", "reason", "qty", "sale", "payout", "deliv", "pen", "stor", "add",
            "rebill", "ppvz", "srid"]
    from test_v31 import COLS
    ws.append([COLS[k] for k in keys])
    for i in range(100_000):
        art = f"ART{i % 300}"
        if i % 2:
            ws.append([art, f"bc{i % 300}", "Продажа", 1, 1000, 800, None, None, None, None,
                       None, None, f"s{i}"])
        else:
            ws.append([art, f"bc{i % 300}", "Логистика", None, None, None, 50, None, None, None,
                       None, None, f"s{i}"])
    wb.save(detail)

    cfg = load_columns(ROOT / "columns.wb.yaml")
    started = time.perf_counter()
    run(date(2026, 10, 26), [detail], inputs["ads"], inputs["costs"], cfg, AppConfig(),
        out_dir=tmp_path / "out")
    elapsed = time.perf_counter() - started
    print(f"100k строк: {elapsed:.1f} с")
    assert elapsed < 30
