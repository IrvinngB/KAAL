"""Paridad entre el motor Python y mors_core (Rust).

Con la misma semilla, ambos motores deben jugar exactamente la misma partida:
mismo estado final, bit a bit. Se salta si mors_core no está instalado.

    cd mors-core && maturin develop --release
    PYTHONPATH=mors-backend python -m pytest mors-backend/tests/parity -q
"""
import pytest

mors_core = pytest.importorskip("mors_core")

from bench.rust_adapter import MECHANIC_FIELDS, rust_play_turn  # noqa: E402
from bench.sim_py import (  # noqa: E402
    POLICIES, POLICY_FNS, ROLE_IDS, SplitMix64, new_game, play_game_seeded, play_turn,
)

SEEDS = range(400)


@pytest.mark.parametrize("role", ROLE_IDS)
def test_turn_by_turn_through_pydantic_adapter(role: str) -> None:
    """Cada turno vía dict/Pydantic -> Rust da el mismo GameState que Python."""
    for game_seed in range(40):
        state = new_game(role, SplitMix64(game_seed))
        while state.status.value == "ALIVE" and state.turn < 200:
            action = POLICY_FNS["balanced"](state)
            turn_seed = game_seed * 10_000 + state.turn
            py_state = play_turn(state, action, SplitMix64(turn_seed))
            rs_state, _ = rust_play_turn(state, action.value, turn_seed)
            py = py_state.model_dump(include=MECHANIC_FIELDS, mode="json")
            rs = rs_state.model_dump(include=MECHANIC_FIELDS, mode="json")
            assert rs == py, f"{role} seed={game_seed} turn={state.turn} action={action.value}"
            state = py_state


@pytest.mark.parametrize("policy", POLICIES)
@pytest.mark.parametrize("role", ROLE_IDS)
def test_same_games_as_python(role: str, policy: str) -> None:
    for seed in SEEDS:
        py = play_game_seeded(role, policy, seed)
        rs = mors_core.play_game(role, policy, seed)
        assert rs == py, f"{role}/{policy} seed={seed} diverge:\nPY {py}\nRS {rs}"


# ---------------------------------------------------------------------------
# Paridad con un balance modificado: un cambio en la config afecta igual a ambos
# ---------------------------------------------------------------------------
from app import balance  # noqa: E402

VARIANT_CHANGES = {
    "stamina": {"base_cost": 14.5},
    "actions": {
        "fall": {"base_chance": 0.09, "fixed_rope_mult": 0.3},
        "camp": {"recovery_clear": 33.0, "recovery_without_food_mult": 0.7},
        "secure_route": {"route_turns": 3},
        "advance_aggressive": {"fixed_rope_stamina_mult": 0.7},
    },
    "hypoxia": {"hp_per_turn_high": 2.2, "hp_per_turn_death_zone": 4.5, "oxygen_factor": 0.6},
    "events": {"base_chance": 0.22, "weights": {"death_zone": {"PULMONARY_EDEMA": 0.25}}},
    "weather": {
        "transitions": {"CLEAR": [0.5, 0.3, 0.1, 0.07, 0.03]},
        "forecast": {"window": 4, "reliability_decay": 0.7},
    },
    "roles": {
        "medico": {"ability_params": {"free_heal_amount": 30, "hp_event_mitigation": 0.1}},
        "sherpa": {"stamina_delta": 25, "hp_delta": -10},
        "investigador": {"ability_params": {"forecast_reliability_bonus": 0.1, "forecast_window_bonus": 3, "hypoxia_mult": 0.5}},
    },
    "start": {"food_rations": 6},
}


@pytest.mark.parametrize("policy", POLICIES)
@pytest.mark.parametrize("role", ROLE_IDS)
def test_same_games_with_modified_balance(role: str, policy: str) -> None:
    variant = balance.CURRENT.with_changes(VARIANT_CHANGES)
    as_dict = variant.to_dict()
    changed = 0
    for seed in range(150):
        default_game = play_game_seeded(role, policy, seed)
        with balance.use_balance(variant):
            py = play_game_seeded(role, policy, seed)
        rs = mors_core.play_game(role, policy, seed, balance=as_dict)
        assert rs == py, f"{role}/{policy} seed={seed} diverge con balance modificado"
        changed += py != default_game
    assert changed > 0, "la variante debería cambiar al menos algunas partidas"


def test_rust_rejects_broken_balance() -> None:
    broken = balance.CURRENT.to_dict()
    del broken["stamina"]
    with pytest.raises(ValueError, match="balance inválido"):
        mors_core.play_game("sherpa", "balanced", 1, balance=broken)
