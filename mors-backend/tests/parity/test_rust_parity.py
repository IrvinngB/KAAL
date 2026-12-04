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
    POLICIES, POLICY_FNS, ROLE_IDS, deterministic_rng, new_game, play_game_seeded, play_turn,
)

SEEDS = range(400)


@pytest.mark.parametrize("role", ROLE_IDS)
def test_turn_by_turn_through_pydantic_adapter(role: str) -> None:
    """Cada turno vía dict/Pydantic -> Rust da el mismo GameState que Python."""
    for game_seed in range(40):
        with deterministic_rng(game_seed):
            state = new_game(role)
        while state.status.value == "ALIVE" and state.turn < 200:
            action = POLICY_FNS["balanced"](state)
            turn_seed = game_seed * 10_000 + state.turn
            with deterministic_rng(turn_seed):
                py_state = play_turn(state, action)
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
