"""Adaptador: usar mors_core (Rust) con los modelos Pydantic del backend.

Así se vería la integración por request en FastAPI: GameState -> dict -> Rust
-> dict -> GameState. El costo de convertir es parte del benchmark.
"""
from __future__ import annotations

import random

import mors_core

from app.models.game_state import GameState

# Campos que entiende el motor en Rust (todo lo que afecta la mecánica)
MECHANIC_FIELDS = {
    "status", "turn", "player", "consumables", "weather", "weather_forecast",
    "forecast_reliability", "route_secured", "death_cause",
    "turns_without_stamina_recovery", "role", "free_heal_used",
    "last_action", "last_event_type", "forecast_window",
}


def _mechanics(state: GameState) -> dict:
    d = state.model_dump(include=MECHANIC_FIELDS)
    d["weather_queue"] = list(state.weather_queue)  # campo oculto (exclude=True), Rust lo necesita
    return d


def rust_turn_dict(state_dict: dict, action: str, seed: int | None = None) -> dict:
    """Turno sobre dicts puros (sin Pydantic)."""
    if seed is None:
        seed = random.getrandbits(64)
    return mors_core.process_turn(state_dict, action, seed)


def rust_play_turn(state: GameState, action: str, seed: int | None = None) -> tuple[GameState, dict]:
    """Drop-in de un turno: recibe y devuelve GameState de Pydantic."""
    out = rust_turn_dict(_mechanics(state), action, seed)
    new_state = GameState(
        session_id=state.session_id,
        narrative_log=state.narrative_log,
        created_at=state.created_at,
        seed=state.seed,
        rng_step=state.rng_step + 1,
        **out["state"],
    )
    return new_state, out
