"""Simulador de partidas completas sobre el motor Python real de MORS/KAAL.

Usa directamente `app.core.turn` (create_initial_state + resolve_turn): el
mismo código que corre en la API, sin réplicas. El azar se inyecta:

  - `play_game(role, policy)`: con un `random.Random` (línea base del benchmark).
  - `play_game_seeded(role, policy, seed)`: con SplitMix64, el mismo PRNG que
    usa mors-core en Rust, así ambos motores deben jugar la misma partida.
"""
from __future__ import annotations

import bisect
import itertools
import random

from app.core.turn import create_initial_state, resolve_turn
from app.models.enums import ActionType, WeatherState
from app.models.game_state import GameState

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


def new_game(role_id: str, rng=None) -> GameState:
    return create_initial_state(role_id, session_id="sim", rng=rng or random.Random())


def play_turn(state: GameState, action: ActionType, rng=None) -> GameState:
    return resolve_turn(state, action, rng or random.Random()).new_state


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


def play_game(role_id: str, policy: str, rng=None) -> dict:
    """Partida completa con un único generador (por defecto, random.Random)."""
    rng = rng or random.Random()
    choose = POLICY_FNS[policy]
    state = new_game(role_id, rng)
    steps = 0
    while state.status.value == "ALIVE" and state.turn < MAX_TURNS and steps < MAX_TURNS * 3:
        state = play_turn(state, choose(state), rng)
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
    """Partida con SplitMix64: debe coincidir con mors_core.play_game(role, policy, seed)."""
    return play_game(role_id, policy, SplitMix64(seed))
