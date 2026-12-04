"""Turno completo de MORS: acción + clima + evento, en un solo lugar.

Esto antes estaba repartido entre game_engine, event_service y GameService.
Ahora toda la mecánica vive en app/core y es pura: recibe estado, acción y un
generador de azar, y devuelve el resultado sin tocar repositorio ni narrativa.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone

from app import balance
from app.core.events import roll_event
from app.core.game_engine import is_night_turn, process, role_modifiers
from app.core.markov_weather import compute_forecast_reliability, generate_forecast, next_weather
from app.core.rng import new_seed, turn_rng
from app.models.enums import ActionType, DeathCause, SessionStatus, WeatherState
from app.models.game_state import GameState, TurnDeltas

# Qué causa de muerte asignar cuando un evento mata al jugador
_EVENT_DEATH_CAUSE = {
    "PULMONARY_EDEMA": DeathCause.DEAD_EDEMA,
    "TENT_COLLAPSE": DeathCause.DEAD_STORM,
    "WIND_GUST": DeathCause.DEAD_STORM,
}


@dataclass
class TurnOutcome:
    new_state: GameState
    deltas: TurnDeltas
    event: dict | None = None
    warnings: list[str] = field(default_factory=list)

    @property
    def is_terminal(self) -> bool:
        return _status(self.new_state) in ("DEAD", "SUMMIT", "ABANDONED")


def _status(state: GameState) -> str:
    s = state.status
    return s.value if hasattr(s, "value") else str(s)


def create_initial_state(
    role_id: str = "",
    session_id: str = "",
    seed: int | None = None,
    rng=None,
) -> GameState:
    """Estado inicial de una partida, con el rol aplicado y el primer pronóstico.

    `rng` es opcional: por defecto se deriva de la semilla, así que la misma
    semilla siempre arranca igual.
    """
    if seed is None:
        seed = new_seed()
    if rng is None:
        rng = turn_rng(seed, "init")

    B = balance.CURRENT
    state = GameState(session_id=session_id, role=role_id, seed=seed)

    st = B.start
    p, c = state.player, state.consumables
    p.hp, p.stamina, p.body_temp, p.willpower = st.hp, st.stamina, st.body_temp, st.willpower
    p.altitude = p.max_altitude_reached = B.altitude.start
    c.food_rations, c.gas_canisters = st.food_rations, st.gas_canisters
    c.oxygen_tanks, c.rope_sections, c.oxygen_pct = st.oxygen_tanks, st.rope_sections, st.oxygen_pct

    role_def = B.roles.get(role_id) if role_id else None
    if role_def is not None:
        p.hp = max(0.0, min(100.0, p.hp + role_def.hp_delta))
        p.stamina = max(0.0, min(100.0, p.stamina + role_def.stamina_delta))
        p.willpower = max(0.0, min(100.0, p.willpower + role_def.willpower_delta))
        for item_key, item_delta in role_def.starting_equipment.items():
            if hasattr(state.consumables, item_key):
                current = getattr(state.consumables, item_key)
                if isinstance(current, float):
                    setattr(state.consumables, item_key, min(100.0, current + item_delta))
                else:
                    setattr(state.consumables, item_key, current + item_delta)

    reliability = min(1.0, 1.0 + role_modifiers(role_id).forecast_reliability_bonus)
    state.weather = WeatherState.CLEAR
    state.weather_forecast = generate_forecast(WeatherState.CLEAR, reliability, rng)
    state.forecast_reliability = reliability
    return state


def _apply_event(state: GameState, deltas: TurnDeltas, event: dict, hp_mitigation: float) -> None:
    raw_hp = event.get("hp_delta", 0)
    if raw_hp and hp_mitigation > 0:
        event["hp_delta"] = raw_hp * (1 - hp_mitigation)

    for key in ("hp_delta", "stamina_delta", "temp_delta", "willpower_delta", "oxygen_delta"):
        value = event.get(key, 0)
        if value:
            setattr(deltas, key, getattr(deltas, key) + value)

    p, c = state.player, state.consumables
    if event.get("hp_delta"):
        p.hp = max(0.0, min(100.0, p.hp + event["hp_delta"]))
    if event.get("stamina_delta"):
        p.stamina = max(0.0, min(100.0, p.stamina + event["stamina_delta"]))
    if event.get("temp_delta"):
        p.body_temp = max(0.0, min(balance.CURRENT.body_temp.max, p.body_temp + event["temp_delta"]))
    if event.get("willpower_delta"):
        p.willpower = max(0.0, min(100.0, p.willpower + event["willpower_delta"]))
    if event.get("oxygen_delta"):
        c.oxygen_pct = max(0.0, min(100.0, c.oxygen_pct + event["oxygen_delta"]))
    if event.get("rope_delta"):
        c.rope_sections = max(0, c.rope_sections + event["rope_delta"])

    if p.hp <= 0 and state.death_cause is None:
        state.status = SessionStatus.DEAD
        state.death_cause = _EVENT_DEATH_CAUSE.get(event.get("event_type", ""), DeathCause.DEAD_EXHAUSTION)


def resolve_turn(state: GameState, action: ActionType, rng=None) -> TurnOutcome:
    """Resuelve una acción completa. No muta `state`; devuelve el estado nuevo.

    Si no se pasa `rng`, se usa el generador derivado de (seed, rng_step), lo
    que hace la partida reproducible a partir de la semilla y las acciones.

    Raises ValueError si la acción no es posible.
    """
    if rng is None:
        rng = turn_rng(state.seed, state.rng_step)

    new_state, deltas, warnings = process(state, action, rng)
    new_state.rng_step = state.rng_step + 1

    # TOGGLE_OXYGEN es libre: sin clima ni evento.
    if action == ActionType.TOGGLE_OXYGEN:
        return TurnOutcome(new_state, deltas, None, warnings)

    mods = role_modifiers(new_state.role)

    if _status(new_state) == "ALIVE":
        current = WeatherState(new_state.weather)
        next_w = next_weather(current, rng)
        reliability = compute_forecast_reliability(new_state.player.altitude, is_night_turn(new_state.turn), current)
        if mods.forecast_reliability_bonus:
            reliability = min(1.0, reliability + mods.forecast_reliability_bonus)
        new_state.weather_forecast = generate_forecast(next_w, reliability, rng)
        new_state.forecast_reliability = reliability
        new_state.weather = next_w

    event = roll_event(new_state, last_action=action.value, rng=rng)
    if event:
        _apply_event(new_state, deltas, event, mods.hp_event_mitigation)
        new_state.last_event_type = event.get("event_type")
    else:
        new_state.last_event_type = None

    if new_state.player.hp <= 0 and _status(new_state) == "ALIVE":
        new_state.status = SessionStatus.DEAD

    new_state.updated_at = datetime.now(timezone.utc)
    return TurnOutcome(new_state, deltas, event, warnings)
