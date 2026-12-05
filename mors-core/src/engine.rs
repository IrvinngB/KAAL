//! Port 1:1 de `app/core/game_engine.py`.
//!
//! Todos los números salen de `Balance` (app/balance.toml). El orden de las
//! operaciones de punto flotante se respeta a propósito para que el resultado
//! sea bit a bit igual al de Python.

use crate::balance::{Balance, RoleModifiers};
use crate::model::*;
use crate::rng::SplitMix64;
use WeatherState::*;

#[derive(Debug, Clone, PartialEq)]
pub enum EngineError {
    NoFood,
    NoOxygen,
    NoRope,
    NoHealAbility,
    HealAlreadyUsed,
    WhiteoutNoRope,
}

impl EngineError {
    /// Mismo texto que el ValueError de Python.
    pub fn message(&self) -> &'static str {
        match self {
            EngineError::NoFood => "Sin raciones de comida. No podés comer si no tenés provisiones.",
            EngineError::NoOxygen => "Sin tanques de oxígeno. No podés usar oxígeno suplementario sin tanques disponibles.",
            EngineError::NoRope => "Sin cuerdas disponibles. No podés asegurar la ruta sin secciones de cuerda.",
            EngineError::NoHealAbility => "Tu rol no tiene la habilidad de curación gratuita.",
            EngineError::HealAlreadyUsed => "Curación gratuita ya utilizada. Solo podés usarla una vez por expedición.",
            EngineError::WhiteoutNoRope => "Visibilidad cero por ventisca. No podés avanzar sin una ruta asegurada con cuerdas.",
        }
    }
}

pub fn validate_action(s: &GameState, action: ActionType, cfg: &Balance) -> Result<(), EngineError> {
    use ActionType::*;
    match action {
        Eat if s.consumables.food_rations <= 0 => return Err(EngineError::NoFood),
        UseOxygen if s.consumables.oxygen_tanks <= 0 => return Err(EngineError::NoOxygen),
        SecureRoute if s.consumables.rope_sections <= 0 => return Err(EngineError::NoRope),
        UseFreeHeal => {
            if !cfg.role(&s.role).is_some_and(|r| r.is_medico) {
                return Err(EngineError::NoHealAbility);
            }
            if s.free_heal_used {
                return Err(EngineError::HealAlreadyUsed);
            }
        }
        AdvanceNormal | AdvanceAggressive if s.weather == Whiteout && s.consumables.rope_sections == 0 => {
            return Err(EngineError::WhiteoutNoRope)
        }
        _ => {}
    }
    Ok(())
}

pub fn check_warnings(s: &GameState, action: ActionType) -> Vec<&'static str> {
    let mut w = Vec::new();
    if action == ActionType::Camp && s.weather.is_bad() && s.consumables.gas_canisters <= 0 {
        w.push("Acampar sin gas en esta tormenta puede ser letal. Tu carpa no resistirá el frío extremo sin calefacción.");
    }
    w
}

#[inline]
fn oxygen_mod(oxygen_pct: f64, altitude: f64, valve_open: bool, cfg: &Balance) -> f64 {
    let o = &cfg.oxygen;
    if valve_open && oxygen_pct > 0.0 {
        return o.valve_open_mod;
    }
    let base = if oxygen_pct > o.high_pct {
        o.high_pct_mod
    } else if oxygen_pct < o.low_pct {
        o.low_pct_mod
    } else {
        1.0
    };
    if altitude >= cfg.altitude.high {
        base * o.high_altitude_mult
    } else {
        base
    }
}

#[inline]
fn willpower_penalty(wp: f64, cfg: &Balance) -> f64 {
    for &(threshold, mult) in &cfg.willpower.penalty_tiers {
        if wp >= threshold {
            return mult;
        }
    }
    cfg.willpower.penalty_floor
}

