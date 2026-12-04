//! Port 1:1 de `app/core/game_engine.py`.
//!
//! El orden de las operaciones de punto flotante se respeta a propósito para
//! que el resultado sea bit a bit igual al de Python.

use crate::model::*;
use crate::rng::SplitMix64;
use WeatherState::*;

pub const SUMMIT_ALTITUDE: f64 = 8611.0;
pub const DEATH_ZONE: f64 = 8000.0;
pub const STARTING_ALTITUDE: f64 = 5200.0;
pub const BASE_STAMINA_COST: f64 = 12.0;
pub const AGGRESSIVE_ALTITUDE_GAIN: f64 = 280.0;
pub const NORMAL_ALTITUDE_GAIN: f64 = 150.0;
pub const DESCENT_ALTITUDE: f64 = 200.0;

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

#[derive(Debug, Clone, Copy)]
pub struct RoleModifiers {
    pub stamina_cost_multiplier: f64,
    pub fall_chance_multiplier: f64,
    pub altitude_threshold: f64,
    pub altitude_stamina_discount: f64,
    pub free_heal_amount: f64,
}

impl Default for RoleModifiers {
    fn default() -> Self {
        Self {
            stamina_cost_multiplier: 1.0,
            fall_chance_multiplier: 1.0,
            altitude_threshold: 0.0,
            altitude_stamina_discount: 1.0,
            free_heal_amount: 0.0,
        }
    }
}

fn is_medico(state: &GameState) -> bool {
    matches!(role(&state.role).map(|r| r.ability), Some(Ability::MedicoFreeHeal { .. }))
}

pub fn validate_action(state: &GameState, action: ActionType) -> Result<(), EngineError> {
    use ActionType::*;
    match action {
        Eat if state.consumables.food_rations <= 0 => return Err(EngineError::NoFood),
        UseOxygen if state.consumables.oxygen_tanks <= 0 => return Err(EngineError::NoOxygen),
        SecureRoute if state.consumables.rope_sections <= 0 => return Err(EngineError::NoRope),
        UseFreeHeal => {
            if !is_medico(state) {
                return Err(EngineError::NoHealAbility);
            }
            if state.free_heal_used {
                return Err(EngineError::HealAlreadyUsed);
            }
        }
        AdvanceNormal | AdvanceAggressive
            if state.weather == Whiteout && state.consumables.rope_sections == 0 =>
        {
            return Err(EngineError::WhiteoutNoRope)
        }
        _ => {}
    }
    Ok(())
}

pub fn check_warnings(state: &GameState, action: ActionType) -> Vec<&'static str> {
    let mut w = Vec::new();
    if action == ActionType::Camp && state.weather.is_bad() && state.consumables.gas_canisters <= 0 {
        w.push("Acampar sin gas en esta tormenta puede ser letal. Tu carpa no resistirá el frío extremo sin calefacción.");
    }
    w
}

#[inline]
fn oxygen_mod(oxygen_pct: f64, altitude: f64, valve_open: bool) -> f64 {
    if valve_open && oxygen_pct > 0.0 {
        return 0.75;
    }
    let base = if oxygen_pct > 50.0 {
        0.8
    } else if oxygen_pct < 30.0 {
        1.4
    } else {
        1.0
    };
    if altitude >= 7000.0 {
        base * 1.3
    } else {
        base
    }
}

#[inline]
fn willpower_penalty(wp: f64) -> f64 {
    if wp >= 30.0 {
        1.0
    } else if wp >= 20.0 {
        1.05
    } else if wp >= 10.0 {
        1.15
    } else {
        1.25
    }
}

#[inline]
fn stamina_cost(altitude: f64, weather: WeatherState, oxygen_pct: f64, willpower: f64, valve_open: bool, mult: f64) -> f64 {
    let altitude_factor = 1.0 + (altitude / 8000.0).powf(2.0);
    BASE_STAMINA_COST
        * altitude_factor
        * weather.modifier()
        * oxygen_mod(oxygen_pct, altitude, valve_open)
        * willpower_penalty(willpower)
        * mult
}

