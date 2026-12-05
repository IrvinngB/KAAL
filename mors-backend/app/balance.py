"""Carga y valida `app/balance.toml`, la fuente única de los números del juego.

Uso en el motor:

    from app import balance
    B = balance.CURRENT          # leer siempre en tiempo de llamada (no al importar)
    B.stamina.base_cost

Para experimentos (laboratorio de balance, tests):

    cfg = balance.load_balance("otro.toml")          # o balance.CURRENT.with_changes({...})
    with balance.use_balance(cfg):
        ...                                          # el motor Python usa cfg
    mors_core.simulate(..., balance=cfg.to_dict())   # Rust usa el mismo cfg

Variable de entorno `MORS_BALANCE_FILE`: usa otro archivo al arrancar.
"""
from __future__ import annotations

import copy
import math
import os
import tomllib
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

from pydantic import BaseModel, ConfigDict, Field, model_validator

DEFAULT_PATH = Path(__file__).with_name("balance.toml")
WEATHER_ORDER = ("CLEAR", "CLOUDY", "WIND", "STORM", "WHITEOUT")
EVENT_TYPES = (
    "DISTANT_AVALANCHE", "HALLUCINATION", "WIND_GUST", "O2_REGULATOR_FAIL", "FROSTBITE",
    "PULMONARY_EDEMA", "TENT_COLLAPSE", "PARTNER_VISION", "EQUIPMENT_DROP", "SECOND_WIND",
)


class _Section(BaseModel):
    # extra="forbid": una clave mal escrita en el TOML es un error, no se ignora
    model_config = ConfigDict(extra="forbid", frozen=True)


class TimeCfg(_Section):
    day_length: int = Field(gt=0)
    night_starts: int = Field(ge=0)


class StartCfg(_Section):
    hp: float
    stamina: float
    body_temp: float
    willpower: float
    food_rations: int = Field(ge=0)
    gas_canisters: int = Field(ge=0)
    oxygen_tanks: int = Field(ge=0)
    rope_sections: int = Field(ge=0)
    oxygen_pct: float = Field(ge=0, le=100)


class AltitudeCfg(_Section):
    start: float
    summit: float
    death_zone: float
    high: float
    stamina_scale: float = Field(gt=0)


class StaminaCfg(_Section):
    base_cost: float
    night_multiplier: float


class OxygenCfg(_Section):
    valve_open_mod: float
    high_pct: float
    high_pct_mod: float
    low_pct: float
    low_pct_mod: float
    high_altitude_mult: float
    drain_per_turn: float
    tank_refill: float
    tank_willpower: float


class WillpowerCfg(_Section):
    penalty_tiers: list[tuple[float, float]]
    penalty_floor: float
    decay_base: float
    decay_per_km: float
    decay_night: float
    decay_per_death_zone_turn: float
    decay_oxygen_factor: float
    decay_whiteout: float
    decay_max: float
    death_zone_bonus: float


class BodyTempCfg(_Section):
    max: float
    drop_base: float
    drop_per_km: float
    drop_per_weather: float
    drop_night: float
    route_reduction_per_turn: float
    route_reduction_max: float
    drop_max: float
    hypothermia_threshold: float
    hypothermia_hp_per_degree: float


class HypoxiaCfg(_Section):
    hp_per_turn_high: float = Field(ge=0)
    hp_per_turn_death_zone: float = Field(ge=0)
    oxygen_factor: float = Field(ge=0)
    bad_weather_mult: float = Field(ge=0)


class PassiveCfg(_Section):
    exhaustion_hp: float
    collapse_hp: float


class AdvanceCfg(_Section):
    altitude_gain: float
    stamina_mult: float
    blocked_stamina: float
    blocked_willpower: float
    fixed_rope_stamina_mult: float = 1.0


class FallCfg(_Section):
    base_chance: float
    exhaustion_factor: float
    consecutive_penalty: float
    fixed_rope_mult: float = Field(ge=0)
    damage_min: float
    damage_range: float


class SecureRouteCfg(_Section):
    route_turns: int
    stamina_mult: float
    no_rope_stamina_mult: float


class CampCfg(_Section):
    recovery_default: float
    recovery_clear: float
    recovery_bad_weather: float
    recovery_night_mult: float
    willpower_with_food: float
    willpower_without_food: float
    recovery_without_food_mult: float = Field(ge=0)
    temp_base: float
    temp_gas_bonus: float
    temp_bad_weather_penalty: float
    temp_min: float
    lethal_temp: float
    lethal_hp: float
    lethal_willpower: float


class EatCfg(_Section):
    recovery_low: float
    recovery_high: float
    recovery_death_zone: float
    willpower: float


class DescendCfg(_Section):
    altitude_loss: float
    stamina_mult: float
    temp: float
    willpower: float


class RestCfg(_Section):
    stamina: float
    temp: float
    willpower: float


