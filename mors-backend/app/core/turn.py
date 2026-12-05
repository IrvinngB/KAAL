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
import math

from app.core.game_engine import hypoxia_rate, is_night_turn, process, role_modifiers
from app.core.markov_weather import build_forecast_window, compute_forecast_reliability, next_weather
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
    p.body_temp = st.body_temp
    p.altitude = p.max_altitude_reached = B.altitude.start
    c.food_rations, c.gas_canisters = st.food_rations, st.gas_canisters
    c.oxygen_tanks, c.rope_sections, c.oxygen_pct = st.oxygen_tanks, st.rope_sections, st.oxygen_pct

    # El bonus del rol mueve el MÁXIMO de cada stat (antes se recortaba a 100 y
    # los bonus positivos no hacían nada). La partida arranca con todo lleno.
    role_def = B.roles.get(role_id) if role_id else None
    p.max_hp = st.hp + (role_def.hp_delta if role_def else 0)
    p.max_stamina = st.stamina + (role_def.stamina_delta if role_def else 0)
    p.max_willpower = st.willpower + (role_def.willpower_delta if role_def else 0)
    p.hp, p.stamina, p.willpower = p.max_hp, p.max_stamina, p.max_willpower

    if role_def is not None:
        for item_key, item_delta in role_def.starting_equipment.items():
            if hasattr(state.consumables, item_key):
                current = getattr(state.consumables, item_key)
                if isinstance(current, float):
                    setattr(state.consumables, item_key, min(100.0, current + item_delta))
                else:
                    setattr(state.consumables, item_key, current + item_delta)

    mods = role_modifiers(role_id)
    reliability = min(1.0, 1.0 + mods.forecast_reliability_bonus)
    state.weather = WeatherState.CLEAR
    queue: list[WeatherState] = []
    w = WeatherState.CLEAR
    for _ in range(_window_len(mods)):
        w = next_weather(w, rng)
        queue.append(w)
    _set_forecast(state, queue, reliability, rng)
    state.hypoxia_per_turn = _current_hypoxia(state)
    return state


def _window_len(mods) -> int:
    return balance.CURRENT.weather.forecast.window + mods.forecast_window_bonus


def _set_forecast(state: GameState, queue: list[WeatherState], reliability: float, rng) -> None:
    state.weather_queue = queue
    state.forecast_window = build_forecast_window(queue, reliability, rng)
    state.weather_forecast = state.forecast_window[0].weather
    state.forecast_reliability = reliability


def _current_hypoxia(state: GameState) -> float:
    c = state.consumables
    return hypoxia_rate(
        state.player.altitude,
        c.oxygen_valve_open and c.oxygen_pct > 0,
        WeatherState(state.weather),
        role_modifiers(state.role).hypoxia_mult,
    )


def _hypoxia_warnings(before: GameState, after: GameState) -> list[str]:
    """Avisos para que el jugador entienda que esperar en altura lo mata."""
    B = balance.CURRENT
    H = B.hypoxia
    out: list[str] = []
    if _status(after) != "ALIVE":
        return out
    if not before.player.entered_high_altitude and after.player.entered_high_altitude:
        out.append(
            f"Superaste los {B.altitude.high:.0f} m: el aire ya no alcanza. Cada turno aquí te cuesta "
            f"{H.hp_per_turn_high:g} HP ({H.hp_per_turn_high * H.oxygen_factor:g} respirando oxígeno). No te detengas."
        )
    if not before.player.entered_death_zone and after.player.entered_death_zone:
        out.append(
            f"Zona de la muerte: la hipoxia sube a {H.hp_per_turn_death_zone:g} HP por turno "
            f"({H.hp_per_turn_death_zone * H.oxygen_factor:g} con oxígeno). Cada turno cuenta."
        )
    rate = after.hypoxia_per_turn
    if rate > 0:
        turns_left = math.ceil(after.player.hp / rate)
        if turns_left <= 6:
            out.append(f"Hipoxia: al ritmo actual te quedan unos {turns_left} turnos de vida.")
    return out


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
        p.hp = max(0.0, min(p.max_hp, p.hp + event["hp_delta"]))
    if event.get("stamina_delta"):
        p.stamina = max(0.0, min(p.max_stamina, p.stamina + event["stamina_delta"]))
    if event.get("temp_delta"):
        p.body_temp = max(0.0, min(balance.CURRENT.body_temp.max, p.body_temp + event["temp_delta"]))
    if event.get("willpower_delta"):
        p.willpower = max(0.0, min(p.max_willpower, p.willpower + event["willpower_delta"]))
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

    # TOGGLE_OXYGEN es libre: sin clima ni evento (pero cambia la hipoxia).
    if action == ActionType.TOGGLE_OXYGEN:
        new_state.hypoxia_per_turn = _current_hypoxia(new_state)
        return TurnOutcome(new_state, deltas, None, warnings)

    mods = role_modifiers(new_state.role)

    if _status(new_state) == "ALIVE":
        current = WeatherState(new_state.weather)
        # La cola tiene el clima REAL de los próximos turnos; avanza uno y se extiende.
        queue = list(new_state.weather_queue) or [next_weather(current, rng)]
        next_w = queue.pop(0)
        last = queue[-1] if queue else next_w
        while len(queue) < _window_len(mods):
            last = next_weather(last, rng)
            queue.append(last)
        reliability = compute_forecast_reliability(new_state.player.altitude, is_night_turn(new_state.turn), current)
        if mods.forecast_reliability_bonus:
            reliability = min(1.0, reliability + mods.forecast_reliability_bonus)
        new_state.weather = next_w
        _set_forecast(new_state, queue, reliability, rng)

    event = roll_event(new_state, last_action=action.value, rng=rng)
    if event:
        _apply_event(new_state, deltas, event, mods.hp_event_mitigation)
        new_state.last_event_type = event.get("event_type")
    else:
        new_state.last_event_type = None

    if new_state.player.hp <= 0 and _status(new_state) == "ALIVE":
        new_state.status = SessionStatus.DEAD

    new_state.hypoxia_per_turn = _current_hypoxia(new_state)
    warnings = warnings + _hypoxia_warnings(state, new_state)

    new_state.updated_at = datetime.now(timezone.utc)
    return TurnOutcome(new_state, deltas, event, warnings)
