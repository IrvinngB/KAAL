"""Presión de tiempo: hipoxia en altura y comida como reloj."""
import pytest

from app import balance
from app.core.game_engine import process
from app.models.enums import ActionType, WeatherState
from app.models.game_state import Consumables, GameState, PlayerStats

B = balance.CURRENT


def _state(altitude: float, valve: bool = False, oxygen: float = 100.0, food: int = 5, stamina: float = 50.0):
    s = GameState(
        session_id="t",
        player=PlayerStats(altitude=altitude, stamina=stamina, body_temp=37.0, willpower=100.0, entered_death_zone=altitude >= 8000),
        consumables=Consumables(oxygen_pct=oxygen, oxygen_valve_open=valve, food_rations=food, gas_canisters=3),
    )
    s.weather = WeatherState.CLEAR
    return s


class TestHypoxia:
    def test_no_hp_loss_below_high_altitude(self):
        new, _, _ = process(_state(6900.0), ActionType.REST)
        assert new.player.hp == 100.0

    def test_hp_loss_at_high_altitude(self):
        new, deltas, _ = process(_state(7300.0), ActionType.REST)
        assert new.player.hp == pytest.approx(100.0 - B.hypoxia.hp_per_turn_high)
        assert deltas.hp_delta == pytest.approx(-B.hypoxia.hp_per_turn_high)

    def test_death_zone_hurts_more(self):
        new, _, _ = process(_state(8100.0), ActionType.REST)
        assert new.player.hp == pytest.approx(100.0 - B.hypoxia.hp_per_turn_death_zone)
        assert B.hypoxia.hp_per_turn_death_zone > B.hypoxia.hp_per_turn_high

    def test_oxygen_reduces_hypoxia(self):
        new, _, _ = process(_state(7300.0, valve=True, oxygen=50.0), ActionType.REST)
        assert new.player.hp == pytest.approx(100.0 - B.hypoxia.hp_per_turn_high * B.hypoxia.oxygen_factor)

    def test_hypoxia_death_is_edema(self):
        s = _state(8100.0)
        s.player.hp = 1.0
        new, _, _ = process(s, ActionType.REST)
        assert new.status.value == "DEAD"
        assert new.death_cause in ("DEAD_EDEMA",) or new.death_cause.value == "DEAD_EDEMA"

    def test_toggle_oxygen_causes_no_hypoxia(self):
        new, _, _ = process(_state(8100.0), ActionType.TOGGLE_OXYGEN)
        assert new.player.hp == 100.0


class TestFoodAsClock:
    def test_camping_without_food_recovers_less(self):
        with_food, d1, _ = process(_state(6000.0, food=3, stamina=30.0), ActionType.CAMP)
        without, d2, _ = process(_state(6000.0, food=0, stamina=30.0), ActionType.CAMP)
        mult = B.actions.camp.recovery_without_food_mult
        assert mult < 1.0
        gain_food = with_food.player.stamina - 30.0
        gain_none = without.player.stamina - 30.0
        assert gain_none == pytest.approx(gain_food * mult)
