//! Orquestación de un turno completo (réplica de `GameService.process_turn`
//! sin repositorio ni narrativa), bots deterministas y simulación masiva.

use rayon::prelude::*;

use crate::balance::Balance;
use crate::engine::{self, EngineError};
use crate::events::{roll_event, RolledEvent};
use crate::model::{ActionType as A, WeatherState as W, *};
use crate::rng::SplitMix64;
use crate::weather::{build_forecast_window, compute_forecast_reliability, next_weather};

pub const MAX_TURNS: i64 = 200;

pub fn new_game(role_id: &str, rng: &mut SplitMix64, cfg: &Balance) -> GameState {
    let mut s = GameState { role: role_id.to_string(), ..Default::default() };
    let st = &cfg.start;
    s.player.body_temp = st.body_temp;
    s.player.altitude = cfg.altitude.start;
    s.player.max_altitude_reached = cfg.altitude.start;
    s.consumables.food_rations = st.food_rations;
    s.consumables.gas_canisters = st.gas_canisters;
    s.consumables.oxygen_tanks = st.oxygen_tanks;
    s.consumables.rope_sections = st.rope_sections;
    s.consumables.oxygen_pct = st.oxygen_pct;
    // El bonus del rol mueve el máximo de cada stat; se arranca lleno.
    let role = cfg.role(role_id);
    let p = &mut s.player;
    p.max_hp = st.hp + role.map_or(0.0, |r| r.hp_delta);
    p.max_stamina = st.stamina + role.map_or(0.0, |r| r.stamina_delta);
    p.max_willpower = st.willpower + role.map_or(0.0, |r| r.willpower_delta);
    p.hp = p.max_hp;
    p.stamina = p.max_stamina;
    p.willpower = p.max_willpower;
    if let Some(r) = role {
        let c = &mut s.consumables;
        c.food_rations += r.equipment.0;
        c.gas_canisters += r.equipment.1;
        c.oxygen_tanks += r.equipment.2;
        c.rope_sections += r.equipment.3;
    }
    let mods = cfg.role_mods(role_id);
    let reliability = f64::min(1.0, 1.0 + mods.forecast_reliability_bonus);
    s.weather = W::Clear;
    let len = cfg.forecast.window + mods.forecast_window_bonus;
    let mut w = W::Clear;
    for _ in 0..len {
        w = next_weather(w, rng, cfg);
        s.weather_queue.push(w);
    }
    set_forecast(&mut s, reliability, rng, cfg);
    s
}

