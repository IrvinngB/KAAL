import random

from app import balance
from app.models.enums import WeatherState


# Alias del balance por defecto (para código existente); el motor lee balance.CURRENT.
TRANSITION_MATRIX = {
    WeatherState(w): dict(zip(WeatherState, row))
    for w, row in balance.CURRENT.weather.transitions.items()
}


_STATES = list(WeatherState)


def next_weather(current: WeatherState, rng=random) -> WeatherState:
    # Filas en el orden de WeatherState (CLEAR, CLOUDY, WIND, STORM, WHITEOUT); ver balance.toml
    probs = balance.CURRENT.weather.transitions[current]  # (str, Enum): mismo hash que el string
    return rng.choices(_STATES, weights=probs, k=1)[0]


def generate_forecast(
    real_next: WeatherState, reliability: float = 1.0, rng=random
) -> WeatherState:
    if rng.random() < reliability:
        return real_next

    others = [s for s in WeatherState if s != real_next]
    return rng.choice(others)


def build_forecast_window(queue: list[WeatherState], base_reliability: float, rng=random) -> list:
    """Pronóstico ruidoso de cada turno de la cola real. La fiabilidad cae con la distancia."""
    from app.models.game_state import ForecastSlot  # import local: evita ciclo models ↔ core

    decay = balance.CURRENT.weather.forecast.reliability_decay
    reliability = base_reliability
    window = []
    for real in queue:
        window.append(ForecastSlot(weather=generate_forecast(real, reliability, rng), reliability=reliability))
        reliability *= decay
    return window


def compute_forecast_reliability(
    altitude: float, is_night: bool, current_weather: WeatherState
) -> float:
    B = balance.CURRENT
    F = B.weather.forecast
    reliability = 1.0

    if altitude > B.altitude.death_zone:
        reliability -= F.penalty_death_zone
    elif altitude > B.altitude.high:
        reliability -= F.penalty_high

    if is_night:
        reliability -= F.penalty_night

    if current_weather in (WeatherState.STORM, WeatherState.WHITEOUT):
        reliability -= F.penalty_bad_weather

    return max(0.0, reliability)