//! Orquestación de un turno completo (réplica de `GameService.process_turn`
//! sin repositorio ni narrativa), bots deterministas y simulación masiva.

use rayon::prelude::*;

use crate::balance::Balance;
use crate::engine::{self, EngineError};
use crate::events::{roll_event, RolledEvent};
use crate::model::{ActionType as A, WeatherState as W, *};
use crate::rng::SplitMix64;
use crate::weather::{compute_forecast_reliability, generate_forecast, next_weather};

pub const MAX_TURNS: i64 = 200;

pub fn new_game(role_id: &str, rng: &mut SplitMix64, cfg: &Balance) -> GameState {
    let mut s = GameState { role: role_id.to_string(), ..Default::default() };
    let st = &cfg.start;
    s.player.hp = st.hp;
    s.player.stamina = st.stamina;
    s.player.body_temp = st.body_temp;
    s.player.willpower = st.willpower;
    s.player.altitude = cfg.altitude.start;
    s.player.max_altitude_reached = cfg.altitude.start;
    s.consumables.food_rations = st.food_rations;
    s.consumables.gas_canisters = st.gas_canisters;
    s.consumables.oxygen_tanks = st.oxygen_tanks;
    s.consumables.rope_sections = st.rope_sections;
    s.consumables.oxygen_pct = st.oxygen_pct;
    if let Some(r) = cfg.role(role_id) {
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
    let reliability = f64::min(1.0, 1.0 + cfg.role_mods(role_id).forecast_reliability_bonus);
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
pub fn play_turn(s: &mut GameState, action: A, rng: &mut SplitMix64, cfg: &Balance) -> Result<TurnOutcome, EngineError> {
    let (mut d, warnings) = engine::process(s, action, rng, cfg)?;

    // TOGGLE_OXYGEN es libre: sin clima ni evento.
    if action == A::ToggleOxygen {
        return Ok(TurnOutcome { deltas: d, event: None, warnings });
    }

    let mods = cfg.role_mods(&s.role);
    if s.status == SessionStatus::Alive {
        let next_w = next_weather(s.weather, rng, cfg);
        let mut reliability = compute_forecast_reliability(s.player.altitude, cfg.is_night(s.turn), s.weather, cfg);
        let bonus = mods.forecast_reliability_bonus;
        if bonus != 0.0 {
            reliability = f64::min(1.0, reliability + bonus);
        }
        s.weather_forecast = generate_forecast(next_w, reliability, rng);
        s.forecast_reliability = reliability;
        s.weather = next_w;
    }

    let mut event = roll_event(s, action, rng, cfg);
    if let Some(ev) = event.as_mut() {
        let mitigation = mods.hp_event_mitigation;
        if ev.effect.hp_delta != 0.0 && mitigation > 0.0 {
            ev.effect.hp_delta *= 1.0 - mitigation;
        }
        let e = ev.effect;
        d.hp_delta += e.hp_delta;
        d.stamina_delta += e.stamina_delta;
        d.temp_delta += e.temp_delta;
        d.willpower_delta += e.willpower_delta;
        d.oxygen_delta += e.oxygen_delta;

        let p = &mut s.player;
        let c = &mut s.consumables;
        if e.hp_delta != 0.0 {
            p.hp = f64::max(0.0, f64::min(100.0, p.hp + e.hp_delta));
        }
        if e.stamina_delta != 0.0 {
            p.stamina = f64::max(0.0, f64::min(100.0, p.stamina + e.stamina_delta));
        }
        if e.temp_delta != 0.0 {
            p.body_temp = f64::max(0.0, f64::min(cfg.body_temp.max, p.body_temp + e.temp_delta));
        }
        if e.willpower_delta != 0.0 {
            p.willpower = f64::max(0.0, f64::min(100.0, p.willpower + e.willpower_delta));
        }
        if e.oxygen_delta != 0.0 {
            c.oxygen_pct = f64::max(0.0, f64::min(100.0, c.oxygen_pct + e.oxygen_delta));
        }
        if e.rope_delta != 0 {
            c.rope_sections = (c.rope_sections + e.rope_delta).max(0);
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
pub fn play_game(role_id: &str, policy: Policy, seed: u64, cfg: &Balance) -> GameState {
    let mut rng = SplitMix64::new(seed);
    let mut s = new_game(role_id, &mut rng, cfg);
    let mut steps = 0;
    while s.status == SessionStatus::Alive && s.turn < MAX_TURNS && steps < MAX_TURNS * 3 {
        let action = policy.choose(&s);
        if play_turn(&mut s, action, &mut rng, cfg).is_err() {
            // Los bots nunca eligen acciones inválidas; por seguridad, descansar.
            play_turn(&mut s, A::Rest, &mut rng, cfg).expect("REST siempre es válida");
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
pub fn simulate(role_id: &str, policy: Policy, n: u64, seed: u64, parallel: bool, cfg: &Balance) -> SimSummary {
    if parallel {
        (0..n)
            .into_par_iter()
            .fold(SimSummary::default, |acc, i| acc.add_game(&play_game(role_id, policy, seed + i, cfg)))
            .reduce(SimSummary::default, SimSummary::merge)
    } else {
        (0..n).fold(SimSummary::default(), |acc, i| acc.add_game(&play_game(role_id, policy, seed + i, cfg)))
    }
}
