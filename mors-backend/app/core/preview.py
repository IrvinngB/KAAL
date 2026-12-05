"""Vista previa de cada acción para el jugador (qué cuesta, qué riesgo tiene).

Usa el motor real con un azar "sin mala suerte" (nunca hay caída), así que los
números no pueden desincronizarse de las reglas. El riesgo de caída se informa
aparte, con la misma función que usa el motor.
"""
from __future__ import annotations

from pydantic import BaseModel

from app.core.game_engine import (
    _weather_mod,
    aggressive_fall_chance,
    has_fixed_ropes,
    process,
    role_modifiers,
)
from app.models.enums import ActionType, WeatherState
from app.models.game_state import GameState


class ActionPreview(BaseModel):
    available: bool
    reason: str | None = None          # por qué no se puede (si available=False)
    stamina_delta: float = 0.0         # efecto de la acción sobre la stamina
    hp_delta: float = 0.0              # HP de este turno sin contar eventos (hipoxia, frío, curación…)
    hypoxia_delta: float = 0.0         # parte de hp_delta causada por la altura
    altitude_delta: float = 0.0
    fall_chance: float | None = None   # solo avance agresivo
    fixed_ropes: bool = False          # el avance agresivo va sobre cuerdas fijas
    ends_turn: bool = True


class _NoBadLuck:
    """RNG que nunca dispara caídas: la previsualización muestra el resultado esperado."""

    def random(self) -> float:
        return 0.999999999

    def uniform(self, a: float, b: float) -> float:
        return a

    def choice(self, seq):
        return seq[0]

    def choices(self, population, weights=None, *, k=1):
        return [population[0]] * k


def action_previews(state: GameState) -> dict[str, ActionPreview]:
    out: dict[str, ActionPreview] = {}
    for action in ActionType:
        try:
            new_state, deltas, _ = process(state, action, _NoBadLuck())
        except ValueError as e:
            out[action.value] = ActionPreview(available=False, reason=str(e), ends_turn=action != ActionType.TOGGLE_OXYGEN)
            continue
        preview = ActionPreview(
            available=True,
            stamina_delta=round(deltas.stamina_delta, 2),
            hp_delta=round(deltas.hp_delta, 2),
            hypoxia_delta=round(deltas.hypoxia_delta, 2),
            altitude_delta=deltas.altitude_delta,
            ends_turn=action != ActionType.TOGGLE_OXYGEN,
        )
        if action == ActionType.ADVANCE_AGGRESSIVE and deltas.altitude_delta > 0:
            weather = WeatherState(state.weather)
            ropes = has_fixed_ropes(state)
            preview.fixed_ropes = ropes
            preview.fall_chance = round(min(1.0, aggressive_fall_chance(
                state.player.stamina,
                state.player.max_stamina,
                state.player.consecutive_aggressive_actions + 1,
                _weather_mod(weather),
                ropes,
                role_modifiers(state.role).fall_chance_multiplier,
            )), 4)
        out[action.value] = preview
    return out
