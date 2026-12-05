"""Máximos por rol, combo cuerda fija, pronóstico de ventana e hipoxia visible."""
import pytest
from fastapi.testclient import TestClient

from app import balance
from app.core.game_engine import aggressive_fall_chance, process
from app.core.preview import action_previews
from app.core.turn import create_initial_state, resolve_turn
from app.main import api
from app.models.enums import ActionType as A, WeatherState as W
from app.services.narrative_service import generate_narrative

B = balance.CURRENT


# ---------------------------------------------------------------------------
# Bonus de rol = máximos reales
# ---------------------------------------------------------------------------
class TestRoleMaxima:
    def test_positive_bonus_raises_maximum_and_starts_full(self):
        s = create_initial_state("sherpa", seed=1)
        r = B.roles["sherpa"]
        assert s.player.max_stamina == B.start.stamina + r.stamina_delta > 100
        assert s.player.stamina == s.player.max_stamina

    def test_negative_bonus_lowers_maximum(self):
        s = create_initial_state("investigador", seed=1)
        assert s.player.max_hp == B.start.hp + B.roles["investigador"].hp_delta < 100
        assert s.player.hp == s.player.max_hp

    def test_recovery_caps_at_role_maximum(self):
        s = create_initial_state("sherpa", seed=2)
        s.player.stamina = s.player.max_stamina - 5
        new, _, _ = process(s, A.CAMP)
        assert new.player.stamina == s.player.max_stamina  # no se recorta a 100


# ---------------------------------------------------------------------------
# Combo cuerda fija
# ---------------------------------------------------------------------------
class TestFixedRopeCombo:
    def _high_state(self):
        s = create_initial_state("tecnico", seed=3)
        s.player.altitude = 7200.0
        s.weather = W.CLEAR
        return s

    def test_fixed_ropes_cut_fall_risk(self):
        without = aggressive_fall_chance(60, 100, 1, 1.0, False)
        with_ropes = aggressive_fall_chance(60, 100, 1, 1.0, True)
        assert with_ropes == pytest.approx(without * B.actions.fall.fixed_rope_mult)

    def test_fixed_ropes_make_aggressive_cheaper(self):
        s = self._high_state()
        _, d_plain, _ = process(s, A.ADVANCE_AGGRESSIVE, rng=_NoFall())
        s.route_secured = 2
        _, d_rope, _ = process(s, A.ADVANCE_AGGRESSIVE, rng=_NoFall())
        assert d_rope.stamina_delta == pytest.approx(d_plain.stamina_delta * B.actions.advance_aggressive.fixed_rope_stamina_mult)

    def test_secure_route_covers_next_aggressive_turns(self):
        s = self._high_state()
        s = resolve_turn(s, A.SECURE_ROUTE).new_state
        protected = 0
        for _ in range(B.actions.secure_route.route_turns + 1):
            protected += s.route_secured > 0
            s.weather = W.CLEAR
            s = resolve_turn(s, A.ADVANCE_AGGRESSIVE, rng=_NoFall()).new_state
        assert protected == B.actions.secure_route.route_turns - 1

    def test_preview_shows_reduced_fall_chance(self):
        s = self._high_state()
        before = action_previews(s)["ADVANCE_AGGRESSIVE"]
        s.route_secured = 2
        after = action_previews(s)["ADVANCE_AGGRESSIVE"]
        assert after.fixed_ropes and not before.fixed_ropes
        assert after.fall_chance < before.fall_chance


class _NoFall:
    def random(self):
        return 0.999999

    def uniform(self, a, b):
        return a

    def choice(self, seq):
        return seq[0]

    def choices(self, pop, weights=None, *, k=1):
        return [pop[0]] * k


# ---------------------------------------------------------------------------
# Pronóstico de ventana
# ---------------------------------------------------------------------------
class TestForecastWindow:
    def test_window_length_by_role(self):
        base = B.weather.forecast.window
        assert len(create_initial_state("clasico", seed=4).forecast_window) == base
        inv = create_initial_state("investigador", seed=4)
        assert len(inv.forecast_window) == base + int(B.roles["investigador"].ability_params["forecast_window_bonus"])

    def test_reliability_decays_with_distance(self):
        s = create_initial_state("clasico", seed=4)
        rel = [slot.reliability for slot in s.forecast_window]
        assert all(a > b for a, b in zip(rel, rel[1:]))

    def test_next_weather_comes_from_the_hidden_queue(self):
        s = create_initial_state("clasico", seed=5)
        for _ in range(10):
            expected = s.weather_queue[0]
            s = resolve_turn(s, A.REST).new_state
            assert s.weather == expected
            assert len(s.weather_queue) == B.weather.forecast.window

    def test_perfect_reliability_forecast_matches_reality(self):
        s = create_initial_state("investigador", seed=6)  # fiabilidad 1.0 en el primer turno
        assert s.forecast_window[0].reliability == 1.0
        assert s.forecast_window[0].weather == s.weather_queue[0]

    def test_queue_is_never_sent_to_client(self):
        with TestClient(api) as client:
            new = client.post("/game/new", json={"role": "investigador"}).json()
            assert "weather_queue" not in new["state"]
            assert len(new["state"]["forecast_window"]) == 5


