//! Port de `app/core/markov_weather.py`.

use crate::model::WeatherState::{self, *};
use crate::rng::SplitMix64;

/// Filas en el mismo orden que el dict de Python: CLEAR, CLOUDY, WIND, STORM, WHITEOUT.
const TRANSITIONS: [[f64; 5]; 5] = [
    [0.60, 0.25, 0.10, 0.04, 0.01],
    [0.20, 0.50, 0.20, 0.08, 0.02],
    [0.10, 0.25, 0.40, 0.20, 0.05],
    [0.05, 0.15, 0.35, 0.35, 0.10],
    [0.02, 0.08, 0.20, 0.40, 0.30],
];

#[inline]
fn idx(w: WeatherState) -> usize {
    match w {
        Clear => 0,
        Cloudy => 1,
        Wind => 2,
        Storm => 3,
        Whiteout => 4,
    }
}

pub fn next_weather(current: WeatherState, rng: &mut SplitMix64) -> WeatherState {
    WeatherState::ALL[rng.choices_idx(&TRANSITIONS[idx(current)])]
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

pub fn compute_forecast_reliability(altitude: f64, is_night: bool, current: WeatherState) -> f64 {
    let mut r = 1.0;
    if altitude > 8000.0 {
        r -= 0.15;
    } else if altitude > 7000.0 {
        r -= 0.08;
    }
    if is_night {
        r -= 0.10;
    }
    if current.is_bad() {
        r -= 0.10;
    }
    f64::max(0.0, r)
}
