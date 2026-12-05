from datetime import datetime, timezone
from typing import Optional

from pydantic import BaseModel, Field

import secrets

from app import balance as _balance

from .enums import ActionType, DeathCause, EventType, SessionStatus, WeatherState


_START = _balance.CURRENT.start
_START_ALT = _balance.CURRENT.altitude.start


class PlayerStats(BaseModel):
    hp: float = Field(default=_START.hp, ge=0.0)
    stamina: float = Field(default=_START.stamina, ge=0.0)
    body_temp: float = Field(default=_START.body_temp, ge=0.0)
    willpower: float = Field(default=_START.willpower, ge=0.0)
    altitude: float = Field(default=_START_ALT, ge=0.0)
    max_altitude_reached: float = Field(default=_START_ALT, ge=0.0)
    turns_above_8000: int = Field(default=0, ge=0)
    entered_death_zone: bool = Field(default=False)
    consecutive_aggressive_actions: int = Field(default=0, ge=0)
    # Máximos por jugador: base del balance + bonus del rol (ver create_initial_state)
    max_hp: float = Field(default=_START.hp, gt=0.0)
    max_stamina: float = Field(default=_START.stamina, gt=0.0)
    max_willpower: float = Field(default=_START.willpower, gt=0.0)
    entered_high_altitude: bool = Field(default=False)


class Consumables(BaseModel):
    food_rations: int = Field(default=_START.food_rations, ge=0)
    gas_canisters: int = Field(default=_START.gas_canisters, ge=0)
    oxygen_tanks: int = Field(default=_START.oxygen_tanks, ge=0)
    rope_sections: int = Field(default=_START.rope_sections, ge=0)
    oxygen_pct: float = Field(default=_START.oxygen_pct, ge=0.0, le=100.0)
    oxygen_valve_open: bool = Field(default=False)


class ForecastSlot(BaseModel):
    weather: WeatherState
    reliability: float = Field(ge=0.0, le=1.0)


class RandomEvent(BaseModel):
    event_type: EventType
    narrative: str


class GameState(BaseModel):
    session_id: str
    status: SessionStatus = SessionStatus.ALIVE
    turn: int = 0
    player: PlayerStats = Field(default_factory=PlayerStats)
    consumables: Consumables = Field(default_factory=Consumables)
    weather: WeatherState = WeatherState.CLEAR
    weather_forecast: WeatherState = WeatherState.CLEAR
    forecast_reliability: float = Field(default=1.0, ge=0.0, le=1.0)
    route_secured: int = 0
    death_cause: Optional[DeathCause] = None
    narrative_log: list[str] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    turns_without_stamina_recovery: int = 0
    role: str = Field(default="")
    free_heal_used: bool = Field(default=False)
    last_action: Optional[ActionType] = None
    last_event_type: Optional[str] = None
    # Pronóstico de los próximos turnos (lo que ve el jugador; puede mentir)
    forecast_window: list[ForecastSlot] = Field(default_factory=list)
    # Clima real de los próximos turnos. Oculto: nunca se serializa al cliente.
    weather_queue: list[WeatherState] = Field(default_factory=list, exclude=True)
    # HP que se perderá por hipoxia el próximo turno en las condiciones actuales
    hypoxia_per_turn: float = 0.0
    # Semilla de la partida. Se excluye de la serialización para que el cliente
    # no pueda predecir eventos (el repo es público y el motor es determinista).
    # Ojo: si algún día se persiste con model_dump(), incluirla explícitamente.
    seed: int = Field(default_factory=lambda: secrets.randbits(63), exclude=True)
    # Número de acciones resueltas; junto con `seed` define el azar de cada turno.
    rng_step: int = 0

    model_config = {"use_enum_values": True}


class TurnDeltas(BaseModel):
    hp_delta: float = 0.0
    stamina_delta: float = 0.0
    temp_delta: float = 0.0
    willpower_delta: float = 0.0
    altitude_delta: float = 0.0
    oxygen_delta: float = 0.0
    route_secured_delta: int = 0
    hypoxia_delta: float = 0.0     # parte de hp_delta causada por hipoxia (≤ 0)


class TurnResult(BaseModel):
    new_state: GameState
    deltas: TurnDeltas
    event: Optional[RandomEvent] = None
    narrative: str = ""
    epitaph: Optional[str] = None
    is_terminal: bool = False
    warnings: list[str] = Field(default_factory=list)