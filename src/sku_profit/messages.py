"""Коды и тексты сообщений (ТЗ, раздел 9.3). Коды постоянные, тексты на русском."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any


class Level(str, Enum):
    ERROR = "Ошибка"
    WARNING = "Предупреждение"
    INFO = "Информация"


TEMPLATES: dict[str, tuple[Level, str]] = {
    "E001": (
        Level.ERROR,
        "В файле «{file}» нет обязательного столбца «{logical}». Найдены столбцы: {found}",
    ),
    "E002": (Level.ERROR, "Не удалось прочитать файл «{file}»: {reason}"),
    "E003": (Level.ERROR, "Неподдерживаемый формат файла «{file}». Нужны .xlsx или .csv"),
    "E005": (
        Level.ERROR,
        "Нечисловое значение «{value}» в столбце «{column}», файл «{file}», строка {row}",
    ),
    "E006": (Level.ERROR, "Артикул «{article}» повторяется в таблице себестоимости"),
    "W001": (Level.WARNING, "Артикул «{article}» без закупки, исключён из расчёта прибыли"),
    "W002": (
        Level.WARNING,
        "Неизвестное обоснование оплаты «{reason}»: {n} строк, суммы не учтены",
    ),
    "W003": (
        Level.WARNING,
        (
            "Логистика или штрафы без артикула ({reason}): {n} строк, сумма {sum} ₽ "
            "отнесена к общим расходам"
        ),
    ),
    "W004": (Level.WARNING, "Расхождение «{name}»: {diff} ₽ (допуск {tol} ₽)"),
    "W005": (Level.WARNING, "Файл «{file}» уже загружен (совпал хэш), пропущен"),
    "W006": (Level.WARNING, "Пропущены дублирующиеся строки: {n}"),
    "W007": (Level.WARNING, "У артикула «{article}» отрицательные продажи за неделю"),
    "W008": (
        Level.WARNING,
        "В файле «{file}» нет столбцов суммы: {columns}. Суммы {n} строк приняты равными 0",
    ),
    "W009": (
        Level.WARNING,
        (
            "Продажи и возвраты без артикула: {n} строк, выручка {sales} ₽, "
            "К перечислению {payout} ₽. В прибыль и в общие расходы не входят, "
            "учтены в сверке"
        ),
    ),
    "I001": (Level.INFO, "У артикула «{article}» нет рекламы, расход принят равным 0"),
}


@dataclass(frozen=True, slots=True)
class Message:
    code: str
    level: Level
    text: str
    article: str | None = None
    file: str | None = None
    row: int | None = None


def make(code: str, **fields: Any) -> Message:
    level, template = TEMPLATES[code]
    return Message(
        code=code,
        level=level,
        text=template.format(**fields),
        article=fields.get("article"),
        file=fields.get("file"),
        row=fields.get("row"),
    )


class UserError(Exception):
    """Ошибка пользователя или данных (код возврата 1)."""

    def __init__(self, message: Message) -> None:
        super().__init__(message.text)
        self.message = message


def error(code: str, **fields: Any) -> UserError:
    return UserError(make(code, **fields))