class ActionsCfg(_Section):
    advance_normal: AdvanceCfg
    advance_aggressive: AdvanceCfg
    fall: FallCfg
    secure_route: SecureRouteCfg
    camp: CampCfg
    eat: EatCfg
    descend: DescendCfg
    rest: RestCfg


class ForecastCfg(_Section):
    window: int = Field(ge=1, le=10)
    reliability_decay: float = Field(gt=0, le=1)
    penalty_death_zone: float
    penalty_high: float
    penalty_night: float
    penalty_bad_weather: float


class WeatherCfg(_Section):
    modifiers: dict[str, float]
    transitions: dict[str, list[float]]
    forecast: ForecastCfg

    @model_validator(mode="after")
    def _check(self) -> "WeatherCfg":
        for name, table in (("modifiers", self.modifiers), ("transitions", self.transitions)):
            if set(table) != set(WEATHER_ORDER):
                raise ValueError(f"weather.{name} debe tener exactamente {WEATHER_ORDER}")
        for w, row in self.transitions.items():
            if len(row) != 5 or any(p < 0 for p in row) or not math.isclose(sum(row), 1.0, abs_tol=1e-9):
                raise ValueError(f"weather.transitions.{w} debe tener 5 probabilidades ≥ 0 que sumen 1")
        return self


class EventEffect(_Section):
    hp_delta: float = 0
    stamina_delta: float = 0
    temp_delta: float = 0
    willpower_delta: float = 0
    oxygen_delta: float = 0
    rope_delta: int = 0


class EventWeights(_Section):
    death_zone: dict[str, float]
    normal: dict[str, float]


class EventsCfg(_Section):
    base_chance: float
    per_death_zone_turn: float
    low_willpower_threshold: float
    low_willpower_bonus: float
    max_chance: float
    second_wind_chance: float
    second_wind_min_turns: int
    frostbite_temp_threshold: float
    weights: EventWeights
    effects: dict[str, EventEffect]

    @model_validator(mode="after")
    def _check(self) -> "EventsCfg":
        if set(self.effects) != set(EVENT_TYPES):
            raise ValueError(f"events.effects debe definir exactamente {EVENT_TYPES}")
        expected_dz = {"HALLUCINATION", "PULMONARY_EDEMA", "FROSTBITE"}
        expected_normal = set(EVENT_TYPES) - {"PULMONARY_EDEMA", "SECOND_WIND"}
        if set(self.weights.death_zone) != expected_dz:
            raise ValueError(f"events.weights.death_zone debe tener {sorted(expected_dz)}")
        if set(self.weights.normal) != expected_normal:
            raise ValueError(f"events.weights.normal debe tener {sorted(expected_normal)}")
        return self


class RoleCfg(_Section):
    display_name: str
    difficulty: str
    hp_delta: int
    stamina_delta: int
    willpower_delta: int
    stamina_cost_multiplier: float
    starting_equipment: dict[str, int]
    special_ability: str
    ability_params: dict[str, float]
    description: str


class Balance(_Section):
    time: TimeCfg
    start: StartCfg
    altitude: AltitudeCfg
    stamina: StaminaCfg
    oxygen: OxygenCfg
    willpower: WillpowerCfg
    body_temp: BodyTempCfg
    hypoxia: HypoxiaCfg
    passive: PassiveCfg
    actions: ActionsCfg
    weather: WeatherCfg
    events: EventsCfg
    roles: dict[str, RoleCfg]

    def to_dict(self) -> dict[str, Any]:
        """Dict plano (para mors_core o para guardar una variante)."""
        return self.model_dump(mode="python")

    def with_changes(self, changes: dict[str, Any]) -> "Balance":
        """Copia con cambios anidados, p. ej. {"events": {"weights": {"death_zone": {"PULMONARY_EDEMA": 0.3}}}}."""
        data = copy.deepcopy(self.to_dict())
        _deep_merge(data, changes)
        return Balance.model_validate(data)


def _deep_merge(base: dict, changes: dict) -> None:
    for key, value in changes.items():
        if isinstance(value, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], value)
        else:
            base[key] = value


def load_balance(path: str | os.PathLike | None = None) -> Balance:
    path = Path(path or os.environ.get("MORS_BALANCE_FILE") or DEFAULT_PATH)
    with path.open("rb") as f:
        return Balance.model_validate(tomllib.load(f))


# Configuración activa. El motor la lee en cada llamada, así que use_balance() funciona.
CURRENT: Balance = load_balance()


@contextmanager
def use_balance(cfg: Balance) -> Iterator[Balance]:
    """Usa `cfg` temporalmente en el motor Python (no es thread-safe; pensado para tests y laboratorio)."""
    global CURRENT
    previous, CURRENT = CURRENT, cfg
    try:
        yield cfg
    finally:
        CURRENT = previous
