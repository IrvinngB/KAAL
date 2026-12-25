export type WeatherState = 'CLEAR' | 'CLOUDY' | 'WIND' | 'STORM' | 'WHITEOUT'
export type SessionStatus = 'ALIVE' | 'DEAD' | 'SUMMIT' | 'ABANDONED'
export type ActionType =
  | 'ADVANCE_NORMAL'
  | 'ADVANCE_AGGRESSIVE'
  | 'SECURE_ROUTE'
  | 'CAMP'
  | 'USE_OXYGEN'
  | 'EAT'
  | 'DESCEND'
  | 'REST'
  | 'USE_FREE_HEAL'
  | 'TOGGLE_OXYGEN'

export interface RoleDefinition {
  id: string
  display_name: string
  difficulty: 'Easy' | 'Medium' | 'Normal' | 'Hard'
  hp_delta: number
  stamina_delta: number
  willpower_delta: number
  stamina_cost_multiplier: number
  starting_equipment: Record<string, number>
  special_ability: string
  ability_params: Record<string, unknown>
  description: string
}

export interface PlayerStats {
  hp: number
  stamina: number
  body_temp: number
  willpower: number
  altitude: number
  max_altitude_reached: number
  turns_above_8000: number
  entered_death_zone: boolean
  consecutive_aggressive_actions: number
  /** Máximos del jugador: 100 + bonus del rol */
  max_hp: number
  max_stamina: number
  max_willpower: number
  entered_high_altitude: boolean
}

export interface ForecastSlot {
  weather: WeatherState
  /** 0..1 — baja cuanto más lejos está el turno */
  reliability: number
}


export interface Consumables {
  food_rations: number
  gas_canisters: number
  oxygen_tanks: number
  rope_sections: number
  oxygen_pct: number
  oxygen_valve_open: boolean
}

export interface GameState {
  session_id: string
  status: SessionStatus
  turn: number
  player: PlayerStats
  consumables: Consumables
  weather: WeatherState
  weather_forecast: WeatherState
  forecast_reliability: number
  route_secured: number
  death_cause: string | null
  narrative_log: string[]
  created_at: string
  updated_at: string
  role: string
  free_heal_used: boolean
  /** Pronóstico de los próximos turnos (3, o 5 para el Investigador) */
  forecast_window: ForecastSlot[]
  /** HP que se perderán por hipoxia el próximo turno en las condiciones actuales */
  hypoxia_per_turn: number
  rng_step: number
}

/** Lo que el backend calcula para cada acción: la fuente de verdad de costos y riesgos */
export interface ActionPreview {
  available: boolean
  reason: string | null
  stamina_delta: number
  hp_delta: number
  hypoxia_delta: number
  altitude_delta: number
  fall_chance: number | null
  fixed_ropes: boolean
  ends_turn: boolean
}

export type ActionPreviews = Partial<Record<ActionType, ActionPreview>>

export interface RoleCatalogEntry {
  id: string
  display_name: string
  difficulty: 'Easy' | 'Medium' | 'Normal' | 'Hard'
  description: string
  max_hp: number
  max_stamina: number
  max_willpower: number
  stamina_cost_multiplier: number
  equipment: {
    food_rations: number
    gas_canisters: number
    oxygen_tanks: number
    rope_sections: number
  }
  ability: string
}

/** Números del juego para la guía (GET /game/rules). */
export interface GameRules {
  altitude: { start: number; high: number; death_zone: number; summit: number }
  night: { starts: number; day_length: number; stamina_multiplier: number }
  advance_gain: number
  aggressive: { gain: number; stamina_multiplier: number; damage_min: number; damage_max: number }
  fixed_ropes: { advances: number; risk_multiplier: number; stamina_multiplier: number }
  descend_loss: number
  camp: { clear: number; default: number; bad_weather: number; without_food_multiplier: number; lethal_hp: number }
  eat: { low: number; high: number; death_zone: number }
  rest_stamina: number
  oxygen: { tank_refill: number; drain_per_turn: number; hypoxia_multiplier: number }
  hypoxia: { high: number; death_zone: number }
  exhaustion_hp: number
  hypothermia: { threshold: number; hp_per_degree: number }
  low_willpower: number
  death_zone_willpower: number
  weather: Record<WeatherState, number>
  forecast_turns: number
}

export interface TurnDeltas {
  hp_delta: number
  stamina_delta: number
  temp_delta: number
  willpower_delta: number
  altitude_delta: number
  oxygen_delta: number
  route_secured_delta: number
  /** Parte de hp_delta causada por la hipoxia (≤ 0) */
  hypoxia_delta: number
}

export interface TurnResult {
  new_state: GameState
  deltas: TurnDeltas
  event: { event_type: string; narrative: string } | null
  narrative: string
  epitaph: string | null
  warnings: string[]
  is_terminal: boolean
  previews: ActionPreviews
}