"""CLI: `run` (расчёт и отчёт) и `inspect` (разбор реального файла).

Коды возврата: 0 отчёт построен (возможно, с предупреждениями); 1 ошибка пользователя или
данных (E*); 2 внутренняя ошибка.
"""

from __future__ import annotations

import argparse
import logging
import sys
import traceback
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import NoReturn

from .config import load_app_config, load_columns
from .inspect_file import inspect_file
from .io_utils import FileReadError
from .messages import Level, UserError, make
from .pipeline import run

DEFAULT_COLUMNS = Path("columns.wb.yaml")


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:  # ошибка аргументов = ошибка пользователя (код 1)
        self.print_usage(sys.stderr)
        print(f"{self.prog}: ошибка: {message}", file=sys.stderr)
        raise SystemExit(1)


def _date(text: str) -> date:
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"неверная дата «{text}», нужен формат ГГГГ-ММ-ДД") from exc


def _decimal(text: str) -> Decimal:
    try:
        return Decimal(text.replace(",", "."))
    except InvalidOperation as exc:
        raise argparse.ArgumentTypeError(f"неверное число «{text}»") from exc


def _build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog="sku-profit")
    sub = parser.add_subparsers(dest="command", required=True)

    p_run = sub.add_parser("run", help="посчитать прибыль по артикулам и записать Excel")
    p_run.add_argument("--week-start", type=_date, required=True, help="ГГГГ-ММ-ДД")
    p_run.add_argument("--detail", type=Path, action="append", required=True,
                       help="детализация WB (можно несколько файлов за неделю)")
    p_run.add_argument("--ads", type=Path, required=True)
    p_run.add_argument("--costs", type=Path, required=True)
    p_run.add_argument("--summary", type=Path, default=None, help="wb_summary.yaml для сверки")
    p_run.add_argument("--out", type=Path, default=None)
    p_run.add_argument("--config", type=Path, default=None)
    p_run.add_argument("--columns", type=Path, default=None, help="columns.wb.yaml")
    p_run.add_argument("--tolerance", type=_decimal, default=None, help="допуск сверки, ₽")
    p_run.add_argument("-v", "--verbose", action="store_true")

    p_inspect = sub.add_parser("inspect", help="разобрать реальный файл детализации WB")
    p_inspect.add_argument("file", type=Path)
    p_inspect.add_argument("--sheet", default=None)
    p_inspect.add_argument("--rows", type=int, default=20)
    return parser


def _print_messages(messages: list, verbose: bool) -> None:
    """Каждое сообщение в консоль; I001 одной сводной строкой (кроме -v)."""
    infos = [m for m in messages if m.code == "I001"]
    for m in messages:
        if m.code == "I001" and not verbose:
            continue
        print(f"[{m.code}] {m.text}")
    if infos and not verbose:
        print(f"[I001] У {len(infos)} артикулов нет рекламы, расход принят равным 0")


def _run(args: argparse.Namespace) -> int:
    app = load_app_config(args.config)
    level = logging.DEBUG if args.verbose else getattr(logging, app.logging.level)
    logging.basicConfig(level=level, format="%(levelname)s %(message)s", stream=sys.stderr)

    columns_path = args.columns or DEFAULT_COLUMNS
    if not columns_path.exists():
        raise UserError(make("E002", file=columns_path.name, reason="файл не найден"))
    columns = load_columns(columns_path)

    for path in [*args.detail, args.ads, args.costs, *([args.summary] if args.summary else [])]:
        if not path.exists():
            raise UserError(make("E002", file=path.name, reason="файл не найден"))

    result = run(args.week_start, args.detail, args.ads, args.costs, columns, app,
                 summary_path=args.summary, out_dir=args.out, tolerance_rub=args.tolerance)
    _print_messages(result.messages, args.verbose)
    warnings = sum(1 for m in result.messages if m.level is Level.WARNING)
    print(f"Отчёт: {result.report_path}")
    print(f"Артикулов с расчётом: {len(result.store.costed)}, предупреждений: {warnings}")
    return 0


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")

    try:
        args = _build_parser().parse_args(argv)
    except SystemExit as exc:  # ошибка аргументов (код 1) или --help (код 0)
        return int(exc.code or 0)
    try:
        if args.command == "inspect":
            inspect_file(args.file, args.sheet, args.rows)
            return 0
        return _run(args)
    except UserError as exc:
        print(f"[{exc.message.code}] {exc.message.text}", file=sys.stderr)
        return 1
    except FileReadError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    except FileNotFoundError as exc:
        print(f"[E002] Не удалось прочитать файл «{Path(exc.filename or '').name}»: "
              "файл не найден", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - любая непредвиденная ошибка = код 2
        print(f"Внутренняя ошибка: {type(exc).__name__}", file=sys.stderr)
        if getattr(args, "verbose", False):
            traceback.print_exc()
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
