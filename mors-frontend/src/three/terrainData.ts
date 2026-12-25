/**
 * Datos del relieve del K2 y ruta Abruzzi. Sin dependencias de la GPU.
 *
 * Copernicus DEM GLO-30 a 31,25 m (su resolución nativa), 513×513 sobre 16×16 km.
 * Unidades del mundo: km. x crece hacia el este, z hacia el sur, y es la altitud
 * sobre BASE_M. Ver docs/terreno-3d.md.
 */
import { Vector3 } from 'three'
import terrain from '@/assets/k2-terrain.json'

export const EXTENT_KM = terrain.extentKm
export const BASE_M = 4800

/** Altura en km sobre BASE_M, en coordenadas del mundo (x, z en km). */
export type HeightAt = (x: number, z: number) => number

const N = terrain.size
const HALF = (N - 1) / 2
const CELL_KM = EXTENT_KM / (N - 1)

export const toX = (col: number) => (col - HALF) * CELL_KM
export const toZ = (row: number) => (row - HALF) * CELL_KM
export const toY = (m: number) => (m - BASE_M) / 1000
export const toMeters = (y: number) => y * 1000 + BASE_M

let heightsPromise: Promise<Float32Array<ArrayBuffer>> | null = null

/** Alturas en km sobre BASE_M, por filas (fila 0 = norte). Se descarga una sola vez. */
export function loadHeights(): Promise<Float32Array<ArrayBuffer>> {
  if (!heightsPromise) {
    heightsPromise = fetch('/terrain/k2.bin')
      .then((r) => {
        if (!r.ok) throw new Error(`k2.bin: HTTP ${r.status}`)
        return r.arrayBuffer()
      })
      .then((buf) => {
        const raw = new Uint16Array(buf)
        if (raw.length !== N * N) throw new Error(`k2.bin: tamaño inesperado (${raw.length})`)
        return Float32Array.from(raw, (v) => toY(terrain.offsetM + v * terrain.scaleM))
      })
      .catch((err) => {
        heightsPromise = null
        throw err
      })
  }
  return heightsPromise
}

/** Muestreo bilineal de una grilla cuadrada que cubre todo el relieve. */
export function gridSampler(grid: Float32Array, size: number): HeightAt {
  const at = (r: number, c: number) => grid[r * size + c] ?? 0
  return (x, z) => {
    const c = Math.min(Math.max((x / EXTENT_KM + 0.5) * (size - 1), 0), size - 1.001)
    const r = Math.min(Math.max((z / EXTENT_KM + 0.5) * (size - 1), 0), size - 1.001)
    const r0 = Math.floor(r)
    const c0 = Math.floor(c)
    const fr = r - r0
    const fc = c - c0
    const top = at(r0, c0) * (1 - fc) + at(r0, c0 + 1) * fc
    const bot = at(r0 + 1, c0) * (1 - fc) + at(r0 + 1, c0 + 1) * fc
    return top * (1 - fr) + bot * fr
  }
}

// ---------------------------------------------------------------------------
// Ruta Abruzzi (campo base → cima) apoyada sobre el relieve
// ---------------------------------------------------------------------------

export interface RoutePoint {
  pos: Vector3
  /** Altitud (m) que nunca baja: sirve para ubicar al escalador. */
  alt: number
}

export interface Camp {
  id: string
  label: string
  /** Altitud nominal (m). */
  alt: number
  x: number
  z: number
}

export const CAMPS: Camp[] = terrain.camps.map((c) => ({
  id: c.id,
  label: c.label,
  alt: c.alt,
  x: toX(c.col),
  z: toZ(c.row),
}))

/** Cuánto se levanta la ruta del suelo para que no quede enterrada (km). */
const ROUTE_LIFT = 0.012

export function buildRoute(height: HeightAt): RoutePoint[] {
  const camp = (id: string) => CAMPS.find((c) => c.id === id)!
  const control: [number, number][] = [
    ...['base-camp', 'advanced-base-camp', 'camp-1', 'camp-2', 'camp-3', 'camp-4'].map(
      (id): [number, number] => [camp(id).x, camp(id).z],
    ),
    ...terrain.traverse.map((p): [number, number] => [toX(p[1] ?? 0), toZ(p[0] ?? 0)]),
    [camp('summit').x, camp('summit').z],
  ]

  const out: RoutePoint[] = []
  let maxAlt = 0
  const push = (x: number, z: number) => {
    const y = height(x, z)
    maxAlt = Math.max(maxAlt, toMeters(y))
    out.push({ pos: new Vector3(x, y + ROUTE_LIFT, z), alt: maxAlt })
  }
  for (let i = 0; i < control.length - 1; i++) {
    const a = control[i]!
    const b = control[i + 1]!
    const steps = Math.max(8, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) / 0.015))
    for (let s = 0; s < steps; s++) {
      const t = s / steps
      push(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
    }
  }
  const last = control[control.length - 1]!
  push(last[0], last[1])
  return out
}

/** Índice fraccional del punto de la ruta que corresponde a una altitud de juego. */
export function routeIndexFor(route: RoutePoint[], altitudeM: number): number {
  const first = route[0]!
  const last = route[route.length - 1]!
  // La cima del relieve queda por debajo de 8611 m: el satélite la suaviza.
  if (altitudeM >= last.alt) return route.length - 1
  if (altitudeM <= first.alt) return 0
  for (let i = 1; i < route.length; i++) {
    const p = route[i]!
    const q = route[i - 1]!
    if (p.alt >= altitudeM) {
      const span = p.alt - q.alt
      return i - 1 + (span > 0 ? (altitudeM - q.alt) / span : 1)
    }
  }
  return route.length - 1
}

export function pointAt(route: RoutePoint[], idx: number): Vector3 {
  const i = Math.floor(idx)
  const a = route[Math.min(i, route.length - 1)]!.pos
  const b = route[Math.min(i + 1, route.length - 1)]!.pos
  return a.clone().lerp(b, idx - i)
}