#[inline]
fn stamina_cost(
    altitude: f64,
    weather: WeatherState,
    oxygen_pct: f64,
    willpower: f64,
    valve_open: bool,
    mult: f64,
    cfg: &Balance,
) -> f64 {
    let altitude_factor = 1.0 + (altitude / cfg.altitude.stamina_scale).powf(2.0);
    cfg.stamina.base_cost
        * altitude_factor
        * cfg.weather_mod(weather)
        * oxygen_mod(oxygen_pct, altitude, valve_open, cfg)
        * willpower_penalty(willpower, cfg)
        * mult
}

#[inline]
fn body_temp_delta(altitude: f64, weather: WeatherState, is_night: bool, route_secured: i64, cfg: &Balance) -> f64 {
    let t = &cfg.body_temp;
    let altitude_factor = (altitude - cfg.altitude.start) / 1000.0;
    let weather_factor = cfg.weather_mod(weather) - 1.0;
    let night_factor = if is_night { t.drop_night } else { 0.0 };
    let secured_reduction = f64::min(t.route_reduction_max, route_secured as f64 * t.route_reduction_per_turn);
    let delta = -(t.drop_base + altitude_factor * t.drop_per_km + weather_factor * t.drop_per_weather + night_factor
        - secured_reduction);
    delta.max(-t.drop_max)
}

#[inline]
fn willpower_delta(
    altitude: f64,
    turns_above_8000: i64,
    is_night: bool,
    weather: WeatherState,
    oxygen_flowing: bool,
    cfg: &Balance,
) -> f64 {
    let w = &cfg.willpower;
    let altitude_factor = (altitude - cfg.altitude.start) / 1000.0;
    let night_factor = if is_night { w.decay_night } else { 0.0 };
    let mut alt_penalty = altitude_factor * w.decay_per_km;
    let mut dz_penalty = turns_above_8000 as f64 * w.decay_per_death_zone_turn;
    if oxygen_flowing {
        alt_penalty *= w.decay_oxygen_factor;
        dz_penalty *= w.decay_oxygen_factor;
    }
    let mut delta = -(w.decay_base + alt_penalty + night_factor + dz_penalty);
    if weather == Whiteout {
        delta -= w.decay_whiteout;
    }
    delta.max(-w.decay_max)
}

#[inline]
fn camp_stamina_recovery(weather: WeatherState, is_night: bool, cfg: &Balance) -> f64 {
    let c = &cfg.actions.camp;
    let mut r = match weather {
        Clear => c.recovery_clear,
        Storm | Whiteout => c.recovery_bad_weather,
        _ => c.recovery_default,
    };
    if is_night {
        r *= c.recovery_night_mult;
    }
    r
}

#[inline]
fn camp_temp_recovery(has_gas: bool, weather: WeatherState, cfg: &Balance) -> f64 {
    let c = &cfg.actions.camp;
    let mut base = c.temp_base;
    if has_gas {
        base += c.temp_gas_bonus;
    }
    if weather.is_bad() {
        base -= c.temp_bad_weather_penalty;
    }
    f64::max(base, c.temp_min)
}

#[inline]
fn eat_stamina_recovery(altitude: f64, cfg: &Balance) -> f64 {
    let e = &cfg.actions.eat;
    if altitude >= cfg.altitude.death_zone {
        e.recovery_death_zone
    } else if altitude >= cfg.altitude.high {
        e.recovery_high
    } else {
        e.recovery_low
    }
}

#[inline]
fn clamp(v: f64, lo: f64, hi: f64) -> f64 {
    f64::max(lo, f64::min(hi, v))
}

/// Probabilidad de caída de un avance agresivo (igual que `aggressive_fall_chance` en Python).
#[inline]
pub fn aggressive_fall_chance(
    stamina: f64,
    max_stamina: f64,
    consecutive: i64,
    weather_mod: f64,
    fixed_ropes: bool,
    role_mult: f64,
    cfg: &Balance,
) -> f64 {
    let f = &cfg.actions.fall;
    let tiredness = f64::max(0.0, (max_stamina - stamina) / max_stamina * f.exhaustion_factor);
    let mut chance = f.base_chance + (tiredness + consecutive as f64 * f.consecutive_penalty) * weather_mod;
    if fixed_ropes {
        chance *= f.fixed_rope_mult;
    }
    chance * role_mult
}