#[inline]
fn body_temp_delta(altitude: f64, weather: WeatherState, is_night: bool, route_secured: i64) -> f64 {
    let base_drop = 0.05;
    let altitude_factor = (altitude - STARTING_ALTITUDE) / 1000.0;
    let weather_factor = weather.modifier() - 1.0;
    let night_factor = if is_night { 0.15 } else { 0.0 };
    let secured_reduction = f64::min(0.08, route_secured as f64 * 0.015);
    let delta = -(base_drop + altitude_factor * 0.03 + weather_factor * 0.08 + night_factor - secured_reduction);
    delta.max(-4.0)
}

#[inline]
fn willpower_delta(altitude: f64, turns_above_8000: i64, is_night: bool, weather: WeatherState, oxygen_flowing: bool) -> f64 {
    let base = 0.5;
    let altitude_factor = (altitude - STARTING_ALTITUDE) / 1000.0;
    let night_factor = if is_night { 0.3 } else { 0.0 };
    let mut alt_penalty = altitude_factor * 0.1;
    let mut dz_penalty = turns_above_8000 as f64 * 0.15;
    if oxygen_flowing {
        alt_penalty *= 0.5;
        dz_penalty *= 0.5;
    }
    let mut delta = -(base + alt_penalty + night_factor + dz_penalty);
    if weather == Whiteout {
        delta -= 1.0;
    }
    delta.max(-15.0)
}

#[inline]
fn camp_stamina_recovery(weather: WeatherState, is_night: bool) -> f64 {
    let mut r = match weather {
        Clear => 40.0,
        Storm | Whiteout => 15.0,
        _ => 30.0,
    };
    if is_night {
        r *= 0.85;
    }
    r
}

#[inline]
fn camp_temp_recovery(has_gas: bool, weather: WeatherState) -> f64 {
    let mut base = 3.0;
    if has_gas {
        base += 2.0;
    }
    if weather.is_bad() {
        base -= 1.0;
    }
    f64::max(base, 1.0)
}

#[inline]
fn eat_stamina_recovery(altitude: f64) -> f64 {
    if altitude >= DEATH_ZONE {
        10.0
    } else if altitude >= 7000.0 {
        15.0
    } else {
        20.0
    }
}

#[inline]
fn clamp(v: f64, lo: f64, hi: f64) -> f64 {
    f64::max(lo, f64::min(hi, v))
}

pub fn build_role_modifiers(state: &GameState) -> RoleModifiers {
    let Some(r) = role(&state.role) else {
        return RoleModifiers::default();
    };
    let mut m = RoleModifiers { stamina_cost_multiplier: r.stamina_cost_multiplier, ..Default::default() };
    match r.ability {
        Ability::SherpaFallResistance { fall_chance_multiplier } => m.fall_chance_multiplier = fall_chance_multiplier,
        Ability::TecnicoAltitudeDiscount { altitude_threshold, stamina_discount } => {
            m.altitude_threshold = altitude_threshold;
            m.altitude_stamina_discount = stamina_discount;
        }
        Ability::MedicoFreeHeal { free_heal_amount, .. } => m.free_heal_amount = free_heal_amount,
        _ => {}
    }
    m
}

