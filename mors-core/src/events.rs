//! Port de la parte mecánica de `app/services/event_service.py`.
//! La narrativa se representa con un índice (el texto vive en Python).

use crate::balance::Balance;
use crate::model::{EventType::*, *};
use crate::rng::SplitMix64;

pub use crate::balance::EffectCfg as EventEffect;

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct RolledEvent {
    pub event_type: EventType,
    pub narrative_idx: usize,
    pub effect: EventEffect,
}

/// Cantidad de textos narrativos por evento (los textos viven en Python).
fn narrative_count(e: EventType) -> usize {
    match e {
        Hallucination => 4,
        _ => 3,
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

fn base_event_chance(s: &GameState, cfg: &Balance) -> f64 {
    let e = &cfg.events;
    let mut base = e.base_chance;
    if s.player.turns_above_8000 > 0 {
        base += s.player.turns_above_8000 as f64 * e.per_death_zone_turn;
    }
    if s.player.willpower < e.low_willpower_threshold {
        base += e.low_willpower_bonus;
    }
    f64::min(base, e.max_chance)
}

pub fn roll_event(s: &GameState, last_action: ActionType, rng: &mut SplitMix64, cfg: &Balance) -> Option<RolledEvent> {
    if s.status != SessionStatus::Alive {
        return None;
    }
    if rng.random() > base_event_chance(s, cfg) {
        return None;
    }
    let ev = &cfg.events;
    let in_death_zone = s.player.turns_above_8000 > 0;

    if rng.random() < ev.second_wind_chance && s.turns_without_stamina_recovery >= ev.second_wind_min_turns {
        let narrative_idx = rng.choice_idx(narrative_count(SecondWind));
        return Some(RolledEvent { event_type: SecondWind, narrative_idx, effect: cfg.effect(SecondWind) });
    }

    let mut pool = [DistantAvalanche; 8];
    let mut weights = [0.0f64; 8];
    let mut n = 0;
    let table = if in_death_zone { &ev.weight_death_zone } else { &ev.weight_normal };
    let mut push = |e: EventType| {
        pool[n] = e;
        weights[n] = table[e as usize];
        n += 1;
    };

    // El orden importa (bisect sobre pesos acumulados): igual que en Python.
    if in_death_zone {
        push(Hallucination);
        push(PulmonaryEdema);
        push(Frostbite);
    } else {
        push(DistantAvalanche);
        push(PartnerVision);
        push(EquipmentDrop);
        if matches!(s.weather, WeatherState::Wind | WeatherState::Storm | WeatherState::Whiteout) {
            push(WindGust);
            if last_action == ActionType::Camp {
                push(TentCollapse);
            }
        }
        if s.consumables.oxygen_pct > 0.0 {
            push(O2RegulatorFail);
        }
        if s.player.altitude >= cfg.altitude.high {
            push(Hallucination);
        }
        if s.player.body_temp < ev.frostbite_temp_threshold {
            push(Frostbite);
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
    let narrative_idx = rng.choice_idx(narrative_count(event_type));
    Some(RolledEvent { event_type, narrative_idx, effect: cfg.effect(event_type) })
}
