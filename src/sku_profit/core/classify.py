"""Обоснование для оплаты -> kind (ТЗ, 6.3). Первое совпавшее правило побеждает.

Порядок правил в конфиге: сторно, затем специфичные, затем общее «логистик».
"""

from __future__ import annotations

from ..config import ColumnsConfig
from ..models import Kind
from ..normalize import fold


def classify_rule(reason: str, cfg: ColumnsConfig) -> tuple[Kind, str | None]:
    """(kind, amount_column правила или None -> умолчание для kind)."""
    text = fold(reason)
    for rule in cfg.reason_rules:
        values = [fold(v) for v in rule.values]
        hit = text in values if rule.match == "equals" else any(v in text for v in values)
        if not hit:
            continue
        if rule.switch and getattr(cfg, rule.switch):
            return Kind.INCLUDED, None
        return rule.kind, rule.amount_column
    return Kind.UNKNOWN, None


def classify(reason: str, cfg: ColumnsConfig) -> Kind:
    return classify_rule(reason, cfg)[0]


def correction_sign(reason: str, extra: str, cfg: ColumnsConfig) -> int:
    """Знак корректировки по названию операции; 0 = определить нельзя."""
    text = fold(f"{reason} {extra}")
    for rule in cfg.correction_sign_rules:
        if any(fold(v) in text for v in rule.contains):
            return rule.sign
    return 0
