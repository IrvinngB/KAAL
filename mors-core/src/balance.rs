//! Balance del juego: el mismo `mors-backend/app/balance.toml` que usa Python.
//!
//! - `Balance::builtin()`: el archivo incluido al compilar.
//! - `Balance::from_toml(..)` / `Balance::from_raw(..)`: variantes en tiempo de
//!   ejecución (laboratorio de balance). Python valida el esquema; aquí solo se
//!   deserializa y se pasa a arreglos fijos para que el motor no busque en mapas.

use std::collections::HashMap;
use std::sync::OnceLock;

use serde::Deserialize;

use crate::model::{EventType, WeatherState};

const BUILTIN_TOML: &str = include_str!("../../mors-backend/app/balance.toml");

// ---------------------------------------------------------------------------
// Esquema tal cual el TOML
// ---------------------------------------------------------------------------
#[derive(Debug, Clone, Deserialize)]
pub struct TimeCfg {
    pub day_length: i64,
    pub night_starts: i64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct StartCfg {
    pub hp: f64,
    pub stamina: f64,
    pub body_temp: f64,
    pub willpower: f64,
    pub food_rations: i64,
    pub gas_canisters: i64,
    pub oxygen_tanks: i64,
    pub rope_sections: i64,
    pub oxygen_pct: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct AltitudeCfg {
    pub start: f64,
    pub summit: f64,
    pub death_zone: f64,
    pub high: f64,
    pub stamina_scale: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct StaminaCfg {
    pub base_cost: f64,
    pub night_multiplier: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct OxygenCfg {
    pub valve_open_mod: f64,
    pub high_pct: f64,
    pub high_pct_mod: f64,
    pub low_pct: f64,
    pub low_pct_mod: f64,
    pub high_altitude_mult: f64,
    pub drain_per_turn: f64,
    pub tank_refill: f64,
    pub tank_willpower: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct WillpowerCfg {
    pub penalty_tiers: Vec<(f64, f64)>,
    pub penalty_floor: f64,
    pub decay_base: f64,
    pub decay_per_km: f64,
    pub decay_night: f64,
    pub decay_per_death_zone_turn: f64,
    pub decay_oxygen_factor: f64,
    pub decay_whiteout: f64,
    pub decay_max: f64,
    pub death_zone_bonus: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct BodyTempCfg {
    pub max: f64,
    pub drop_base: f64,
    pub drop_per_km: f64,
    pub drop_per_weather: f64,
    pub drop_night: f64,
    pub route_reduction_per_turn: f64,
    pub route_reduction_max: f64,
    pub drop_max: f64,
    pub hypothermia_threshold: f64,
    pub hypothermia_hp_per_degree: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct HypoxiaCfg {
    pub hp_per_turn_high: f64,
    pub hp_per_turn_death_zone: f64,
    pub oxygen_factor: f64,
    pub bad_weather_mult: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct PassiveCfg {
    pub exhaustion_hp: f64,
    pub collapse_hp: f64,
}

fn one() -> f64 {
    1.0
}

#[derive(Debug, Clone, Deserialize)]
pub struct AdvanceCfg {
    pub altitude_gain: f64,
    pub stamina_mult: f64,
    pub blocked_stamina: f64,
    pub blocked_willpower: f64,
    #[serde(default = "one")]
    pub fixed_rope_stamina_mult: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct FallCfg {
    pub base_chance: f64,
    pub exhaustion_factor: f64,
    pub consecutive_penalty: f64,
    pub fixed_rope_mult: f64,
    pub damage_min: f64,
    pub damage_range: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct SecureRouteCfg {
    pub route_turns: i64,
    pub stamina_mult: f64,
    pub no_rope_stamina_mult: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct CampCfg {
    pub recovery_default: f64,
    pub recovery_clear: f64,
    pub recovery_bad_weather: f64,
    pub recovery_night_mult: f64,
    pub willpower_with_food: f64,
    pub willpower_without_food: f64,
    pub recovery_without_food_mult: f64,
    pub temp_base: f64,
    pub temp_gas_bonus: f64,
    pub temp_bad_weather_penalty: f64,
    pub temp_min: f64,
    pub lethal_temp: f64,
    pub lethal_hp: f64,
    pub lethal_willpower: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct EatCfg {
    pub recovery_low: f64,
    pub recovery_high: f64,
    pub recovery_death_zone: f64,
    pub willpower: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct DescendCfg {
    pub altitude_loss: f64,
    pub stamina_mult: f64,
    pub temp: f64,
    pub willpower: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct RestCfg {
    pub stamina: f64,
    pub temp: f64,
    pub willpower: f64,
}

#[derive(Debug, Clone, Deserialize)]
pub struct ActionsCfg {
    pub advance_normal: AdvanceCfg,
    pub advance_aggressive: AdvanceCfg,
    pub fall: FallCfg,
    pub secure_route: SecureRouteCfg,
    pub camp: CampCfg,
    pub eat: EatCfg,
    pub descend: DescendCfg,
    pub rest: RestCfg,
}

#[derive(Debug, Clone, Deserialize)]
pub struct ForecastCfg {
    pub window: usize,
    pub reliability_decay: f64,
    pub penalty_death_zone: f64,
    pub penalty_high: f64,
    pub penalty_night: f64,
    pub penalty_bad_weather: f64,
}

#[derive(Debug, Clone, Deserialize)]
struct RawWeather {
    modifiers: HashMap<String, f64>,
    transitions: HashMap<String, Vec<f64>>,
    forecast: ForecastCfg,
}

#[derive(Debug, Clone, Copy, Default, Deserialize, PartialEq)]
#[serde(default)]
pub struct EffectCfg {
    pub hp_delta: f64,
    pub stamina_delta: f64,
    pub temp_delta: f64,
    pub willpower_delta: f64,
    pub oxygen_delta: f64,
    pub rope_delta: i64,
}

#[derive(Debug, Clone, Deserialize)]
struct RawWeights {
    death_zone: HashMap<String, f64>,
    normal: HashMap<String, f64>,
}

#[derive(Debug, Clone, Deserialize)]
struct RawEvents {
    base_chance: f64,
    per_death_zone_turn: f64,
    low_willpower_threshold: f64,
    low_willpower_bonus: f64,
    max_chance: f64,
    second_wind_chance: f64,
    second_wind_min_turns: i64,
    frostbite_temp_threshold: f64,
    weights: RawWeights,
    effects: HashMap<String, EffectCfg>,
}

#[derive(Debug, Clone, Deserialize)]
pub struct RoleCfg {
    pub hp_delta: f64,
    pub stamina_delta: f64,
    pub willpower_delta: f64,
    pub stamina_cost_multiplier: f64,
    pub starting_equipment: HashMap<String, i64>,
    pub special_ability: String,
    pub ability_params: HashMap<String, f64>,
}

/// El TOML completo, sin procesar.
#[derive(Debug, Clone, Deserialize)]
pub struct RawBalance {
    time: TimeCfg,
    start: StartCfg,
    altitude: AltitudeCfg,
    stamina: StaminaCfg,
    oxygen: OxygenCfg,
    willpower: WillpowerCfg,
    body_temp: BodyTempCfg,
    hypoxia: HypoxiaCfg,
    passive: PassiveCfg,
    actions: ActionsCfg,
    weather: RawWeather,
    events: RawEvents,
    roles: HashMap<String, RoleCfg>,
}

// ---------------------------------------------------------------------------
// Forma lista para el motor
// ---------------------------------------------------------------------------
#[derive(Debug, Clone, Copy, PartialEq)]
pub struct RoleModifiers {
    pub stamina_cost_multiplier: f64,
    pub fall_chance_multiplier: f64,
    pub altitude_threshold: f64,
    pub altitude_stamina_discount: f64,
    pub free_heal_amount: f64,
    pub forecast_reliability_bonus: f64,
    pub forecast_window_bonus: usize,
    pub hp_event_mitigation: f64,
    pub hypoxia_mult: f64,
}

impl Default for RoleModifiers {
    fn default() -> Self {
        Self {
            stamina_cost_multiplier: 1.0,
            fall_chance_multiplier: 1.0,
            altitude_threshold: 0.0,
            altitude_stamina_discount: 1.0,
            free_heal_amount: 0.0,
            forecast_reliability_bonus: 0.0,
            forecast_window_bonus: 0,
            hp_event_mitigation: 0.0,
            hypoxia_mult: 1.0,
        }
    }
}

#[derive(Debug, Clone)]
pub struct Role {
    pub id: String,
    pub hp_delta: f64,
    pub stamina_delta: f64,
    pub willpower_delta: f64,
    /// (food, gas, oxygen_tanks, rope)
    pub equipment: (i64, i64, i64, i64),
    pub is_medico: bool,
    pub mods: RoleModifiers,
}

#[derive(Debug, Clone)]
pub struct EventsCfg {
    pub base_chance: f64,
    pub per_death_zone_turn: f64,
    pub low_willpower_threshold: f64,
    pub low_willpower_bonus: f64,
    pub max_chance: f64,
    pub second_wind_chance: f64,
    pub second_wind_min_turns: i64,
    pub frostbite_temp_threshold: f64,
    /// Indexado por `EventType as usize`
    pub weight_death_zone: [f64; 10],
    pub weight_normal: [f64; 10],
    pub effects: [EffectCfg; 10],
}

#[derive(Debug, Clone)]
pub struct Balance {
    pub time: TimeCfg,
    pub start: StartCfg,
    pub altitude: AltitudeCfg,
    pub stamina: StaminaCfg,
    pub oxygen: OxygenCfg,
    pub willpower: WillpowerCfg,
    pub body_temp: BodyTempCfg,
    pub hypoxia: HypoxiaCfg,
    pub passive: PassiveCfg,
    pub actions: ActionsCfg,
    /// Indexado por `WeatherState as usize`
    pub weather_modifiers: [f64; 5],
    pub weather_transitions: [[f64; 5]; 5],
    pub forecast: ForecastCfg,
    pub events: EventsCfg,
    pub roles: Vec<Role>,
}

const WEATHER_NAMES: [&str; 5] = ["CLEAR", "CLOUDY", "WIND", "STORM", "WHITEOUT"];
pub const EVENT_NAMES: [&str; 10] = [
    "DISTANT_AVALANCHE",
    "HALLUCINATION",
    "WIND_GUST",
    "O2_REGULATOR_FAIL",
    "FROSTBITE",
    "PULMONARY_EDEMA",
    "TENT_COLLAPSE",
    "PARTNER_VISION",
    "EQUIPMENT_DROP",
    "SECOND_WIND",
];

fn get(map: &HashMap<String, f64>, key: &str, ctx: &str) -> Result<f64, String> {
    map.get(key).copied().ok_or_else(|| format!("falta {ctx}.{key}"))
}

impl Balance {
    /// El balance incluido al compilar (parseado una sola vez).
    pub fn builtin() -> &'static Balance {
        static CELL: OnceLock<Balance> = OnceLock::new();
        CELL.get_or_init(|| Balance::from_toml(BUILTIN_TOML).expect("balance.toml inválido"))
    }

    pub fn from_toml(text: &str) -> Result<Balance, String> {
        let raw: RawBalance = toml::from_str(text).map_err(|e| e.to_string())?;
        Balance::from_raw(raw)
    }

    pub fn from_raw(raw: RawBalance) -> Result<Balance, String> {
        let mut weather_modifiers = [0.0; 5];
        let mut weather_transitions = [[0.0; 5]; 5];
        for (i, name) in WEATHER_NAMES.iter().enumerate() {
            weather_modifiers[i] = get(&raw.weather.modifiers, name, "weather.modifiers")?;
            let row = raw
                .weather
                .transitions
                .get(*name)
                .ok_or_else(|| format!("falta weather.transitions.{name}"))?;
            if row.len() != 5 {
                return Err(format!("weather.transitions.{name} debe tener 5 valores"));
            }
            weather_transitions[i].copy_from_slice(row);
        }

        let mut weight_death_zone = [0.0; 10];
        let mut weight_normal = [0.0; 10];
        let mut effects = [EffectCfg::default(); 10];
        for (i, name) in EVENT_NAMES.iter().enumerate() {
            weight_death_zone[i] = raw.events.weights.death_zone.get(*name).copied().unwrap_or(0.0);
            weight_normal[i] = raw.events.weights.normal.get(*name).copied().unwrap_or(0.0);
            effects[i] = *raw.events.effects.get(*name).ok_or_else(|| format!("falta events.effects.{name}"))?;
        }
        let e = raw.events;
        let events = EventsCfg {
            base_chance: e.base_chance,
            per_death_zone_turn: e.per_death_zone_turn,
            low_willpower_threshold: e.low_willpower_threshold,
            low_willpower_bonus: e.low_willpower_bonus,
            max_chance: e.max_chance,
            second_wind_chance: e.second_wind_chance,
            second_wind_min_turns: e.second_wind_min_turns,
            frostbite_temp_threshold: e.frostbite_temp_threshold,
            weight_death_zone,
            weight_normal,
            effects,
        };

        let mut roles: Vec<Role> = Vec::with_capacity(raw.roles.len());
        for (id, r) in raw.roles {
            let mut mods = RoleModifiers { stamina_cost_multiplier: r.stamina_cost_multiplier, ..Default::default() };
            let p = |k: &str, d: f64| r.ability_params.get(k).copied().unwrap_or(d);
            match r.special_ability.as_str() {
                "sherpa_fall_resistance" => mods.fall_chance_multiplier = p("fall_chance_multiplier", 1.0),
                "tecnico_altitude_discount" => {
                    mods.altitude_threshold = p("altitude_threshold", 0.0);
                    mods.altitude_stamina_discount = p("stamina_discount", 1.0);
                }
                "medico_free_heal" => {
                    mods.free_heal_amount = p("free_heal_amount", 0.0);
                    mods.hp_event_mitigation = p("hp_event_mitigation", 0.0);
                }
                "investigator_forecast" => {
                    mods.forecast_reliability_bonus = p("forecast_reliability_bonus", 0.0);
                    mods.forecast_window_bonus = p("forecast_window_bonus", 0.0) as usize;
                    mods.hypoxia_mult = p("hypoxia_mult", 1.0);
                }
                "none" => {}
                other => return Err(format!("habilidad desconocida en roles.{id}: {other}")),
            }
            let eq = |k: &str| r.starting_equipment.get(k).copied().unwrap_or(0);
            roles.push(Role {
                hp_delta: r.hp_delta,
                stamina_delta: r.stamina_delta,
                willpower_delta: r.willpower_delta,
                equipment: (eq("food_rations"), eq("gas_canisters"), eq("oxygen_tanks"), eq("rope_sections")),
                is_medico: r.special_ability == "medico_free_heal",
                mods,
                id,
            });
        }

        Ok(Balance {
            time: raw.time,
            start: raw.start,
            altitude: raw.altitude,
            stamina: raw.stamina,
            oxygen: raw.oxygen,
            willpower: raw.willpower,
            body_temp: raw.body_temp,
            hypoxia: raw.hypoxia,
            passive: raw.passive,
            actions: raw.actions,
            weather_modifiers,
            weather_transitions,
            forecast: raw.weather.forecast,
            events,
            roles,
        })
    }

    #[inline]
    pub fn role(&self, id: &str) -> Option<&Role> {
        if id.is_empty() {
            return None;
        }
        self.roles.iter().find(|r| r.id == id)
    }

    #[inline]
    pub fn role_mods(&self, id: &str) -> RoleModifiers {
        self.role(id).map(|r| r.mods).unwrap_or_default()
    }

    #[inline]
    pub fn weather_mod(&self, w: WeatherState) -> f64 {
        self.weather_modifiers[w as usize]
    }

    #[inline]
    pub fn is_night(&self, turn: i64) -> bool {
        turn % self.time.day_length >= self.time.night_starts
    }

    #[inline]
    pub fn effect(&self, e: EventType) -> EffectCfg {
        self.events.effects[e as usize]
    }
}
