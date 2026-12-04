"""Azar inyectable y reproducible para el motor.

Todo el motor recibe un objeto `rng` con la interfaz de `random`
(`random()`, `uniform()`, `choice()`, `choices()`). Si no se pasa, se usa el
módulo `random` global, que es lo que esperan los tests que hacen
`patch("random.random", ...)`.

En partidas reales, cada turno usa `turn_rng(seed, step)`: un generador
derivado de la semilla de la partida y del número de acción. Con la semilla y
la lista de acciones se puede reproducir la partida exacta.
"""
from __future__ import annotations

import random
import secrets
from typing import Any, Protocol, Sequence


class Rng(Protocol):
    def random(self) -> float: ...
    def uniform(self, a: float, b: float) -> float: ...
    def choice(self, seq: Sequence[Any]) -> Any: ...
    def choices(self, population: Sequence[Any], weights: Sequence[float] | None = None, *, k: int = 1) -> list[Any]: ...


def new_seed() -> int:
    """Semilla aleatoria de 63 bits (el default de GameState.seed hace lo mismo)."""
    return secrets.randbits(63)


def turn_rng(seed: int, step: int | str) -> random.Random:
    """Generador determinista para la acción `step` de la partida `seed`.

    Se siembra con un string: CPython lo hashea con SHA-512, así que el
    resultado es estable entre ejecuciones y no depende de PYTHONHASHSEED.
    """
    return random.Random(f"mors:{seed}:{step}")
