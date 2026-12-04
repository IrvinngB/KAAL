"""Simulador de partidas completas usando el motor Python real de MORS/KAAL.

Replica `GameService.new_game` + `GameService.process_turn` sin repositorio ni
narrativa (que no afectan la mecánica), y juega con bots deterministas.

Sirve para dos cosas:
  1. Línea base del benchmark (Python puro).
  2. Referencia de paridad: con `deterministic_rng(seed)` el motor Python usa el
     mismo PRNG (SplitMix64) que el port en Rust, así que ambos deben producir
     exactamente las mismas partidas.
"""
from __future__ import annotations

import bisect
import itertools
import random
from contextlib import contextmanager

from app.core import game_engine_process, next_weather, generate_forecast, compute_forecast_reliability
from app.models.enums import ActionType, SessionStatus, WeatherState
from app.models.game_state import GameState
from app.models.roles import RoleSpecialAbility
from app.models.roles_registry import ROLES
from app.services.event_service import roll_event

MASK64 = (1 << 64) - 1
MAX_TURNS = 200
ROLE_IDS = ["sherpa", "clasico", "investigador", "tecnico", "medico"]
POLICIES = ["balanced", "rush"]


# ---------------------------------------------------------------------------
# PRNG compartido con Rust
# ---------------------------------------------------------------------------
class SplitMix64:
    def __init__(self, seed: int) -> None:
        self.state = seed & MASK64

    def next_u64(self) -> int:
        self.state = (self.state + 0x9E3779B97F4A7C15) & MASK64
        z = self.state
        z = ((z ^ (z >> 30)) * 0xBF58476D1CE4E5B9) & MASK64
        z = ((z ^ (z >> 27)) * 0x94D049BB133111EB) & MASK64
        return z ^ (z >> 31)

    def random(self) -> float:
        return (self.next_u64() >> 11) * (1.0 / (1 << 53))

    def uniform(self, a: float, b: float) -> float:
        return a + (b - a) * self.random()

    def choice(self, seq):
        return seq[int(self.random() * len(seq))]

    def choices(self, population, weights=None, *, cum_weights=None, k=1):
        # Misma lógica que random.choices de CPython (acumulado + bisect)
        if cum_weights is None:
            cum_weights = list(itertools.accumulate(weights))
        total = cum_weights[-1] + 0.0
        hi = len(population) - 1
        return [population[bisect.bisect(cum_weights, self.random() * total, 0, hi)] for _ in range(k)]


@contextmanager
def deterministic_rng(seed: int):
    """Reemplaza temporalmente las funciones del módulo `random` por SplitMix64."""
    rng = SplitMix64(seed)
    saved = {name: getattr(random, name) for name in ("random", "uniform", "choice", "choices")}
    random.random = rng.random
    random.uniform = rng.uniform
    random.choice = rng.choice
    random.choices = rng.choices
    try:
        yield rng
    finally:
        for name, fn in saved.items():
            setattr(random, name, fn)


# ---------------------------------------------------------------------------
# Réplica de GameService sin I/O ni narrativa
# ---------------------------------------------------------------------------
def _forecast_bonus(role_id: str) -> float:
    if role_id in ROLES and ROLES[role_id].special_ability == RoleSpecialAbility.INVESTIGATOR_FORECAST:
        return ROLES[role_id].ability_params.get("forecast_reliability_bonus", 0.0)
    return 0.0


def new_game(role_id: str) -> GameState:
    state = GameState(session_id="sim", role=role_id)
    if role_id in ROLES:
        r = ROLES[role_id]
        state.player.hp = max(0.0, min(100.0, state.player.hp + r.hp_delta))
        state.player.stamina = max(0.0, min(100.0, state.player.stamina + r.stamina_delta))
        state.player.willpower = max(0.0, min(100.0, state.player.willpower + r.willpower_delta))
        for key, delta in r.starting_equipment.items():
            current = getattr(state.consumables, key)
            if isinstance(current, float):
                setattr(state.consumables, key, min(100.0, current + delta))
            else:
                setattr(state.consumables, key, current + delta)
    reliability = min(1.0, 1.0 + _forecast_bonus(role_id))
    state.weather = WeatherState.CLEAR
    state.weather_forecast = generate_forecast(WeatherState.CLEAR, reliability)
    state.forecast_reliability = reliability
    return state


def _hp_mitigation(state: GameState) -> float:
    if state.role in ROLES and ROLES[state.role].special_ability == RoleSpecialAbility.MEDICO_FREE_HEAL:
        return ROLES[state.role].ability_params.get("hp_event_mitigation", 0.0)
    return 0.0