fn process_action(s: &mut GameState, action: ActionType, is_night: bool, rm: &RoleModifiers, rng: &mut SplitMix64) -> TurnDeltas {
    use ActionType::*;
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
    let weather_mod = weather.modifier();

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
    );
    let night_mult = if is_night { 1.3 } else { 1.0 };

    match action {
        AdvanceNormal => {
            if weather == Whiteout && s.consumables.rope_sections == 0 {
                d.stamina_delta = 5.0;
                d.willpower_delta = -5.0;
            } else {
                d.altitude_delta = NORMAL_ALTITUDE_GAIN;
                d.stamina_delta = -(cost * 1.0 * night_mult);
            }
        }
        AdvanceAggressive => {
            if weather == Whiteout && s.consumables.rope_sections == 0 {
                d.stamina_delta = 5.0;
                d.willpower_delta = -8.0;
            } else {
                d.altitude_delta = AGGRESSIVE_ALTITUDE_GAIN;
                d.stamina_delta = -(cost * 1.8 * night_mult);

                s.player.consecutive_aggressive_actions += 1;
                let consecutive_penalty = s.player.consecutive_aggressive_actions as f64 * 0.08;
                let mut fall_chance =
                    0.05 + (f64::max(0.0, (100.0 - s.player.stamina) / 100.0 * 0.3) + consecutive_penalty) * weather_mod;
                fall_chance *= 1.0 - f64::min(0.3, s.route_secured as f64 * 0.1);
                fall_chance *= rm.fall_chance_multiplier;
                if rng.random() < fall_chance {
                    let fall_damage = 20.0 + rng.uniform(0.0, 15.0);
                    d.hp_delta = -fall_damage;
                }
            }
        }
        SecureRoute => {
            if s.consumables.rope_sections > 0 {
                s.consumables.rope_sections -= 1;
                s.route_secured += 3;
                d.route_secured_delta = 3;
                d.stamina_delta = -cost * 0.6;
            } else {
                d.stamina_delta = -cost * 0.3;
            }
        }
        Camp => {
            d.stamina_delta = camp_stamina_recovery(weather, is_night);
            let has_gas = s.consumables.gas_canisters > 0;
            if weather.is_bad() && !has_gas {
                d.stamina_delta = 0.0;
                d.temp_delta = -4.0;
                d.hp_delta = -25.0;
                d.willpower_delta = -15.0;
                s.death_cause = Some(DeathCause::Storm);
            } else {
                if s.consumables.food_rations > 0 {
                    s.consumables.food_rations -= 1;
                    d.willpower_delta = 8.0;
                } else {
                    d.willpower_delta = 2.0;
                }
                if has_gas {
                    s.consumables.gas_canisters -= 1;
                }
                d.temp_delta = camp_temp_recovery(has_gas, weather);
            }
        }
        ToggleOxygen => unreachable!("se resuelve antes del match"),
        UseOxygen => {
            if s.consumables.oxygen_tanks > 0 {
                s.consumables.oxygen_tanks -= 1;
                s.consumables.oxygen_pct = f64::min(100.0, s.consumables.oxygen_pct + 30.0);
                d.oxygen_delta = 30.0;
                d.willpower_delta = 10.0;
            }
        }
        Eat => {
            if s.consumables.food_rations > 0 {
                s.consumables.food_rations -= 1;
                d.stamina_delta = eat_stamina_recovery(s.player.altitude);
                d.willpower_delta = 5.0;
            }
        }
        Descend => {
            d.altitude_delta = -DESCENT_ALTITUDE;
            d.stamina_delta = -(cost * 0.3);
            d.temp_delta = 0.5;
            d.willpower_delta = -2.0;
        }
        Rest => {
            d.stamina_delta = 10.0;
            d.temp_delta = 0.3;
            d.willpower_delta = -3.0;
        }
        UseFreeHeal => {
            if rm.free_heal_amount > 0.0 && !s.free_heal_used {
                d.hp_delta = rm.free_heal_amount;
                s.free_heal_used = true;
            }
        }
    }

    let p = &mut s.player;
    p.stamina = clamp(p.stamina + d.stamina_delta, 0.0, 100.0);

    if d.hp_delta != 0.0 {
        p.hp = clamp(p.hp + d.hp_delta, 0.0, 100.0);
        if action == AdvanceAggressive && p.hp <= 0.0 && s.death_cause.is_none() {
            s.death_cause = Some(DeathCause::Fall);
        }
    }
    if d.temp_delta != 0.0 {
        p.body_temp = clamp(p.body_temp + d.temp_delta, 0.0, 38.0);
    }
    if d.willpower_delta != 0.0 {
        p.willpower = clamp(p.willpower + d.willpower_delta, 0.0, 100.0);
    }

    p.altitude = f64::max(0.0, p.altitude + d.altitude_delta);
    if p.altitude > p.max_altitude_reached {
        p.max_altitude_reached = p.altitude;
    }
    if p.altitude >= SUMMIT_ALTITUDE && p.hp > 0.0 {
        s.status = SessionStatus::Summit;
    }
    if p.altitude >= DEATH_ZONE {
        if !p.entered_death_zone {
            d.willpower_delta += 15.0;
            p.willpower = f64::min(100.0, p.willpower + 15.0);
            p.entered_death_zone = true;
        }
        p.turns_above_8000 += 1;
    }
    d
}

