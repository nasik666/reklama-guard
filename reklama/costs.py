"""Стоимость AI-разбора по токенам, которые вернул Claude API (сохраняются в AnalysisResult.llm_usage).

Цены — $ за миллион токенов: вход, выход, чтение кэша, запись кэша (5 минут = 1,25 × вход).
Источник: документация Claude API (модели и prompt caching), проверено 02.12.2026. Haiku 5.5: цена для промпта
до 100K токенов; чтение кэша — стандартные 0,1 × вход.
"""

from __future__ import annotations

PRICES_PER_MTOK: dict[str, tuple[float, float, float, float]] = {
    "claude-opus-5-5": (4.0, 20.0, 0.20, 5.0),
    "claude-haiku-5-5": (0.10, 0.50, 0.01, 0.125),
}


def cost_usd(model: str | None, usage: dict | None) -> float | None:
    """Стоимость одного разбора в долларах; None — модель без известной цены или токены не записаны."""
    if not model or not usage:
        return None
    price = next((p for name, p in PRICES_PER_MTOK.items() if model.startswith(name)), None)
    if price is None:
        return None
    tokens = (usage.get("input", 0), usage.get("output", 0), usage.get("cache_read", 0), usage.get("cache_write", 0))
    return sum(t * p for t, p in zip(tokens, price)) / 1_000_000
