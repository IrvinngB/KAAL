"""Turno completo (app.core.turn): reglas corregidas y reproducibilidad."""
import pytest

from app.core.turn import create_initial_state, resolve_turn
from app.models.enums import ActionType, DeathCause, SessionStatus, WeatherState

A = ActionType


class ExplodingRng:
    """Falla si alguien consume azar."""

    def __getattr__(self, name):
        raise AssertionError(f"no debería usarse azar (se llamó rng.{name})")


def _status(state) -> str:
    return state.status.value if hasattr(state.status, "value") else state.status


# ---------------------------------------------------------------------------
# TOGGLE_OXYGEN es una acción libre
# ---------------------------------------------------------------------------
class TestToggleOxygenIsFree:
    def test_does_not_touch_weather_events_or_clock(self):
        state = create_initial_state("sherpa", seed=1)
        state.player.altitude = 8200.0
        state.player.turns_above_8000 = 3
        state.weather = WeatherState.STORM
        state.last_event_type = "HALLUCINATION"

        out = resolve_turn(state, A.TOGGLE_OXYGEN, rng=ExplodingRng())
        s = out.new_state

        assert s.consumables.oxygen_valve_open is True
        assert s.turn == state.turn
        assert s.player.turns_above_8000 == 3, "no debe contar como turno en la zona de la muerte"
        assert s.weather == WeatherState.STORM
        assert out.event is None
        assert s.last_event_type == "HALLUCINATION"

    def test_spamming_toggle_cannot_reroll_weather(self):
        state = create_initial_state("sherpa", seed=2)
        state.weather = WeatherState.WHITEOUT
        for _ in range(20):
            state = resolve_turn(state, A.TOGGLE_OXYGEN).new_state
        assert state.weather == WeatherState.WHITEOUT


# ---------------------------------------------------------------------------
# death_cause solo existe si el jugador murió
# ---------------------------------------------------------------------------
class TestDeathCauseInvariant:
    def _storm_camp_without_gas(self, hp: float):
        state = create_initial_state("clasico", seed=3)
        state.weather = WeatherState.STORM
        state.consumables.gas_canisters = 0
        state.player.hp = hp
        return state

    def test_surviving_a_storm_camp_leaves_no_death_cause(self):
        out = resolve_turn(self._storm_camp_without_gas(hp=100.0), A.CAMP)
        assert _status(out.new_state) == "ALIVE"
        assert out.new_state.player.hp < 100.0
        assert out.new_state.death_cause is None

    def test_dying_in_a_storm_camp_is_dead_storm(self):
        out = resolve_turn(self._storm_camp_without_gas(hp=20.0), A.CAMP)
        assert _status(out.new_state) == "DEAD"
        assert out.new_state.death_cause in (DeathCause.DEAD_STORM, "DEAD_STORM")

    @pytest.mark.parametrize("seed", range(30))
    def test_alive_states_never_carry_a_death_cause(self, seed):
        state = create_initial_state("investigador", seed=seed)
        actions = [A.ADVANCE_AGGRESSIVE, A.CAMP, A.ADVANCE_NORMAL, A.REST]
        i = 0
        while _status(state) == "ALIVE" and state.turn < 120:
            try:
                state = resolve_turn(state, actions[i % len(actions)]).new_state
            except ValueError:
                state = resolve_turn(state, A.REST).new_state
            i += 1
            if _status(state) == "ALIVE":
                assert state.death_cause is None


# ---------------------------------------------------------------------------
# Reproducibilidad con semilla
# ---------------------------------------------------------------------------
SCRIPT = [A.ADVANCE_NORMAL, A.ADVANCE_AGGRESSIVE, A.CAMP, A.TOGGLE_OXYGEN, A.ADVANCE_AGGRESSIVE,
          A.EAT, A.ADVANCE_NORMAL, A.REST, A.ADVANCE_AGGRESSIVE, A.CAMP] * 4

MECHANICS = {"status", "turn", "player", "consumables", "weather", "weather_forecast",
             "forecast_reliability", "route_secured", "death_cause", "last_event_type", "rng_step"}


def _replay(role: str, seed: int) -> list[dict]:
    state = create_initial_state(role, session_id="x", seed=seed)
    trace = [state.model_dump(include=MECHANICS, mode="json")]
    for action in SCRIPT:
        if _status(state) != "ALIVE":
            break
        try:
            state = resolve_turn(state, action).new_state
        except ValueError:
            state = resolve_turn(state, A.REST).new_state
        trace.append(state.model_dump(include=MECHANICS, mode="json"))
    return trace


class TestDeterminism:
    @pytest.mark.parametrize("role", ["sherpa", "clasico", "medico"])
    def test_same_seed_same_game(self, role):
        assert _replay(role, 1234) == _replay(role, 1234)

    def test_different_seed_different_game(self):
        assert _replay("clasico", 1) != _replay("clasico", 2)

    def test_resolve_turn_does_not_mutate_input(self):
        state = create_initial_state("tecnico", seed=9)
        before = state.model_dump(mode="json")
        resolve_turn(state, A.ADVANCE_AGGRESSIVE)
        assert state.model_dump(mode="json") == before

    def test_rng_step_advances_every_action(self):
        state = create_initial_state("sherpa", seed=5)
        s1 = resolve_turn(state, A.REST).new_state
        s2 = resolve_turn(s1, A.TOGGLE_OXYGEN).new_state
        assert (s1.rng_step, s2.rng_step) == (1, 2)

    def test_seed_is_not_serialized(self):
        state = create_initial_state("sherpa", seed=42)
        assert state.seed == 42
        assert "seed" not in state.model_dump()
        assert "seed" not in state.model_dump_json()


class TestApiSeed:
    def test_same_seed_via_api_gives_same_game(self):
        from fastapi.testclient import TestClient
        from app.main import api

        def play(seed):
            with TestClient(api) as client:
                new = client.post("/game/new", json={"role": "sherpa", "seed": seed}).json()
                assert "seed" not in new["state"]
                sid, states = new["session_id"], []
                for action in ["ADVANCE_NORMAL", "CAMP", "ADVANCE_AGGRESSIVE", "REST", "ADVANCE_NORMAL"]:
                    res = client.post("/game/turn", json={"session_id": sid, "action": action}).json()
                    st = res["new_state"]
                    states.append({k: st[k] for k in ("turn", "player", "consumables", "weather", "status")})
                    if res["is_terminal"]:
                        break
                return states

        assert play(777) == play(777)

    def test_rejects_invalid_seed(self):
        from fastapi.testclient import TestClient
        from app.main import api

        with TestClient(api) as client:
            assert client.post("/game/new", json={"seed": -1}).status_code == 422
