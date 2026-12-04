//! Orquestación de un turno completo (réplica de `GameService.process_turn`
//! sin repositorio ni narrativa), bots deterministas y simulación masiva.

use rayon::prelude::*;

use crate::engine::{self, EngineError};
use crate::events::{roll_event, RolledEvent};
use crate::model::{ActionType as A, WeatherState as W, *};
use crate::rng::SplitMix64;
use crate::weather::{compute_forecast_reliability, generate_forecast, next_weather};

pub const MAX_TURNS: i64 = 200;

fn forecast_bonus(role_id: &str) -> f64 {
    match role(role_id).map(|r| r.ability) {
        Some(Ability::InvestigatorForecast { forecast_reliability_bonus }) => forecast_reliability_bonus,
        _ => 0.0,
    }
}

fn hp_mitigation(role_id: &str) -> f64 {
    match role(role_id).map(|r| r.ability) {
        Some(Ability::MedicoFreeHeal { hp_event_mitigation, .. }) => hp_event_mitigation,
        _ => 0.0,
    }
}

pub fn new_game(role_id: &str, rng: &mut SplitMix64) -> GameState {
    let mut s = GameState { role: role_id.to_string(), ..Default::default() };
    if let Some(r) = role(role_id) {
        let p = &mut s.player;
        p.hp = f64::max(0.0, f64::min(100.0, p.hp + r.hp_delta));
        p.stamina = f64::max(0.0, f64::min(100.0, p.stamina + r.stamina_delta));
        p.willpower = f64::max(0.0, f64::min(100.0, p.willpower + r.willpower_delta));
        let c = &mut s.consumables;
        c.food_rations += r.equipment.0;
        c.gas_canisters += r.equipment.1;
        c.oxygen_tanks += r.equipment.2;
        c.rope_sections += r.equipment.3;
    }
    let reliability = f64::min(1.0, 1.0 + forecast_bonus(role_id));
    s.weather = W::Clear;
    s.weather_forecast = generate_forecast(W::Clear, reliability, rng);
    s.forecast_reliability = reliability;
    s
}

#[derive(Debug, Clone)]
pub struct TurnOutcome {
    pub deltas: TurnDeltas,
    pub event: Option<RolledEvent>,
    pub warnings: Vec<&'static str>,
}

/// Un turno completo: motor + clima + evento. Muta `s` en sitio.
pub fn play_turn(s: &mut GameState, action: A, rng: &mut SplitMix64) -> Result<TurnOutcome, EngineError> {
    let (mut d, warnings) = engine::process(s, action, rng)?;

    // TOGGLE_OXYGEN es libre: sin clima ni evento.
    if action == A::ToggleOxygen {
        return Ok(TurnOutcome { deltas: d, event: None, warnings });
    }

    if s.status == SessionStatus::Alive {
        let next_w = next_weather(s.weather, rng);
        let mut reliability = compute_forecast_reliability(s.player.altitude, s.turn % 24 >= 12, s.weather);
        let bonus = forecast_bonus(&s.role);
        if bonus != 0.0 {
            reliability = f64::min(1.0, reliability + bonus);
        }
        s.weather_forecast = generate_forecast(next_w, reliability, rng);
        s.forecast_reliability = reliability;
        s.weather = next_w;
    }

    let mut event = roll_event(s, action, rng);
    if let Some(ev) = event.as_mut() {
        let mitigation = hp_mitigation(&s.role);
        if ev.effect.hp != 0.0 && mitigation > 0.0 {
            ev.effect.hp *= 1.0 - mitigation;
        }
        let e = ev.effect;
        d.hp_delta += e.hp;
        d.stamina_delta += e.stamina;
        d.temp_delta += e.temp;
        d.willpower_delta += e.willpower;
        d.oxygen_delta += e.oxygen;

        let p = &mut s.player;
        let c = &mut s.consumables;
        if e.hp != 0.0 {
            p.hp = f64::max(0.0, f64::min(100.0, p.hp + e.hp));
        }
        if e.stamina != 0.0 {
            p.stamina = f64::max(0.0, f64::min(100.0, p.stamina + e.stamina));
        }
        if e.temp != 0.0 {
            p.body_temp = f64::max(0.0, f64::min(38.0, p.body_temp + e.temp));
        }
        if e.willpower != 0.0 {
            p.willpower = f64::max(0.0, f64::min(100.0, p.willpower + e.willpower));
        }
        if e.oxygen != 0.0 {
            c.oxygen_pct = f64::max(0.0, f64::min(100.0, c.oxygen_pct + e.oxygen));
        }
        if e.rope != 0 {
            c.rope_sections = (c.rope_sections + e.rope).max(0);
        }
        if p.hp <= 0.0 && s.death_cause.is_none() {
            s.status = SessionStatus::Dead;
            s.death_cause = Some(match ev.event_type {
                EventType::PulmonaryEdema => DeathCause::Edema,
                EventType::TentCollapse | EventType::WindGust => DeathCause::Storm,
                _ => DeathCause::Exhaustion,
            });
        }
        s.last_event_type = Some(ev.event_type);
    } else {
        s.last_event_type = None;
    }

    if s.player.hp <= 0.0 && s.status == SessionStatus::Alive {
        s.status = SessionStatus::Dead;
    }
    Ok(TurnOutcome { deltas: d, event, warnings })
}

