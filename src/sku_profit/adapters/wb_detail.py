"""Детализация WB (xlsx/csv) -> нормализованные операции (ТЗ, разделы 6 и 7, шаги 1-2)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

from ..config import ColumnsConfig
from ..core.classify import classify_rule, correction_sign
from ..messages import Message, make
from ..models import Kind, Operation
from ..normalize import article_key, collapse, sha256_file, to_kopecks
from ._table import is_blank, load_table, parse_decimal

REASON_NOT_FOUND = "баркод не найден"
REASON_AMBIGUOUS = "баркод неоднозначен"


class Details(NamedTuple):
    ops: list[Operation]
    messages: list[Message]
    present: set[str]  # логические столбцы, найденные хотя бы в одном файле


def _text(v: object) -> str | None:
    return None if is_blank(v) else collapse(str(v))


def _kopecks(value: Decimal, logical: str, cfg: ColumnsConfig) -> int:
    """Сумма по правилу знака из конфига, затем по модулю (контракт: суммы неотрицательные)."""
    mode = cfg.signs.per_column.get(logical, cfg.signs.default)
    signed = abs(value) if mode == "abs" else value * mode
    return abs(to_kopecks(signed))


def read_details(paths: Sequence[Path], cfg: ColumnsConfig) -> Details:
    """Один или несколько файлов за неделю; повторный файл (по хэшу) пропускается."""
    ops: list[Operation] = []
    messages: list[Message] = []
    present: set[str] = set()
    seen_files: set[str] = set()
    seen_rows: set[tuple[object, ...]] = set()
    skipped_dups = 0

    for path in paths:
        digest = sha256_file(path)
        if digest in seen_files:
            messages.append(make("W005", file=path.name))
            continue
        seen_files.add(digest)

        file_ops, file_msgs, file_present = _read_one(path, cfg)
        messages.extend(file_msgs)
        present |= file_present
        file_keys: set[tuple[object, ...]] = set()
        for op in file_ops:
            if op.srid:
                key = (op.srid, op.kind, op.raw_reason, op.sale_amount, op.payout_amount,
                       op.amount, op.additional_payment)
                file_keys.add(key)
                if key in seen_rows:  # дубль строки из другого файла недели
                    skipped_dups += 1
                    continue
            ops.append(op)
        seen_rows |= file_keys

    if skipped_dups:
        messages.append(make("W006", n=skipped_dups))
    return Details(recover_articles(ops), messages, present)


def recover_articles(ops: list[Operation]) -> list[Operation]:
    """6.10: артикул строки без артикула берётся из строк с тем же баркодом.

    Не найден или неоднозначен: строка остаётся без артикула, причина пишется в операцию.
    """
    by_barcode: dict[str, dict[str, str]] = {}  # баркод -> {ключ артикула: отображаемый артикул}
    for op in ops:
        if op.seller_article and op.barcode:
            by_barcode.setdefault(op.barcode, {}).setdefault(
                article_key(op.seller_article), op.seller_article)

    result: list[Operation] = []
    for op in ops:
        if op.seller_article or not op.barcode:
            result.append(op)
            continue
        found = by_barcode.get(op.barcode, {})
        if len(found) == 1:
            result.append(replace(op, seller_article=next(iter(found.values()))))
        else:
            reason = REASON_NOT_FOUND if not found else REASON_AMBIGUOUS
            result.append(replace(op, no_article_reason=reason))
    return result


def _read_one(path: Path, cfg: ColumnsConfig) -> tuple[list[Operation], list[Message], set[str]]:
    spec = {k: (c.aliases, c.required) for k, c in cfg.columns.items()}
    table = load_table(path, spec)
    present = table.present
    name = path.name

    ops: list[Operation] = []
    unresolved: Counter[str] = Counter()  # UNKNOWN и корректировки с неопределённым знаком
    missing: Counter[str] = Counter()     # нет нужного столбца суммы -> число строк (W008)

    def money(row: dict, row_no: int, logical: str) -> int:
        value = parse_decimal(row.get(logical), column=cfg.columns[logical].aliases[0],
                              file=name, row=row_no)
        return _kopecks(value, logical, cfg)

    for row_no, row in table.rows:
        reason = _text(row.get("payment_reason"))
        if reason is None:  # строка-итог или пустая строка внутри данных (вопрос 8)
            continue
        kind, rule_column = classify_rule(reason, cfg)
        extra = money(row, row_no, "additional_payment") if "additional_payment" in present else 0
        common = {
            "row_id": f"{name}:{row_no}",
            "kind": kind,
            "raw_reason": reason,
            "seller_article": _text(row.get("seller_article")),
            "barcode": _text(row.get("barcode")),
            "subject": _text(row.get("subject")),
            "srid": _text(row.get("srid")),
            "additional_payment": extra,
        }

        if kind is Kind.UNKNOWN:
            unresolved[reason] += 1
            ops.append(Operation(**common))
            continue

        if kind in (Kind.SALE, Kind.RETURN):
            ops.append(Operation(
                **common,
                qty=abs(int(parse_decimal(row.get("qty"), column=cfg.columns["qty"].aliases[0],
                                          file=name, row=row_no))),
                sale_amount=money(row, row_no, "sale_amount"),
                payout_amount=money(row, row_no, "payout_amount"),
            ))
            continue

        amount = 0
        logical = rule_column or cfg.kind_amount_column.get(kind)
        if kind is not Kind.INCLUDED and logical is not None:
            if logical in present:
                amount = money(row, row_no, logical)
            else:
                missing[logical] += 1

        sign = 0
        if kind is Kind.CORRECTION:
            sign = correction_sign(reason, _text(row.get("penalty_kind")) or "", cfg)
            if sign == 0:
                unresolved[reason] += 1
        ops.append(Operation(**common, amount=amount, amount_sign=sign))

    messages = [make("W002", reason=r, n=n) for r, n in sorted(unresolved.items())]
    if missing:  # один раз на файл
        columns = ", ".join(f"«{cfg.columns[c].aliases[0]}»" for c in sorted(missing))
        messages.append(make("W008", file=name, columns=columns, n=sum(missing.values())))
    return ops, messages, present
