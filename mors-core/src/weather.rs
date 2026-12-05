//! Port de `app/core/markov_weather.py`. Probabilidades en `Balance`.

use crate::balance::Balance;
use crate::model::ForecastSlot;
use crate::model::WeatherState::{self, *};
use crate::rng::SplitMix64;

pub fn next_weather(current: WeatherState, rng: &mut SplitMix64, cfg: &Balance) -> WeatherState {
    WeatherState::ALL[rng.choices_idx(&cfg.weather_transitions[current as usize])]
}

pub fn generate_forecast(real_next: WeatherState, reliability: f64, rng: &mut SplitMix64) -> WeatherState {
    if rng.random() < reliability {
        return real_next;
    }
    let mut others = [Clear; 4];
    let mut n = 0;
    for w in WeatherState::ALL {
        if w != real_next {
            others[n] = w;
            n += 1;
        }
    }
    others[rng.choice_idx(4)]
}

/// Pronóstico ruidoso de cada turno de la cola real (la fiabilidad cae con la distancia).
pub fn build_forecast_window(
    queue: &[WeatherState],
    base_reliability: f64,
    rng: &mut SplitMix64,
    cfg: &Balance,
    out: &mut Vec<ForecastSlot>,
) {
    out.clear();
    let mut reliability = base_reliability;
    for &real in queue {
        out.push(ForecastSlot { weather: generate_forecast(real, reliability, rng), reliability });
        reliability *= cfg.forecast.reliability_decay;
    }
}

pub fn compute_forecast_reliability(altitude: f64, is_night: bool, current: WeatherState, cfg: &Balance) -> f64 {
    let f = &cfg.forecast;
    let mut r = 1.0;
    if altitude > cfg.altitude.death_zone {
        r -= f.penalty_death_zone;
    } else if altitude > cfg.altitude.high {
        r -= f.penalty_high;
    }
    if is_night {
        r -= f.penalty_night;
    }
    if current.is_bad() {
        r -= f.penalty_bad_weather;
    }
    f64::max(0.0, r)
}
