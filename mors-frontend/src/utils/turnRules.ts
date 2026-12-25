/** Reglas de presentación de un turno. Los números siempre vienen del backend. */
import type { ActionPreview, ActionType, WeatherState } from '@/api/types'

export const START_ALTITUDE = 5200
export const HYPOXIA_ALTITUDE = 7000
export const DEATH_ZONE_ALTITUDE = 8000
export const SUMMIT_ALTITUDE = 8611

export const WEATHER_LABEL: Record<WeatherState, string> = {
  CLEAR: 'Despejado',
  CLOUDY: 'Nublado',
  WIND: 'Viento',
  STORM: 'Tormenta',
  WHITEOUT: 'Ventisca',
}

export const isBadWeather = (w: WeatherState) => w === 'STORM' || w === 'WHITEOUT'

export function zoneName(altitude: number): string {
  if (altitude >= DEATH_ZONE_ALTITUDE) return 'Zona de la muerte'
  if (altitude >= HYPOXIA_ALTITUDE) return 'Altitud extrema'
  if (altitude >= 6000) return 'Zona de transición'
  return 'Aproximación'
}

/** Avance en la ruta, 0..100. */
export function routeProgress(altitude: number): number {
  const p = ((altitude - START_ALTITUDE) / (SUMMIT_ALTITUDE - START_ALTITUDE)) * 100
  return Math.min(100, Math.max(0, p))
}

/** Número con signo tipográfico: +150, −13. */
export function signed(value: number, decimals = 0): string {
  const abs = Math.abs(value).toFixed(decimals)
  return `${value < 0 ? '−' : '+'}${abs}`
}

export const percent = (fraction: number) => `${Math.round(fraction * 100)}%`

export interface Confirmation {
  message: string
  danger: boolean
}

/** Desde qué riesgo de caída el avance agresivo pide confirmar (con cuerdas fijas queda por debajo). */
const CONFIRM_FALL_CHANCE = 0.1

/**
 * Qué acciones frenan el turno para confirmar: solo las que pueden matarte.
 * null = se ejecuta directo.
 */
export function confirmationFor(
  action: ActionType,
  preview: ActionPreview | undefined,
  hp: number,
  campIsLethal: boolean,
): Confirmation | null {
  if (action === 'CAMP' && campIsLethal) {
    return { message: 'Acampar sin gas en plena tormenta puede matarte.', danger: true }
  }
  if (preview?.available && preview.hp_delta < 0 && hp + preview.hp_delta <= 0) {
    return { message: `Esta acción te cuesta ${Math.ceil(-preview.hp_delta)} HP y te quedan ${Math.ceil(hp)}. No vas a sobrevivir.`, danger: true }
  }
  const fall = preview?.fall_chance ?? 0
  if (action === 'ADVANCE_AGGRESSIVE' && fall >= CONFIRM_FALL_CHANCE) {
    return { message: `Tenés ${percent(fall)} de probabilidad de caer. Con la ruta asegurada, el riesgo casi desaparece.`, danger: false }
  }
  return null
}