# ---------------------------------------------------------------------------
# Hipoxia visible
# ---------------------------------------------------------------------------
class TestHypoxiaFeedback:
    def test_state_reports_hypoxia_rate(self):
        s = create_initial_state("clasico", seed=7)
        assert s.hypoxia_per_turn == 0.0
        s.player.altitude = 7300.0
        s.weather = W.CLEAR
        s = resolve_turn(s, A.REST, rng=_NoFall()).new_state
        assert s.hypoxia_per_turn == pytest.approx(B.hypoxia.hp_per_turn_high)

    def test_toggle_updates_hypoxia_rate(self):
        s = create_initial_state("clasico", seed=7)
        s.player.altitude = 7300.0
        s.weather = W.CLEAR
        s = resolve_turn(s, A.TOGGLE_OXYGEN).new_state
        assert s.hypoxia_per_turn == pytest.approx(B.hypoxia.hp_per_turn_high * B.hypoxia.oxygen_factor)

    def test_warning_when_crossing_high_altitude(self):
        s = create_initial_state("sherpa", seed=8)
        s.player.altitude = B.altitude.high - 100
        s.weather = W.CLEAR
        out = resolve_turn(s, A.ADVANCE_NORMAL, rng=_NoFall())
        assert any("el aire ya no alcanza" in w for w in out.warnings)

    def test_bad_weather_multiplier_applies(self):
        cfg = B.with_changes({"hypoxia": {"bad_weather_mult": 2.0}})
        with balance.use_balance(cfg):
            s = create_initial_state("clasico", seed=9)
            s.player.altitude = 7300.0
            s.weather = W.STORM
            new, d, _ = process(s, A.REST)
        assert d.hypoxia_delta == pytest.approx(-B.hypoxia.hp_per_turn_high * 2.0)

    def test_narrative_always_mentions_hypoxia(self):
        for _ in range(20):
            text = generate_narrative(
                action="REST", deltas={"hypoxia_delta": -4.9}, event=None, willpower=80,
                altitude=7300.0, weather="CLEAR", turn=3,
            )
            assert "4.9 HP" in text

    def test_api_returns_previews_and_roles(self):
        with TestClient(api) as client:
            roles = client.get("/game/roles").json()["roles"]
            sherpa = next(r for r in roles if r["id"] == "sherpa")
            assert sherpa["max_stamina"] > 100
            assert "caída" in sherpa["ability"]
            new = client.post("/game/new", json={"role": "medico"}).json()
            assert new["previews"]["USE_FREE_HEAL"]["available"] is True
            assert new["previews"]["ADVANCE_AGGRESSIVE"]["fall_chance"] is not None


# ---------------------------------------------------------------------------
# Investigador: aclimatación
# ---------------------------------------------------------------------------
class TestInvestigadorAcclimatization:
    def _at_altitude(self, role: str):
        s = create_initial_state(role, seed=10)
        s.player.altitude = 7300.0
        s.weather = W.CLEAR
        return s

    def test_takes_less_hypoxia_damage(self):
        mult = B.roles["investigador"].ability_params["hypoxia_mult"]
        assert mult < 1
        _, d_inv, _ = process(self._at_altitude("investigador"), A.REST)
        _, d_cla, _ = process(self._at_altitude("clasico"), A.REST)
        assert d_inv.hypoxia_delta == pytest.approx(d_cla.hypoxia_delta * mult)

    def test_hud_rate_reflects_acclimatization(self):
        s = resolve_turn(self._at_altitude("investigador"), A.REST, rng=_NoFall()).new_state
        mult = B.roles["investigador"].ability_params["hypoxia_mult"]
        assert s.hypoxia_per_turn == pytest.approx(B.hypoxia.hp_per_turn_high * mult)

    def test_ability_text_mentions_it(self):
        from app.models.roles_registry import ability_text
        assert "hipoxia" in ability_text("investigador")