fn apply_passive_damage(s: &mut GameState, d: &mut TurnDeltas) {
    let p = &mut s.player;
    if p.body_temp < 35.0 {
        let loss = (35.0 - p.body_temp) * 2.0;
        p.hp = f64::max(0.0, p.hp - loss);
        d.hp_delta -= loss;
        if p.hp <= 0.0 && s.death_cause.is_none() {
            s.death_cause = Some(DeathCause::Cold);
        }
    }
    if p.stamina <= 0.0 {
        p.hp = f64::max(0.0, p.hp - 5.0);
        d.hp_delta -= 5.0;
        if p.hp <= 0.0 && s.death_cause.is_none() {
            s.death_cause = Some(DeathCause::Exhaustion);
        }
    }
    if p.willpower <= 0.0 && p.stamina <= 0.0 {
        p.hp = f64::max(0.0, p.hp - 2.5);
        d.hp_delta -= 2.5;
    }
    if p.hp <= 0.0 && s.death_cause.is_none() {
        s.death_cause = Some(DeathCause::Exhaustion);
    }
}

fn tick(s: &mut GameState, d: &mut TurnDeltas, is_night: bool) {
    let weather = s.weather;
    let td = body_temp_delta(s.player.altitude, weather, is_night, s.route_secured);
    s.player.body_temp += td;
    d.temp_delta += td;

    let oxygen_flowing = s.consumables.oxygen_valve_open && s.consumables.oxygen_pct > 0.0;
    let wd = willpower_delta(s.player.altitude, s.player.turns_above_8000, is_night, weather, oxygen_flowing);
    s.player.willpower = clamp(s.player.willpower + wd, 0.0, 100.0);
    d.willpower_delta += wd;

    if s.player.altitude >= 7000.0 && s.consumables.oxygen_valve_open && s.consumables.oxygen_pct > 0.0 {
        let old = s.consumables.oxygen_pct;
        s.consumables.oxygen_pct = f64::max(0.0, s.consumables.oxygen_pct - 5.0);
        d.oxygen_delta -= old - s.consumables.oxygen_pct;
    }

    s.player.body_temp = clamp(s.player.body_temp, 0.0, 38.0);
    s.player.willpower = clamp(s.player.willpower, 0.0, 100.0);

    apply_passive_damage(s, d);

    if d.stamina_delta <= 0.0 {
        s.turns_without_stamina_recovery += 1;
    } else {
        s.turns_without_stamina_recovery = 0;
    }
    if s.route_secured > 0 {
        s.route_secured = (s.route_secured - 1).max(0);
    }
}

/// Equivalente a `game_engine.process`, pero muta el estado en sitio
/// (Python hace `model_copy(deep=True)`; aquí el llamador decide si clona).
pub fn process(
    s: &mut GameState,
    action: ActionType,
    rng: &mut SplitMix64,
) -> Result<(TurnDeltas, Vec<&'static str>), EngineError> {
    validate_action(s, action)?;
    let warnings = check_warnings(s, action);
    let is_night = s.turn % 24 >= 12;
    let rm = build_role_modifiers(s);
    let mut d = process_action(s, action, is_night, &rm, rng);
    if action != ActionType::ToggleOxygen {
        tick(s, &mut d, is_night);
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