/// HP por turno de hipoxia a esta altitud.
#[inline]
pub fn hypoxia_rate(altitude: f64, oxygen_flowing: bool, weather: WeatherState, role_mult: f64, cfg: &Balance) -> f64 {
    if altitude < cfg.altitude.high {
        return 0.0;
    }
    let h = &cfg.hypoxia;
    let mut loss = if altitude >= cfg.altitude.death_zone { h.hp_per_turn_death_zone } else { h.hp_per_turn_high };
    if weather.is_bad() {
        loss *= h.bad_weather_mult;
    }
    if oxygen_flowing {
        loss *= h.oxygen_factor;
    }
    loss * role_mult
}

fn process_action(
    s: &mut GameState,
    action: ActionType,
    is_night: bool,
    rm: &RoleModifiers,
    rng: &mut SplitMix64,
    cfg: &Balance,
) -> TurnDeltas {
    use ActionType::*;
    let a = &cfg.actions;
    let mut d = TurnDeltas::default();

    // TOGGLE_OXYGEN es libre: solo gira la válvula (sin turno, sin zona de la muerte).
    if action == ToggleOxygen {
        s.consumables.oxygen_valve_open = !s.consumables.oxygen_valve_open;
        return d;
    }

    s.turn += 1;
    if action != AdvanceAggressive {
        s.player.consecutive_aggressive_actions = 0;
    }

    let weather = s.weather;
    let weather_mod = cfg.weather_mod(weather);

    let mut altitude_mult = rm.stamina_cost_multiplier;
    if rm.altitude_threshold > 0.0 && s.player.altitude >= rm.altitude_threshold {
        altitude_mult *= rm.altitude_stamina_discount;
    }

    let cost = stamina_cost(
        s.player.altitude,
        weather,
        s.consumables.oxygen_pct,
        s.player.willpower,
        s.consumables.oxygen_valve_open,
        altitude_mult,
        cfg,
    );
    let night_mult = if is_night { cfg.stamina.night_multiplier } else { 1.0 };

    match action {
        AdvanceNormal => {
            let an = &a.advance_normal;
            if weather == Whiteout && s.consumables.rope_sections == 0 {
                d.stamina_delta = an.blocked_stamina;
                d.willpower_delta = an.blocked_willpower;
            } else {
                d.altitude_delta = an.altitude_gain;
                d.stamina_delta = -(cost * an.stamina_mult * night_mult);
            }
        }
        AdvanceAggressive => {
            let aa = &a.advance_aggressive;
            if weather == Whiteout && s.consumables.rope_sections == 0 {
                d.stamina_delta = aa.blocked_stamina;
                d.willpower_delta = aa.blocked_willpower;
            } else {
                let ropes = s.route_secured > 0;
                let mut c = cost * aa.stamina_mult * night_mult;
                if ropes {
                    c *= aa.fixed_rope_stamina_mult;
                }
                d.altitude_delta = aa.altitude_gain;
                d.stamina_delta = -c;

                let f = &a.fall;
                s.player.consecutive_aggressive_actions += 1;
                let fall_chance = aggressive_fall_chance(
                    s.player.stamina,
                    s.player.max_stamina,
                    s.player.consecutive_aggressive_actions,
                    weather_mod,
                    ropes,
                    rm.fall_chance_multiplier,
                    cfg,
                );
                if rng.random() < fall_chance {
                    let fall_damage = f.damage_min + rng.uniform(0.0, f.damage_range);
                    d.hp_delta = -fall_damage;
                }
            }
        }
        SecureRoute => {
            let sr = &a.secure_route;
            if s.consumables.rope_sections > 0 {
                s.consumables.rope_sections -= 1;
                s.route_secured += sr.route_turns;
                d.route_secured_delta = sr.route_turns;
                d.stamina_delta = -cost * sr.stamina_mult;
            } else {
                d.stamina_delta = -cost * sr.no_rope_stamina_mult;
            }
        }
        Camp => {
            let c = &a.camp;
            d.stamina_delta = camp_stamina_recovery(weather, is_night, cfg);
            let has_gas = s.consumables.gas_canisters > 0;
            if weather.is_bad() && !has_gas {
                d.stamina_delta = 0.0;
                d.temp_delta = c.lethal_temp;
                d.hp_delta = c.lethal_hp;
                d.willpower_delta = c.lethal_willpower;
                s.death_cause = Some(DeathCause::Storm);
            } else {
                if s.consumables.food_rations > 0 {
                    s.consumables.food_rations -= 1;
                    d.willpower_delta = c.willpower_with_food;
                } else {
                    d.willpower_delta = c.willpower_without_food;
                    d.stamina_delta *= c.recovery_without_food_mult;
                }
                if has_gas {
                    s.consumables.gas_canisters -= 1;
                }
                d.temp_delta = camp_temp_recovery(has_gas, weather, cfg);
            }
        }
        ToggleOxygen => unreachable!("se resuelve antes del match"),
        UseOxygen => {
            if s.consumables.oxygen_tanks > 0 {
                s.consumables.oxygen_tanks -= 1;
                s.consumables.oxygen_pct = f64::min(100.0, s.consumables.oxygen_pct + cfg.oxygen.tank_refill);
                d.oxygen_delta = cfg.oxygen.tank_refill;
                d.willpower_delta = cfg.oxygen.tank_willpower;
            }
        }
        Eat => {
            if s.consumables.food_rations > 0 {
                s.consumables.food_rations -= 1;
                d.stamina_delta = eat_stamina_recovery(s.player.altitude, cfg);
                d.willpower_delta = a.eat.willpower;
            }
        }
        Descend => {
            let de = &a.descend;
            d.altitude_delta = -de.altitude_loss;
            d.stamina_delta = -(cost * de.stamina_mult);
            d.temp_delta = de.temp;
            d.willpower_delta = de.willpower;
        }
        Rest => {
            d.stamina_delta = a.rest.stamina;
            d.temp_delta = a.rest.temp;
            d.willpower_delta = a.rest.willpower;
        }
        UseFreeHeal => {
            if rm.free_heal_amount > 0.0 && !s.free_heal_used {
                d.hp_delta = rm.free_heal_amount;
                s.free_heal_used = true;
            }
        }
    }

    let p = &mut s.player;
    p.stamina = clamp(p.stamina + d.stamina_delta, 0.0, p.max_stamina);

    if d.hp_delta != 0.0 {
        p.hp = clamp(p.hp + d.hp_delta, 0.0, p.max_hp);
        if action == AdvanceAggressive && p.hp <= 0.0 && s.death_cause.is_none() {
            s.death_cause = Some(DeathCause::Fall);
        }
    }
    if d.temp_delta != 0.0 {
        p.body_temp = clamp(p.body_temp + d.temp_delta, 0.0, cfg.body_temp.max);
    }
    if d.willpower_delta != 0.0 {
        p.willpower = clamp(p.willpower + d.willpower_delta, 0.0, p.max_willpower);
    }

    p.altitude = f64::max(0.0, p.altitude + d.altitude_delta);
    if p.altitude >= cfg.altitude.high {
        p.entered_high_altitude = true;
    }
    if p.altitude > p.max_altitude_reached {
        p.max_altitude_reached = p.altitude;
    }
    if p.altitude >= cfg.altitude.summit && p.hp > 0.0 {
        s.status = SessionStatus::Summit;
    }
    if p.altitude >= cfg.altitude.death_zone {
        if !p.entered_death_zone {
            let bonus = cfg.willpower.death_zone_bonus;
            d.willpower_delta += bonus;
            p.willpower = f64::min(p.max_willpower, p.willpower + bonus);
            p.entered_death_zone = true;
        }
        p.turns_above_8000 += 1;
    }
    d
}

