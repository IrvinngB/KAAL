"""app/balance.toml: carga, validación y efecto sobre el motor."""
import math
import tomllib
from pathlib import Path

import pytest
from pydantic import ValidationError

from app import balance
from app.core.game_engine import _stamina_cost
from app.core.turn import create_initial_state
from app.models.enums import WeatherState
from app.models.roles_registry import ROLES


def test_default_file_loads_and_is_frozen():
    cfg = balance.load_balance(balance.DEFAULT_PATH)
    assert cfg.altitude.summit == 8611.0
    with pytest.raises(ValidationError):
        cfg.stamina.base_cost = 99  # frozen


def test_typo_in_key_is_rejected():
    with pytest.raises(ValidationError):
        balance.CURRENT.with_changes({"stamina": {"base_cots": 10.0}})


def test_transition_rows_must_sum_to_one():
    with pytest.raises(ValidationError, match="sumen 1"):
        balance.CURRENT.with_changes({"weather": {"transitions": {"CLEAR": [0.5, 0.5, 0.5, 0.0, 0.0]}}})


def test_every_event_needs_effects():
    data = balance.CURRENT.to_dict()
    del data["events"]["effects"]["FROSTBITE"]
    with pytest.raises(ValidationError):
        balance.Balance.model_validate(data)


def test_transition_rows_sum_to_one_in_shipped_file():
    raw = tomllib.loads(Path(balance.DEFAULT_PATH).read_text(encoding="utf-8"))
    for row in raw["weather"]["transitions"].values():
        assert math.isclose(sum(row), 1.0)


def test_use_balance_changes_engine_and_restores():
    base = _stamina_cost(6000.0, WeatherState.CLEAR, 100.0, 100.0)
    doubled = balance.CURRENT.with_changes({"stamina": {"base_cost": balance.CURRENT.stamina.base_cost * 2}})
    with balance.use_balance(doubled):
        assert _stamina_cost(6000.0, WeatherState.CLEAR, 100.0, 100.0) == pytest.approx(base * 2)
    assert _stamina_cost(6000.0, WeatherState.CLEAR, 100.0, 100.0) == base


def test_start_and_roles_come_from_balance():
    variant = balance.CURRENT.with_changes({"start": {"food_rations": 3}, "roles": {"sherpa": {"hp_delta": -20}}})
    with balance.use_balance(variant):
        s = create_initial_state("sherpa", seed=1)
    assert s.consumables.food_rations == 3 + 2  # inicio + equipo del Sherpa
    assert s.player.hp == 80.0


def test_role_catalog_matches_balance():
    assert list(ROLES) == list(balance.CURRENT.roles)
    assert ROLES["medico"].display_name == balance.CURRENT.roles["medico"].display_name


def test_env_var_selects_another_file(tmp_path, monkeypatch):
    text = Path(balance.DEFAULT_PATH).read_text(encoding="utf-8").replace("base_cost = 12.0", "base_cost = 13.0")
    path = tmp_path / "alt.toml"
    path.write_text(text, encoding="utf-8")
    monkeypatch.setenv("MORS_BALANCE_FILE", str(path))
    assert balance.load_balance().stamina.base_cost == 13.0
