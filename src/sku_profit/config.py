"""Загрузка и проверка columns.wb.yaml (ТЗ, раздел 6.2-6.4). Неизвестные ключи = ошибка."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .messages import error
from .models import Kind

SignMode = Literal[1, -1, "abs"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ColumnSpec(_Strict):
    aliases: list[str]
    status: Literal["source", "guess", "confirmed"]
    required: bool = False


class ReasonRule(_Strict):
    match: Literal["equals", "contains"]
    values: list[str]
    kind: Kind
    amount_column: str | None = None  # иначе kind_amount_column[kind]
    switch: Literal["pvz_included_in_payout"] | None = None  # при True kind = INCLUDED


class CorrectionSignRule(_Strict):
    contains: list[str]
    sign: Literal[1, -1]


class Signs(_Strict):
    default: SignMode = "abs"
    per_column: dict[str, SignMode] = {}


class ColumnsConfig(_Strict):
    columns: dict[str, ColumnSpec]
    reason_rules: list[ReasonRule]
    kind_amount_column: dict[Kind, str]
    correction_sign_rules: list[CorrectionSignRule] = []
    signs: Signs = Signs()
    pvz_included_in_payout: bool = False  # вопрос: сумма ПВЗ уже внутри «К перечислению»?

    @model_validator(mode="after")
    def _check_references(self) -> ColumnsConfig:
        for rule in self.reason_rules:
            if rule.amount_column is not None and rule.amount_column not in self.columns:
                raise ValueError(f"reason_rules: нет столбца «{rule.amount_column}»")
        for kind, col in self.kind_amount_column.items():
            if col not in self.columns:
                raise ValueError(f"kind_amount_column[{kind.value}]: нет столбца «{col}»")
        for col in self.signs.per_column:
            if col not in self.columns:
                raise ValueError(f"signs.per_column: нет столбца «{col}»")
        return self


class ReconcileCfg(_Strict):
    tolerance_rub: Decimal = Decimal("1.00")


class ReportCfg(_Strict):
    out_dir: Path = Path("./out")
    warnings_limit: int = Field(1000, ge=1)


class LoggingCfg(_Strict):
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"


class AppConfig(_Strict):
    """config.yaml (ТЗ, 9.2). Все значения необязательны; неизвестные ключи = ошибка."""

    reconcile: ReconcileCfg = Field(default_factory=ReconcileCfg)
    report: ReportCfg = Field(default_factory=ReportCfg)
    logging: LoggingCfg = Field(default_factory=LoggingCfg)


def load_app_config(path: Path | None) -> AppConfig:
    if path is None:
        return AppConfig()
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        return AppConfig.model_validate(data)
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise error("E002", file=path.name, reason=str(exc)) from exc


def load_columns(path: Path) -> ColumnsConfig:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
        return ColumnsConfig.model_validate(data)
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise error("E002", file=path.name, reason=str(exc)) from exc