fn apply_passive_damage(s: &mut GameState, d: &mut TurnDeltas, cfg: &Balance) {
    let t = &cfg.body_temp;
    let p = &mut s.player;
    if p.body_temp < t.hypothermia_threshold {
        let loss = (t.hypothermia_threshold - p.body_temp) * t.hypothermia_hp_per_degree;
        p.hp = f64::max(0.0, p.hp - loss);
        d.hp_delta -= loss;
        if p.hp <= 0.0 && s.death_cause.is_none() {
            s.death_cause = Some(DeathCause::Cold);
        }
    }
    if p.stamina <= 0.0 {
        let loss = cfg.passive.exhaustion_hp;
        p.hp = f64::max(0.0, p.hp - loss);
        d.hp_delta -= loss;
        if p.hp <= 0.0 && s.death_cause.is_none() {
            s.death_cause = Some(DeathCause::Exhaustion);
        }
    }
    if p.willpower <= 0.0 && p.stamina <= 0.0 {
        let loss = cfg.passive.collapse_hp;
        p.hp = f64::max(0.0, p.hp - loss);
        d.hp_delta -= loss;
    }
    if p.hp <= 0.0 && s.death_cause.is_none() {
        s.death_cause = Some(DeathCause::Exhaustion);
    }
}

fn tick(s: &mut GameState, d: &mut TurnDeltas, is_night: bool, cfg: &Balance) {
    let weather = s.weather;
    let td = body_temp_delta(s.player.altitude, weather, is_night, s.route_secured, cfg);
    s.player.body_temp += td;
    d.temp_delta += td;

    let oxygen_flowing = s.consumables.oxygen_valve_open && s.consumables.oxygen_pct > 0.0;
    let wd = willpower_delta(s.player.altitude, s.player.turns_above_8000, is_night, weather, oxygen_flowing, cfg);
    s.player.willpower = clamp(s.player.willpower + wd, 0.0, s.player.max_willpower);
    d.willpower_delta += wd;

    if s.player.altitude >= cfg.altitude.high && s.consumables.oxygen_valve_open && s.consumables.oxygen_pct > 0.0 {
        let old = s.consumables.oxygen_pct;
        s.consumables.oxygen_pct = f64::max(0.0, s.consumables.oxygen_pct - cfg.oxygen.drain_per_turn);
        d.oxygen_delta -= old - s.consumables.oxygen_pct;
    }

    s.player.body_temp = clamp(s.player.body_temp, 0.0, cfg.body_temp.max);
    s.player.willpower = clamp(s.player.willpower, 0.0, s.player.max_willpower);

    // Hipoxia: el tiempo en altura desgasta. El oxígeno la reduce.
    if s.player.altitude >= cfg.altitude.high {
        let loss = hypoxia_rate(s.player.altitude, oxygen_flowing, weather, cfg.role_mods(&s.role).hypoxia_mult, cfg);
        if loss > 0.0 {
            s.player.hp = f64::max(0.0, s.player.hp - loss);
            d.hp_delta -= loss;
            d.hypoxia_delta -= loss;
            if s.player.hp <= 0.0 && s.death_cause.is_none() {
                s.death_cause = Some(DeathCause::Edema);
            }
        }
    }

    apply_passive_damage(s, d, cfg);

    if d.stamina_delta <= 0.0 {
        s.turns_without_stamina_recovery += 1;
    } else {
        s.turns_without_stamina_recovery = 0;
    }
    if s.route_secured > 0 {
        s.route_secured = (s.route_secured - 1).max(0);
    }
}

/// Equivalente a `game_engine.process`, pero muta el estado en sitio.
pub fn process(
    s: &mut GameState,
    action: ActionType,
    rng: &mut SplitMix64,
    cfg: &Balance,
) -> Result<(TurnDeltas, Vec<&'static str>), EngineError> {
    validate_action(s, action, cfg)?;
    let warnings = check_warnings(s, action);
    let is_night = cfg.is_night(s.turn);
    let rm = cfg.role_mods(&s.role);
    let mut d = process_action(s, action, is_night, &rm, rng, cfg);
    if action != ActionType::ToggleOxygen {
        tick(s, &mut d, is_night, cfg);
        s.last_action = Some(action);
    }
    if s.player.hp <= 0.0 {
        s.status = SessionStatus::Dead;
    } else {
        // Invariante: death_cause solo existe si el jugador murió.
        s.death_cause = None;
    }
    Ok((d, warnings))
}
