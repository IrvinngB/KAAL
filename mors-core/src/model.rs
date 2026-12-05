//! Modelos del dominio: espejo de `app/models` (enums y GameState).
//! Los números del juego viven en `balance.rs` (app/balance.toml).

use serde::{Deserialize, Serialize};

use crate::balance::Balance;

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum ActionType {
    #[serde(rename = "ADVANCE_NORMAL")]
    AdvanceNormal,
    #[serde(rename = "ADVANCE_AGGRESSIVE")]
    AdvanceAggressive,
    #[serde(rename = "SECURE_ROUTE")]
    SecureRoute,
    #[serde(rename = "CAMP")]
    Camp,
    #[serde(rename = "USE_OXYGEN")]
    UseOxygen,
    #[serde(rename = "EAT")]
    Eat,
    #[serde(rename = "DESCEND")]
    Descend,
    #[serde(rename = "REST")]
    Rest,
    #[serde(rename = "USE_FREE_HEAL")]
    UseFreeHeal,
    #[serde(rename = "TOGGLE_OXYGEN")]
    ToggleOxygen,
}

impl ActionType {
    pub fn parse(s: &str) -> Option<Self> {
        use ActionType::*;
        Some(match s {
            "ADVANCE_NORMAL" => AdvanceNormal,
            "ADVANCE_AGGRESSIVE" => AdvanceAggressive,
            "SECURE_ROUTE" => SecureRoute,
            "CAMP" => Camp,
            "USE_OXYGEN" => UseOxygen,
            "EAT" => Eat,
            "DESCEND" => Descend,
            "REST" => Rest,
            "USE_FREE_HEAL" => UseFreeHeal,
            "TOGGLE_OXYGEN" => ToggleOxygen,
            _ => return None,
        })
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum WeatherState {
    #[serde(rename = "CLEAR")]
    Clear,
    #[serde(rename = "CLOUDY")]
    Cloudy,
    #[serde(rename = "WIND")]
    Wind,
    #[serde(rename = "STORM")]
    Storm,
    #[serde(rename = "WHITEOUT")]
    Whiteout,
}

impl WeatherState {
    /// Mismo orden que el Enum de Python (importa para `random.choice`).
    pub const ALL: [WeatherState; 5] = [
        WeatherState::Clear,
        WeatherState::Cloudy,
        WeatherState::Wind,
        WeatherState::Storm,
        WeatherState::Whiteout,
    ];

    #[inline]
    pub fn is_bad(self) -> bool {
        matches!(self, WeatherState::Storm | WeatherState::Whiteout)
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum DeathCause {
    #[serde(rename = "DEAD_EXHAUSTION")]
    Exhaustion,
    #[serde(rename = "DEAD_COLD")]
    Cold,
    #[serde(rename = "DEAD_FALL")]
    Fall,
    #[serde(rename = "DEAD_STORM")]
    Storm,
    #[serde(rename = "DEAD_EDEMA")]
    Edema,
}

impl DeathCause {
    pub fn as_str(self) -> &'static str {
        match self {
            DeathCause::Exhaustion => "DEAD_EXHAUSTION",
            DeathCause::Cold => "DEAD_COLD",
            DeathCause::Fall => "DEAD_FALL",
            DeathCause::Storm => "DEAD_STORM",
            DeathCause::Edema => "DEAD_EDEMA",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum SessionStatus {
    #[serde(rename = "ALIVE")]
    Alive,
    #[serde(rename = "DEAD")]
    Dead,
    #[serde(rename = "SUMMIT")]
    Summit,
    #[serde(rename = "ABANDONED")]
    Abandoned,
}

impl SessionStatus {
    pub fn as_str(self) -> &'static str {
        match self {
            SessionStatus::Alive => "ALIVE",
            SessionStatus::Dead => "DEAD",
            SessionStatus::Summit => "SUMMIT",
            SessionStatus::Abandoned => "ABANDONED",
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
pub enum EventType {
    #[serde(rename = "DISTANT_AVALANCHE")]
    DistantAvalanche,
    #[serde(rename = "HALLUCINATION")]
    Hallucination,
    #[serde(rename = "WIND_GUST")]
    WindGust,
    #[serde(rename = "O2_REGULATOR_FAIL")]
    O2RegulatorFail,
    #[serde(rename = "FROSTBITE")]
    Frostbite,
    #[serde(rename = "PULMONARY_EDEMA")]
    PulmonaryEdema,
    #[serde(rename = "TENT_COLLAPSE")]
    TentCollapse,
    #[serde(rename = "PARTNER_VISION")]
    PartnerVision,
    #[serde(rename = "EQUIPMENT_DROP")]
    EquipmentDrop,
    #[serde(rename = "SECOND_WIND")]
    SecondWind,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct PlayerStats {
    pub hp: f64,
    pub stamina: f64,
    pub body_temp: f64,
    pub willpower: f64,
    pub altitude: f64,
    pub max_altitude_reached: f64,
    pub turns_above_8000: i64,
    pub entered_death_zone: bool,
    pub consecutive_aggressive_actions: i64,
    pub max_hp: f64,
    pub max_stamina: f64,
    pub max_willpower: f64,
    pub entered_high_altitude: bool,
}

impl Default for PlayerStats {
    fn default() -> Self {
        let b = Balance::builtin();
        Self {
            hp: b.start.hp,
            stamina: b.start.stamina,
            body_temp: b.start.body_temp,
            willpower: b.start.willpower,
            altitude: b.altitude.start,
            max_altitude_reached: b.altitude.start,
            turns_above_8000: 0,
            entered_death_zone: false,
            consecutive_aggressive_actions: 0,
            max_hp: b.start.hp,
            max_stamina: b.start.stamina,
            max_willpower: b.start.willpower,
            entered_high_altitude: false,
        }
    }
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct Consumables {
    pub food_rations: i64,
    pub gas_canisters: i64,
    pub oxygen_tanks: i64,
    pub rope_sections: i64,
    pub oxygen_pct: f64,
    pub oxygen_valve_open: bool,
}

impl Default for Consumables {
    fn default() -> Self {
        let b = Balance::builtin();
        Self {
            food_rations: b.start.food_rations,
            gas_canisters: b.start.gas_canisters,
            oxygen_tanks: b.start.oxygen_tanks,
            rope_sections: b.start.rope_sections,
            oxygen_pct: b.start.oxygen_pct,
            oxygen_valve_open: false,
        }
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Serialize, Deserialize)]
pub struct ForecastSlot {
    pub weather: WeatherState,
    pub reliability: f64,
}

/// Solo los campos que afectan la mecánica (sin session_id, fechas ni narrativa).
#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
#[serde(default)]
pub struct GameState {
    pub status: SessionStatus,
    pub turn: i64,
    pub player: PlayerStats,
    pub consumables: Consumables,
    pub weather: WeatherState,
    pub weather_forecast: WeatherState,
    pub forecast_reliability: f64,
    pub route_secured: i64,
    pub death_cause: Option<DeathCause>,
    pub turns_without_stamina_recovery: i64,
    pub role: String,
    pub free_heal_used: bool,
    pub last_action: Option<ActionType>,
    pub last_event_type: Option<EventType>,
    pub forecast_window: Vec<ForecastSlot>,
    /// Clima real de los próximos turnos (oculto al jugador)
    pub weather_queue: Vec<WeatherState>,
}

impl Default for GameState {
    fn default() -> Self {
        Self {
            status: SessionStatus::Alive,
            turn: 0,
            player: PlayerStats::default(),
            consumables: Consumables::default(),
            weather: WeatherState::Clear,
            weather_forecast: WeatherState::Clear,
            forecast_reliability: 1.0,
            route_secured: 0,
            death_cause: None,
            turns_without_stamina_recovery: 0,
            role: String::new(),
            free_heal_used: false,
            last_action: None,
            last_event_type: None,
            forecast_window: Vec::new(),
            weather_queue: Vec::new(),
        }
    }
}

#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct TurnDeltas {
    pub hp_delta: f64,
    pub stamina_delta: f64,
    pub temp_delta: f64,
    pub willpower_delta: f64,
    pub altitude_delta: f64,
    pub oxygen_delta: f64,
    pub route_secured_delta: i64,
    pub hypoxia_delta: f64,
}