// ---------------------------------------------------------------------------
// Bots (idénticos a bench/sim_py.py)
// ---------------------------------------------------------------------------
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Policy {
    Balanced,
    Rush,
}

impl Policy {
    pub fn parse(s: &str) -> Option<Self> {
        match s {
            "balanced" => Some(Policy::Balanced),
            "rush" => Some(Policy::Rush),
            _ => None,
        }
    }

    pub fn choose(self, s: &GameState) -> A {
        let (p, c, w) = (&s.player, &s.consumables, s.weather);
        match self {
            Policy::Balanced => {
                if s.role == "medico" && !s.free_heal_used && p.hp < 60.0 {
                    return A::UseFreeHeal;
                }
                if p.altitude >= 7000.0 {
                    if c.oxygen_pct <= 0.0 && c.oxygen_tanks > 0 {
                        return A::UseOxygen;
                    }
                    if c.oxygen_pct > 0.0 && !c.oxygen_valve_open {
                        return A::ToggleOxygen;
                    }
                }
                if p.body_temp < 35.5 && c.gas_canisters > 0 {
                    return A::Camp;
                }
                if p.stamina < 35.0 {
                    if w.is_bad() && c.gas_canisters == 0 {
                        return if c.food_rations > 0 { A::Eat } else { A::Rest };
                    }
                    return A::Camp;
                }
                if w == W::Whiteout && c.rope_sections == 0 {
                    return A::Rest;
                }
                if w == W::Storm && p.altitude < 8000.0 {
                    return if c.gas_canisters > 0 { A::Camp } else { A::Rest };
                }
                if p.altitude >= 7500.0 && s.route_secured == 0 && c.rope_sections > 1 {
                    return A::SecureRoute;
                }
                if w == W::Clear && p.stamina > 70.0 && p.consecutive_aggressive_actions < 2 {
                    return A::AdvanceAggressive;
                }
                A::AdvanceNormal
            }
            Policy::Rush => {
                if p.altitude >= 7000.0 {
                    if c.oxygen_pct <= 0.0 && c.oxygen_tanks > 0 {
                        return A::UseOxygen;
                    }
                    if c.oxygen_pct > 0.0 && !c.oxygen_valve_open {
                        return A::ToggleOxygen;
                    }
                }
                if p.stamina < 20.0 {
                    return if w.is_bad() && c.gas_canisters == 0 { A::Rest } else { A::Camp };
                }
                if w == W::Whiteout && c.rope_sections == 0 {
                    return A::Rest;
                }
                A::AdvanceAggressive
            }
        }
    }
}

/// Juega una partida completa y devuelve el estado final.
pub fn play_game(role_id: &str, policy: Policy, seed: u64) -> GameState {
    let mut rng = SplitMix64::new(seed);
    let mut s = new_game(role_id, &mut rng);
    let mut steps = 0;
    while s.status == SessionStatus::Alive && s.turn < MAX_TURNS && steps < MAX_TURNS * 3 {
        let action = policy.choose(&s);
        if play_turn(&mut s, action, &mut rng).is_err() {
            // Los bots nunca eligen acciones inválidas; por seguridad, descansar.
            play_turn(&mut s, A::Rest, &mut rng).expect("REST siempre es válida");
        }
        steps += 1;
    }
    if s.status == SessionStatus::Alive {
        s.status = SessionStatus::Abandoned;
    }
    s
}

#[derive(Debug, Clone, Default, PartialEq)]
pub struct SimSummary {
    pub games: u64,
    pub summits: u64,
    pub deaths: u64,
    pub abandoned: u64,
    pub total_turns: u64,
    pub sum_max_altitude: f64,
    /// Orden: EXHAUSTION, COLD, FALL, STORM, EDEMA
    pub death_causes: [u64; 5],
}

impl SimSummary {
    fn add_game(mut self, s: &GameState) -> Self {
        self.games += 1;
        self.total_turns += s.turn as u64;
        self.sum_max_altitude += s.player.max_altitude_reached;
        match s.status {
            SessionStatus::Summit => self.summits += 1,
            SessionStatus::Dead => {
                self.deaths += 1;
                let i = match s.death_cause {
                    Some(DeathCause::Exhaustion) | None => 0,
                    Some(DeathCause::Cold) => 1,
                    Some(DeathCause::Fall) => 2,
                    Some(DeathCause::Storm) => 3,
                    Some(DeathCause::Edema) => 4,
                };
                self.death_causes[i] += 1;
            }
            _ => self.abandoned += 1,
        }
        self
    }

    fn merge(mut self, o: Self) -> Self {
        self.games += o.games;
        self.summits += o.summits;
        self.deaths += o.deaths;
        self.abandoned += o.abandoned;
        self.total_turns += o.total_turns;
        self.sum_max_altitude += o.sum_max_altitude;
        for i in 0..5 {
            self.death_causes[i] += o.death_causes[i];
        }
        self
    }
}

/// Simula `n` partidas con semillas `seed..seed+n`. `parallel` usa todos los núcleos.
pub fn simulate(role_id: &str, policy: Policy, n: u64, seed: u64, parallel: bool) -> SimSummary {
    if parallel {
        (0..n)
            .into_par_iter()
            .fold(SimSummary::default, |acc, i| acc.add_game(&play_game(role_id, policy, seed + i)))
            .reduce(SimSummary::default, SimSummary::merge)
    } else {
        (0..n).fold(SimSummary::default(), |acc, i| acc.add_game(&play_game(role_id, policy, seed + i)))
    }
}