fn set_forecast(s: &mut GameState, reliability: f64, rng: &mut SplitMix64, cfg: &Balance) {
    let mut window = std::mem::take(&mut s.forecast_window);
    build_forecast_window(&s.weather_queue, reliability, rng, cfg, &mut window);
    s.forecast_window = window;
    s.weather_forecast = s.forecast_window[0].weather;
    s.forecast_reliability = reliability;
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
        let current = s.weather;
        if s.weather_queue.is_empty() {
            let w = next_weather(current, rng, cfg);
            s.weather_queue.push(w);
        }
        let next_w = s.weather_queue.remove(0);
        let mut last = *s.weather_queue.last().unwrap_or(&next_w);
        let len = cfg.forecast.window + mods.forecast_window_bonus;
        while s.weather_queue.len() < len {
            last = next_weather(last, rng, cfg);
            s.weather_queue.push(last);
        }
        let mut reliability = compute_forecast_reliability(s.player.altitude, cfg.is_night(s.turn), current, cfg);
        let bonus = mods.forecast_reliability_bonus;
        if bonus != 0.0 {
            reliability = f64::min(1.0, reliability + bonus);
        }
        s.weather = next_w;
        set_forecast(s, reliability, rng, cfg);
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
            p.hp = f64::max(0.0, f64::min(p.max_hp, p.hp + e.hp_delta));
        }
        if e.stamina_delta != 0.0 {
            p.stamina = f64::max(0.0, f64::min(p.max_stamina, p.stamina + e.stamina_delta));
        }
        if e.temp_delta != 0.0 {
            p.body_temp = f64::max(0.0, f64::min(cfg.body_temp.max, p.body_temp + e.temp_delta));
        }
        if e.willpower_delta != 0.0 {
            p.willpower = f64::max(0.0, f64::min(p.max_willpower, p.willpower + e.willpower_delta));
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
/// Parámetros del bot `smart` (todos ajustables desde el nombre de la política).
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct SmartParams {
    /// Fuera de la zona de la muerte: acampar si la stamina baja de esto.
    pub camp_stamina: f64,
    /// Igual, pero entre altitude.high y la zona de la muerte (< 0 = usar camp_stamina).
    pub high_camp_stamina: f64,
    /// Avanzar agresivo solo con más stamina que esto.
    pub aggr_stamina: f64,
    /// Stamina mínima para entrar a la zona de la muerte.
    pub stage_stamina: f64,
    /// Con esta stamina se entra a la zona de la muerte aunque el pronóstico sea malo.
    pub stage_force: f64,
    /// Dentro de la zona de la muerte: recuperarse si la stamina baja de esto.
    pub dz_min_stamina: f64,
    /// Dentro de la zona de la muerte, con mal clima: avanzar igual si hay al menos esta stamina.
    pub dz_bad_weather_push: f64,
    /// Asegurar la ruta desde esta altitud (si sobra cuerda).
    pub secure_from: f64,
    /// Combo cuerda fija: desde esta altitud asegura la ruta y avanza agresivo sobre las cuerdas.
    pub rope_from: f64,
    /// Cuerdas que se reserva (para ventiscas).
    pub rope_keep: f64,
    /// Stamina mínima para avanzar agresivo sobre cuerdas fijas.
    pub rope_aggr: f64,
    /// Turnos de pronóstico que mira antes de lanzar el ataque.
    pub window_k: f64,
    /// Turnos malos tolerados dentro de la ventana para lanzar el ataque.
    pub window_bad: f64,
    /// Altitud del campamento de espera: no la cruza sin stamina y buen pronóstico.
    /// 8000 = espera antes de la zona de la muerte; 7000 = antes de la hipoxia.
    pub stage_alt: f64,
    /// false = ignora el pronóstico y asume que el clima actual se mantiene.
    pub use_forecast: bool,
}

impl Default for SmartParams {
    fn default() -> Self {
        Self {
            camp_stamina: 35.0,
            high_camp_stamina: -1.0,
            aggr_stamina: 70.0,
            stage_stamina: 75.0,
            stage_force: 95.0,
            dz_min_stamina: 25.0,
            dz_bad_weather_push: 45.0,
            secure_from: 7500.0,
            rope_from: 99999.0,
            rope_keep: 0.0,
            rope_aggr: 35.0,
            window_k: 1.0,
            stage_alt: 8000.0,
            window_bad: 0.0,
            use_forecast: true,
        }
    }
}

impl SmartParams {
    fn parse(spec: &str, use_forecast: bool) -> Option<Self> {
        let mut p = SmartParams { use_forecast, ..Default::default() };
        for kv in spec.split(',').filter(|x| !x.is_empty()) {
            let (k, v) = kv.split_once('=')?;
            let v: f64 = v.trim().parse().ok()?;
            match k.trim() {
                "camp" => p.camp_stamina = v,
                "highcamp" => p.high_camp_stamina = v,
                "aggr" => p.aggr_stamina = v,
                "stage" => p.stage_stamina = v,
                "force" => p.stage_force = v,
                "dzmin" => p.dz_min_stamina = v,
                "dzpush" => p.dz_bad_weather_push = v,
                "secure" => p.secure_from = v,
                "rope" => p.rope_from = v,
                "ropekeep" => p.rope_keep = v,
                "ropeaggr" => p.rope_aggr = v,
                "window" => p.window_k = v,
                "stagealt" => p.stage_alt = v,
                "windowbad" => p.window_bad = v,
                _ => return None,
            }
        }
        Some(p)
    }
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub enum Policy {
    Balanced,
    Rush,
    /// Bot competente: usa el pronóstico para decidir cuándo entrar a la zona
    /// de la muerte y empuja a la cima una vez dentro.
    Smart(SmartParams),
}

impl Policy {
    /// "balanced", "rush", "smart", "smart_blind" o "smart:camp=30,aggr=75,...".
    pub fn parse(s: &str) -> Option<Self> {
        match s {
            "balanced" => Some(Policy::Balanced),
            "rush" => Some(Policy::Rush),
            _ => {
                let (name, spec) = s.split_once(':').unwrap_or((s, ""));
                match name {
                    "smart" => SmartParams::parse(spec, true).map(Policy::Smart),
                    "smart_blind" => SmartParams::parse(spec, false).map(Policy::Smart),
                    _ => None,
                }
            }
        }
    }

    pub fn choose(self, s: &GameState, cfg: &Balance) -> A {
        let (p, c, w) = (&s.player, &s.consumables, s.weather);
        match self {
            Policy::Smart(k) => smart_choose(&k, s, cfg),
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
fn smart_choose(k: &SmartParams, s: &GameState, cfg: &Balance) -> A {
    let (p, c, w) = (&s.player, &s.consumables, s.weather);
    // ¿Viene mal clima en los próximos `window_k` turnos? (sin pronóstico: asume que el actual sigue)
    let forecast_bad = if k.use_forecast {
        let bad = s.forecast_window.iter().take(k.window_k.max(1.0) as usize).filter(|f| f.weather.is_bad()).count();
        bad as f64 > k.window_bad
    } else {
        w.is_bad()
    };
    let can_camp_safely = !w.is_bad() || c.gas_canisters > 0;

    let is_medico = cfg.role(&s.role).is_some_and(|r| r.is_medico);
    if is_medico && !s.free_heal_used && p.hp < 60.0 {
        return A::UseFreeHeal;
    }
    if p.altitude >= cfg.altitude.high {
        if c.oxygen_pct <= 0.0 && c.oxygen_tanks > 0 {
            return A::UseOxygen;
        }
        if c.oxygen_pct > 0.0 && !c.oxygen_valve_open {
            return A::ToggleOxygen;
        }
    }
    let recover = || {
        if c.food_rations > 0 && (w.is_bad() && c.gas_canisters == 0) {
            A::Eat
        } else if can_camp_safely {
            A::Camp
        } else if c.food_rations > 0 {
            A::Eat
        } else {
            A::Rest
        }
    };
    if w == W::Whiteout && c.rope_sections == 0 {
        return if p.stamina < 80.0 { recover() } else { A::Rest };
    }

    // Combo cuerda fija: asegurar y después trepar agresivo casi sin riesgo.
    if p.altitude >= k.rope_from && !w.is_bad() {
        if s.route_secured > 0 && p.stamina >= k.rope_aggr && p.consecutive_aggressive_actions < 3 {
            return A::AdvanceAggressive;
        }
        if s.route_secured == 0 && (c.rope_sections as f64) > k.rope_keep && p.stamina >= k.rope_aggr + 10.0 {
            return A::SecureRoute;
        }
    }

    // --- Zona de la muerte: cada turno sube la probabilidad de eventos. Empujar.
    if p.altitude >= cfg.altitude.death_zone {
        if p.stamina < k.dz_min_stamina {
            return if c.food_rations > 0 { A::Eat } else { recover() };
        }
        if w.is_bad() && p.stamina < k.dz_bad_weather_push {
            return if c.food_rations > 0 { A::Eat } else { recover() };
        }
        let remaining = cfg.altitude.summit - p.altitude;
        if w == W::Clear
            && p.stamina > k.aggr_stamina
            && p.consecutive_aggressive_actions < 2
            && remaining > cfg.actions.advance_normal.altitude_gain
        {
            return A::AdvanceAggressive;
        }
        return A::AdvanceNormal;
    }

    // --- Antes de la zona de la muerte
    if p.body_temp < 35.5 && c.gas_canisters > 0 {
        return A::Camp;
    }
    let camp_at = if p.altitude >= cfg.altitude.high && k.high_camp_stamina >= 0.0 {
        k.high_camp_stamina
    } else {
        k.camp_stamina
    };
    if p.stamina < camp_at {
        return recover();
    }
    if w == W::Storm {
        return if c.gas_canisters > 0 { A::Camp } else { A::Rest };
    }
    // Campamento de espera: cruzar stage_alt solo descansado y con buen pronóstico.
    if p.altitude < k.stage_alt
        && p.altitude + cfg.actions.advance_normal.altitude_gain >= k.stage_alt
        && p.stamina < k.stage_force
        && (p.stamina < k.stage_stamina || forecast_bad)
    {
        return if can_camp_safely { A::Camp } else { A::Rest };
    }
    if p.altitude >= k.secure_from && s.route_secured == 0 && c.rope_sections > 1 {
        return A::SecureRoute;
    }
    if w == W::Clear && !forecast_bad && p.stamina > k.aggr_stamina && p.consecutive_aggressive_actions < 2 {
        return A::AdvanceAggressive;
    }
    A::AdvanceNormal
}

pub fn play_game(role_id: &str, policy: Policy, seed: u64, cfg: &Balance) -> GameState {
    play_game_counting(role_id, policy, seed, cfg, None, None)
}

/// Igual que `play_game`, sumando cuántas veces se eligió cada acción.
pub fn play_game_counting(
    role_id: &str,
    policy: Policy,
    seed: u64,
    cfg: &Balance,
    mut action_counts: Option<&mut [u64; 10]>,
    mut turns_high: Option<&mut u64>,
) -> GameState {
    let mut rng = SplitMix64::new(seed);
    let mut s = new_game(role_id, &mut rng, cfg);
    let mut steps = 0;
    while s.status == SessionStatus::Alive && s.turn < MAX_TURNS && steps < MAX_TURNS * 3 {
        let action = policy.choose(&s, cfg);
        if let Some(counts) = action_counts.as_deref_mut() {
            counts[action as usize] += 1;
        }
        if action != A::ToggleOxygen && s.player.altitude >= cfg.altitude.high {
            if let Some(h) = turns_high.as_deref_mut() {
                *h += 1;
            }
        }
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
    /// Veces que el bot eligió cada acción (índice = ActionType as usize)
    pub action_counts: [u64; 10],
    /// Turnos jugados a partir de altitude.high (donde pega la hipoxia)
    pub turns_high: u64,
}

impl SimSummary {
    fn play(mut self, role_id: &str, policy: Policy, seed: u64, cfg: &Balance) -> Self {
        let mut counts = self.action_counts;
        let mut high = 0u64;
        let s = play_game_counting(role_id, policy, seed, cfg, Some(&mut counts), Some(&mut high));
        self.action_counts = counts;
        self.turns_high += high;
        self.add_game(&s)
    }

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
        for i in 0..10 {
            self.action_counts[i] += o.action_counts[i];
        }
        self.turns_high += o.turns_high;
        self
    }
}

/// Simula `n` partidas con semillas `seed..seed+n`. `parallel` usa todos los núcleos.
pub fn simulate(role_id: &str, policy: Policy, n: u64, seed: u64, parallel: bool, cfg: &Balance) -> SimSummary {
    if parallel {
        (0..n)
            .into_par_iter()
            .fold(SimSummary::default, |acc, i| acc.play(role_id, policy, seed + i, cfg))
            .reduce(SimSummary::default, SimSummary::merge)
    } else {
        (0..n).fold(SimSummary::default(), |acc, i| acc.play(role_id, policy, seed + i, cfg))
    }
}