def play_turn(state: GameState, action: ActionType) -> GameState:
    """Mismo flujo mecánico que GameService.process_turn."""
    new_state, deltas, _ = game_engine_process(state, action)

    if new_state.status.value == "ALIVE":
        next_w = next_weather(WeatherState(new_state.weather))
        reliability = compute_forecast_reliability(
            new_state.player.altitude, new_state.turn % 24 >= 12, WeatherState(new_state.weather)
        )
        bonus = _forecast_bonus(new_state.role)
        if bonus:
            reliability = min(1.0, reliability + bonus)
        new_state.weather_forecast = generate_forecast(next_w, reliability)
        new_state.forecast_reliability = reliability
        new_state.weather = next_w

    event = roll_event(new_state, last_action=action.value)
    if event:
        mitigation = _hp_mitigation(new_state)
        if event.get("hp_delta", 0) and mitigation > 0:
            event["hp_delta"] = event["hp_delta"] * (1 - mitigation)
        p, c = new_state.player, new_state.consumables
        if event.get("hp_delta"):
            p.hp = max(0.0, min(100.0, p.hp + event["hp_delta"]))
        if event.get("stamina_delta"):
            p.stamina = max(0.0, min(100.0, p.stamina + event["stamina_delta"]))
        if event.get("temp_delta"):
            p.body_temp = max(0.0, min(38.0, p.body_temp + event["temp_delta"]))
        if event.get("willpower_delta"):
            p.willpower = max(0.0, min(100.0, p.willpower + event["willpower_delta"]))
        if event.get("oxygen_delta"):
            c.oxygen_pct = max(0.0, min(100.0, c.oxygen_pct + event["oxygen_delta"]))
        if event.get("rope_delta"):
            c.rope_sections = max(0, c.rope_sections + event["rope_delta"])
        if p.hp <= 0 and new_state.death_cause is None:
            new_state.status = SessionStatus.DEAD
            et = event.get("event_type", "")
            if et == "PULMONARY_EDEMA":
                new_state.death_cause = "DEAD_EDEMA"
            elif et in ("TENT_COLLAPSE", "WIND_GUST"):
                new_state.death_cause = "DEAD_STORM"
            else:
                new_state.death_cause = "DEAD_EXHAUSTION"
        new_state.last_event_type = event.get("event_type")
    else:
        new_state.last_event_type = None

    if new_state.player.hp <= 0 and new_state.status.value == "ALIVE":
        new_state.status = SessionStatus.DEAD
    return new_state


# ---------------------------------------------------------------------------
# Bots deterministas (idénticos en Rust)
# ---------------------------------------------------------------------------
A = ActionType
W = WeatherState
BAD_WEATHER = (W.STORM, W.WHITEOUT)


def policy_balanced(s: GameState) -> ActionType:
    p, c, w = s.player, s.consumables, WeatherState(s.weather)
    if s.role == "medico" and not s.free_heal_used and p.hp < 60:
        return A.USE_FREE_HEAL
    if p.altitude >= 7000:
        if c.oxygen_pct <= 0 and c.oxygen_tanks > 0:
            return A.USE_OXYGEN
        if c.oxygen_pct > 0 and not c.oxygen_valve_open:
            return A.TOGGLE_OXYGEN
    if p.body_temp < 35.5 and c.gas_canisters > 0:
        return A.CAMP
    if p.stamina < 35:
        if w in BAD_WEATHER and c.gas_canisters == 0:
            return A.EAT if c.food_rations > 0 else A.REST
        return A.CAMP
    if w == W.WHITEOUT and c.rope_sections == 0:
        return A.REST
    if w == W.STORM and p.altitude < 8000:
        return A.CAMP if c.gas_canisters > 0 else A.REST
    if p.altitude >= 7500 and s.route_secured == 0 and c.rope_sections > 1:
        return A.SECURE_ROUTE
    if w == W.CLEAR and p.stamina > 70 and p.consecutive_aggressive_actions < 2:
        return A.ADVANCE_AGGRESSIVE
    return A.ADVANCE_NORMAL


def policy_rush(s: GameState) -> ActionType:
    p, c, w = s.player, s.consumables, WeatherState(s.weather)
    if p.altitude >= 7000:
        if c.oxygen_pct <= 0 and c.oxygen_tanks > 0:
            return A.USE_OXYGEN
        if c.oxygen_pct > 0 and not c.oxygen_valve_open:
            return A.TOGGLE_OXYGEN
    if p.stamina < 20:
        return A.REST if (w in BAD_WEATHER and c.gas_canisters == 0) else A.CAMP
    if w == W.WHITEOUT and c.rope_sections == 0:
        return A.REST
    return A.ADVANCE_AGGRESSIVE


POLICY_FNS = {"balanced": policy_balanced, "rush": policy_rush}


def play_game(role_id: str, policy: str) -> dict:
    choose = POLICY_FNS[policy]
    state = new_game(role_id)
    steps = 0
    while state.status.value == "ALIVE" and state.turn < MAX_TURNS and steps < MAX_TURNS * 3:
        state = play_turn(state, choose(state))
        steps += 1
    status = state.status.value
    if status == "ALIVE":
        status = "ABANDONED"
    dc = state.death_cause
    return {
        "status": status,
        "death_cause": (dc.value if hasattr(dc, "value") else dc) or "",
        "turns": state.turn,
        "max_altitude": state.player.max_altitude_reached,
        "hp": state.player.hp,
        "stamina": state.player.stamina,
        "body_temp": state.player.body_temp,
        "willpower": state.player.willpower,
        "altitude": state.player.altitude,
        "food": state.consumables.food_rations,
        "gas": state.consumables.gas_canisters,
        "oxygen_tanks": state.consumables.oxygen_tanks,
        "oxygen_pct": state.consumables.oxygen_pct,
        "rope": state.consumables.rope_sections,
    }


def play_game_seeded(role_id: str, policy: str, seed: int) -> dict:
    with deterministic_rng(seed):
        return play_game(role_id, policy)
