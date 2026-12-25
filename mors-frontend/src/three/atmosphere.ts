/** Luz, cielo y clima de la escena del K2 según la hora y el estado del juego. */
import { Color, Vector3 } from 'three'
import type { WeatherState } from '@/api/types'

export interface Atmosphere {
  zenith: Color
  horizon: Color
  light: Color
  ambient: Color
  /** 0 = luz de sol, 1 = luz de luna (elige la sombra proyectada). */
  night: number
  stars: number
  clouds: number
  /** Densidad de la bruma por km. */
  haze: number
  /** Niebla en los valles, 0..1. */
  valley: number
  /** Nieve en el aire, 0..1. */
  flakes: number
  /** Viento en km/s de la escena (exagerado para que se lea). */
  wind: number
}

const direction = (azimuthDeg: number, elevationDeg: number) => {
  const a = (azimuthDeg * Math.PI) / 180
  const e = (elevationDeg * Math.PI) / 180
  return new Vector3(Math.sin(a) * Math.cos(e), Math.sin(e), -Math.cos(a) * Math.cos(e))
}

/** Sol de tarde desde el oeste-suroeste: modela la cara sur, que es la que mira la cámara. */
export const SUN = direction(252, 27)
/** Luna alta desde el este-sureste: de noche cambian de lado las sombras. */
export const MOON = direction(112, 38)

const WEATHER: Record<WeatherState, Pick<Atmosphere, 'clouds' | 'haze' | 'valley' | 'flakes' | 'wind'>> = {
  CLEAR: { clouds: 0.12, haze: 0.018, valley: 0.5, flakes: 0.05, wind: 0.05 },
  CLOUDY: { clouds: 0.62, haze: 0.032, valley: 0.8, flakes: 0.18, wind: 0.08 },
  WIND: { clouds: 0.38, haze: 0.05, valley: 0.65, flakes: 0.42, wind: 0.5 },
  STORM: { clouds: 0.95, haze: 0.13, valley: 0.95, flakes: 0.8, wind: 0.62 },
  WHITEOUT: { clouds: 1, haze: 0.34, valley: 1, flakes: 1, wind: 0.8 },
}

export function atmosphereFor(weather: WeatherState, isNight: boolean): Atmosphere {
  const w = WEATHER[weather]
  const cover = Math.max(0, (w.clouds - 0.3) / 0.7)
  const c = (hex: string) => new Color(hex)
  const base = isNight
    ? { zenith: c('#060C16'), horizon: c('#1F3042'), light: c('#A9BEDD').multiplyScalar(0.8), ambient: c('#2B3B50') }
    : { zenith: c('#1F4E7E'), horizon: c('#9FBFD6'), light: c('#FFF0DE').multiplyScalar(3.3), ambient: c('#5C86B4') }
  const grey = isNight
    ? { zenith: c('#0A0F15'), horizon: c('#26323D') }
    : { zenith: c('#66788A'), horizon: c('#A9B6C0') }
  return {
    zenith: base.zenith.lerp(grey.zenith, cover),
    horizon: base.horizon.lerp(grey.horizon, cover),
    light: base.light.multiplyScalar(1 - 0.72 * cover),
    ambient: base.ambient.multiplyScalar(isNight ? 1 : 1 + 0.25 * cover),
    night: isNight ? 1 : 0,
    stars: isNight ? 1 - Math.min(1, w.clouds * 1.3) : 0,
    ...w,
  }
}

/** Primera luz sobre un mar de nubes: solo para la cima. */
export function dawnAtmosphere(): Atmosphere {
  const c = (hex: string) => new Color(hex)
  return {
    zenith: c('#0F3A72'),
    horizon: c('#C3C4D2'),
    light: c('#FFD29A').multiplyScalar(3.6),
    ambient: c('#4E74AE'),
    night: 0,
    stars: 0,
    clouds: 0.16,
    haze: 0.02,
    valley: 1.6,
    flakes: 0.04,
    wind: 0.05,
  }
}

/** Acerca `a` hacia `b` (transición suave entre turnos). */
export function approach(a: Atmosphere, b: Atmosphere, k: number) {
  for (const key of ['zenith', 'horizon', 'light', 'ambient'] as const) a[key].lerp(b[key], k)
  for (const key of ['night', 'stars', 'clouds', 'haze', 'valley', 'flakes', 'wind'] as const) {
    a[key] += (b[key] - a[key]) * k
  }
}
