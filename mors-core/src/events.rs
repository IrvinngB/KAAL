//! Port de la parte mecánica de `app/services/event_service.py`.
//! La narrativa se representa con un índice (el texto vive en Python).

use crate::model::{EventType::*, *};
use crate::rng::SplitMix64;

#[derive(Debug, Clone, Copy, Default, PartialEq)]
pub struct EventEffect {
    pub hp: f64,
    pub stamina: f64,
    pub temp: f64,
    pub willpower: f64,
    pub oxygen: f64,
    pub rope: i64,
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct RolledEvent {
    pub event_type: EventType,
    pub narrative_idx: usize,
    pub effect: EventEffect,
}

fn definition(e: EventType) -> (usize, EventEffect) {
    let z = EventEffect::default();
    match e {
        DistantAvalanche => (3, EventEffect { willpower: -15.0, ..z }),
        Hallucination => (4, EventEffect { willpower: -20.0, ..z }),
        WindGust => (3, EventEffect { stamina: -15.0, ..z }),
        O2RegulatorFail => (3, EventEffect { oxygen: -100.0, ..z }),
        Frostbite => (3, EventEffect { hp: -10.0, temp: -2.0, ..z }),
        PulmonaryEdema => (3, EventEffect { hp: -20.0, stamina: -30.0, ..z }),
        TentCollapse => (3, EventEffect { stamina: -25.0, temp: -3.0, ..z }),
        PartnerVision => (3, EventEffect { willpower: -5.0, ..z }),
        EquipmentDrop => (3, EventEffect { rope: -1, ..z }),
        SecondWind => (3, EventEffect { stamina: 20.0, willpower: 10.0, ..z }),
    }
}

/// Réplica del `sum()` builtin de CPython ≥ 3.12 para floats (Neumaier).
fn python_fsum(xs: &[f64]) -> f64 {
    let mut f = 0.0f64;
    let mut c = 0.0f64;
    for &x in xs {
        let t = f + x;
        if f.abs() >= x.abs() {
            c += (f - t) + x;
        } else {
            c += (x - t) + f;
        }
        f = t;
    }
    if c != 0.0 && c.is_finite() {
        f += c;
    }
    f
}

fn base_event_chance(s: &GameState) -> f64 {
    let mut base = 0.15;
    if s.player.turns_above_8000 > 0 {
        base += s.player.turns_above_8000 as f64 * 0.05;
    }
    if s.player.willpower < 30.0 {
        base += 0.05;
    }
    f64::min(base, 0.50)
}

pub fn roll_event(s: &GameState, last_action: ActionType, rng: &mut SplitMix64) -> Option<RolledEvent> {
    if s.status != SessionStatus::Alive {
        return None;
    }
    if rng.random() > base_event_chance(s) {
        return None;
    }
    let in_death_zone = s.player.turns_above_8000 > 0;

    if rng.random() < 0.1 && s.turns_without_stamina_recovery >= 10 {
        let (n, effect) = definition(SecondWind);
        return Some(RolledEvent { event_type: SecondWind, narrative_idx: rng.choice_idx(n), effect });
    }

    let mut pool = [DistantAvalanche; 8];
    let mut weights = [0.0f64; 8];
    let mut n = 0;
    let mut push = |e: EventType, w: f64| {
        pool[n] = e;
        weights[n] = w;
        n += 1;
    };

    if in_death_zone {
        push(Hallucination, 0.3);
        push(PulmonaryEdema, 0.4);
        push(Frostbite, 0.3);
    } else {
        push(DistantAvalanche, 0.20);
        push(PartnerVision, 0.15);
        push(EquipmentDrop, 0.15);
        if matches!(s.weather, WeatherState::Wind | WeatherState::Storm | WeatherState::Whiteout) {
            push(WindGust, 0.25);
            if last_action == ActionType::Camp {
                push(TentCollapse, 0.20);
            }
        }
        if s.consumables.oxygen_pct > 0.0 {
            push(O2RegulatorFail, 0.15);
        }
        if s.player.altitude >= 7000.0 {
            push(Hallucination, 0.10);
        }
        if s.player.body_temp < 35.5 {
            push(Frostbite, 0.20);
        }
    }

    // Normalización igual que en Python: sum() y luego w / total.
    // Ojo: desde Python 3.12, sum() de floats usa suma compensada (Neumaier).
    let total = python_fsum(&weights[..n]);
    let mut norm = [0.0f64; 8];
    for i in 0..n {
        norm[i] = weights[i] / total;
    }
    let event_type = pool[rng.choices_idx(&norm[..n])];
    let (k, effect) = definition(event_type);
    Some(RolledEvent { event_type, narrative_idx: rng.choice_idx(k), effect })
}
