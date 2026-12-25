/**
 * K2 en 3D: el tablero de la partida y el fondo del menú.
 *
 * Relieve real (terrainData), detalle generado en la GPU (terrainBake) y luz, cielo
 * y clima según el juego (atmosphere). Este módulo se carga de forma diferida para
 * no sumar three.js al bundle inicial.
 */
import {
  BackSide,
  BufferAttribute,
  BufferGeometry,
  Color,
  LinearSRGBColorSpace,
  Mesh,
  PerspectiveCamera,
  Points,
  Scene,
  ShaderMaterial,
  SphereGeometry,
  Vector2,
  Vector3,
  WebGLRenderer,
  type IUniform,
} from 'three'
import { Line2 } from 'three/examples/jsm/lines/Line2.js'
import { LineGeometry } from 'three/examples/jsm/lines/LineGeometry.js'
import { LineMaterial } from 'three/examples/jsm/lines/LineMaterial.js'
import type { WeatherState } from '@/api/types'
import { approach, atmosphereFor, dawnAtmosphere, MOON, SUN } from './atmosphere'
import { flakeFragment, flakeVertex, skyFragment, skyVertex, terrainFragment, terrainVertex } from './shaders'
import { bakeTerrain } from './terrainBake'
import { buildRoute, CAMPS, EXTENT_KM, loadHeights, pointAt, routeIndexFor, toY } from './terrainData'

/** hero = fondo del menú; board = tablero de la partida. */
export type K2Variant = 'hero' | 'board'
/** position = del escalador a la cima; route = toda la ruta. */
export type K2Framing = 'position' | 'route'

export interface Insets {
  top: number
  bottom: number
}

export interface K2SceneOptions {
  variant: K2Variant
  /** Desplaza la montaña horizontalmente (fracción del ancho; + = a la derecha). */
  shift?: number
  /** Sin animación: se dibuja solo cuando algo cambia. */
  reducedMotion?: boolean
  /** Contenedor para las etiquetas HTML. */
  labelLayer?: HTMLElement
  /** Elementos HTML que siguen al escalador y al punto de vista previa. */
  climberEl?: HTMLElement
  previewEl?: HTMLElement
  altitude?: number | null
  weather?: WeatherState
  night?: boolean
  insets?: Insets
  framing?: K2Framing
  /** Primera luz, sin importar el clima (pantalla de cima). */
  dawn?: boolean
}

export interface K2SceneController {
  setAltitude(altitudeM: number | null): void
  /** Altitud a la que llevaría la acción elegida; null = sin vista previa. */
  setPreview(altitudeM: number | null): void
  setAtmosphere(weather: WeatherState, night: boolean): void
  setShift(shift: number): void
  /** Píxeles tapados por el HUD arriba y abajo: la ruta se encuadra en lo que queda. */
  setInsets(insets: Insets): void
  resize(width: number, height: number): void
  /** Pausa o reanuda el bucle (p. ej. fuera de pantalla). */
  setActive(active: boolean): void
  /** Arrastre horizontal: gira la cámara (radianes). */
  nudge(deltaAzimuth: number): void
  dispose(): void
}

/** Color tal cual en pantalla: las cotas se dibujan después de la curva filmica. */
const srgb = (hex: string) => new Color().setStyle(hex, LinearSRGBColorSpace)

/** Más lejos (km) la cámara chocaría con las montañas del sur. */
const MAX_DISTANCE = 6.9

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v))

/** Calidad según el equipo: en teléfonos, menos geometría y texturas más chicas. */
function qualityFor() {
  const small = window.matchMedia?.('(pointer: coarse)').matches || Math.min(screen.width, screen.height) < 700
  return small
    ? { bake: 1024, grid: 320, flakes: 2200, maxPixelRatio: 1.75, minFrameMs: 1000 / 32 }
    : { bake: 2048, grid: 640, flakes: 5000, maxPixelRatio: 1.5, minFrameMs: 0 }
}

/** Grilla con más vértices cerca de la montaña que en los bordes. */
function terrainGrid(cells: number): BufferGeometry {
  const half = EXTENT_KM / 2
  const warp = (t: number, center: number) => center * (1 - t * t) + half * (0.35 * t + 0.65 * t * t * t)
  const side = cells + 1
  const positions = new Float32Array(side * side * 3)
  for (let r = 0; r < side; r++) {
    for (let c = 0; c < side; c++) {
      const i = (r * side + c) * 3
      positions[i] = warp((c / cells) * 2 - 1, 0.2)
      positions[i + 2] = warp((r / cells) * 2 - 1, -0.9)
    }
  }
  const index = new Uint32Array(cells * cells * 6)
  let k = 0
  for (let r = 0; r < cells; r++) {
    for (let c = 0; c < cells; c++) {
      const a = r * side + c
      const d = a + side
      index[k++] = a
      index[k++] = d
      index[k++] = a + 1
      index[k++] = a + 1
      index[k++] = d
      index[k++] = d + 1
    }
  }
  const geo = new BufferGeometry()
  geo.setAttribute('position', new BufferAttribute(positions, 3))
  geo.setIndex(new BufferAttribute(index, 1))
  return geo
}

interface Label {
  el: HTMLElement
  pos: Vector3
  /** Cota de una curva de nivel: su punto se busca según la vista. */
  level?: number
}

export async function createK2Scene(canvas: HTMLCanvasElement, opts: K2SceneOptions): Promise<K2SceneController> {
  const dem = await loadHeights()
  const hero = opts.variant === 'hero'
  const reduced = !!opts.reducedMotion
  const quality = qualityFor()

  const renderer = new WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' })
  let pixelRatio = Math.min(window.devicePixelRatio || 1, quality.maxPixelRatio)
  renderer.setPixelRatio(pixelRatio)
  const bake = bakeTerrain(renderer, dem, quality.bake, SUN, MOON)
  const height = bake.heightAt

  const scene = new Scene()
  const camera = new PerspectiveCamera(hero ? 34 : 44, 1, 0.03, 60)

  // ----- Luz, cielo y clima -----
  const air = opts.dawn ? dawnAtmosphere() : atmosphereFor(opts.weather ?? 'CLEAR', opts.night ?? false)
  let airGoal = air
  const shared: Record<string, IUniform> = {
    uZenith: { value: air.zenith },
    uHorizon: { value: air.horizon },
    uLight: { value: air.light },
    uAmbient: { value: air.ambient },
    uSun: { value: SUN },
    uMoon: { value: MOON },
    uNight: { value: air.night },
    uStars: { value: air.stars },
    uClouds: { value: air.clouds },
    uHaze: { value: air.haze },
    uValley: { value: air.valley },
    uFlakes: { value: air.flakes },
    uWind: { value: air.wind },
    uTime: { value: 0 },
    // El menú oscurece la escena con un velo: se compensa con más exposición
    uExposure: { value: hero ? 2.1 : 1 },
  }
  const syncAir = () => {
    shared.uNight!.value = air.night
    shared.uStars!.value = air.stars
    shared.uClouds!.value = air.clouds
    shared.uHaze!.value = air.haze
    shared.uValley!.value = air.valley
    shared.uFlakes!.value = air.flakes
    shared.uWind!.value = air.wind
  }

  const sky = new Mesh(
    new SphereGeometry(40, 32, 20),
    new ShaderMaterial({ vertexShader: skyVertex, fragmentShader: skyFragment, uniforms: shared, side: BackSide, depthWrite: false }),
  )
  sky.renderOrder = -1
  scene.add(sky)

  // ----- Relieve -----
  const terrainUniforms: Record<string, IUniform> = {
    ...shared,
    uHeight: { value: bake.height },
    uSurface: { value: bake.surface },
    uShadow: { value: bake.shadow },
    uExtent: { value: EXTENT_KM },
    uInDeathZone: { value: 0 },
    uLines: { value: hero ? 0.75 : 1 },
    uWarn: { value: srgb('#FFC53D') },
    uDanger: { value: srgb('#F2495C') },
  }
  const ground = new Mesh(
    terrainGrid(quality.grid),
    new ShaderMaterial({
      vertexShader: terrainVertex,
      fragmentShader: terrainFragment,
      uniforms: terrainUniforms,
      polygonOffset: true,
      polygonOffsetFactor: 2,
      polygonOffsetUnits: 6,
    }),
  )
  ground.frustumCulled = false
  scene.add(ground)

  // ----- Ruta: recorrida (naranja) y por delante (punteada) -----
  const route = buildRoute(height)
  const flat = (pts: Vector3[]) => pts.flatMap((p) => [p.x, p.y, p.z])
  const lineMaterials: LineMaterial[] = []
  const makeLine = (color: string, widthPx: number, dashed: boolean, opacity = 1) => {
    const mat = new LineMaterial({ color: new Color(color).getHex(), linewidth: widthPx, dashed, dashSize: 0.02, gapSize: 0.026 })
    mat.transparent = true
    mat.opacity = opacity
    mat.depthWrite = false
    lineMaterials.push(mat)
    const line = new Line2(new LineGeometry(), mat)
    line.frustumCulled = false
    scene.add(line)
    return line
  }
  const setLine = (line: Line2, pts: Vector3[]) => {
    line.visible = pts.length > 1
    if (!line.visible) return
    line.geometry.dispose()
    line.geometry = new LineGeometry()
    line.geometry.setPositions(flat(pts))
    line.computeLineDistances()
  }
  const doneEdge = makeLine('#06090C', hero ? 4 : 6.5, false, 0.6)
  doneEdge.renderOrder = 1
  const done = makeLine('#FF6B2C', hero ? 2.2 : 3.6, false)
  const ahead = makeLine('#FFFFFF', hero ? 1.6 : 2.2, true)

  done.renderOrder = 2
  ahead.renderOrder = 2

  // ----- Nieve en el aire -----
  const flakeGeo = new BufferGeometry()
  const seeds = new Float32Array(quality.flakes * 4)
  for (let i = 0; i < seeds.length; i++) seeds[i] = Math.random()
  flakeGeo.setAttribute('position', new BufferAttribute(new Float32Array(quality.flakes * 3), 3))
  flakeGeo.setAttribute('aSeed', new BufferAttribute(seeds, 4))
  const flakeUniforms: Record<string, IUniform> = { ...shared, uPixelHeight: { value: 1 }, uDrift: { value: 0 } }
  const flakes = new Points(
    flakeGeo,
    new ShaderMaterial({ vertexShader: flakeVertex, fragmentShader: flakeFragment, uniforms: flakeUniforms, transparent: true, depthWrite: false }),
  )
  flakes.frustumCulled = false
  scene.add(flakes)

  // ----- Etiquetas -----
  const labels: Label[] = []
  const addLabel = (text: string, className: string, pos: Vector3, level?: number) => {
    if (!opts.labelLayer) return
    const el = document.createElement('span')
    el.className = `k2-label ${className}`
    el.textContent = text
    opts.labelLayer.appendChild(el)
    labels.push({ el, pos, level })
  }
  for (const c of CAMPS) {
    if (!['camp-1', 'camp-2', 'camp-3', 'camp-4', 'summit'].includes(c.id)) continue
    const pos = new Vector3(c.x, height(c.x, c.z) + 0.02, c.z)
    if (c.id === 'summit') addLabel(`${c.alt} m`, 'text-snow', pos)
    else addLabel(c.label, 'text-ice', pos)
  }
  if (!hero) {
    addLabel('8000 m', 'text-danger-soft', new Vector3(), 8000)
    addLabel('7000 m', 'text-warning', new Vector3(), 7000)
  }

  // ----- Cámara -----
  const summit = route[route.length - 1]!.pos
  // Desde el sur-sureste (Concordia): se ve la arista Abruzzi con toda la ruta
  let baseAzimuth = hero ? 0.35 : 0.5
  const elevation = hero ? 0.2 : 0.1
  let dragAzimuth = 0
  let shift = opts.shift ?? 0
  let insets: Insets = opts.insets ?? { top: 0, bottom: 0 }
  let width = 1
  let heightPx = 1

  const goal = { target: new Vector3(), distance: 7, offsetY: 0, fov: camera.fov }
  const view = { target: new Vector3(), distance: 7, offsetY: 0, fov: camera.fov, azimuth: baseAzimuth }
  let climber: Vector3 | null = null
  let preview: Vector3 | null = null

  // Punto más bajo que tiene que verse
  const base = pointAt(route, routeIndexFor(route, 5300))
  const foot = () => (opts.framing === 'route' ? base : climber)

  const projected = new Vector3()
  const place = (azimuth: number, v: typeof goal) => {
    if (camera.fov !== v.fov) {
      camera.fov = v.fov
      camera.updateProjectionMatrix()
    }
    const p = camera.position
    p.set(
      v.target.x + Math.sin(azimuth) * Math.cos(elevation) * v.distance,
      v.target.y + Math.sin(elevation) * v.distance,
      v.target.z + Math.cos(azimuth) * Math.cos(elevation) * v.distance,
    )
    // Que una loma no tape la cámara
    p.y = Math.max(p.y, height(p.x, p.z) + 0.22)
    camera.lookAt(v.target)
    camera.updateMatrixWorld()
  }
  const screenY = (p: Vector3) => ((1 - projected.copy(p).project(camera).y) / 2) * heightPx

  /** Distancia y desplazamiento para que cima y escalador entren entre los paneles. */
  function frameView() {
    if (hero) return fitView(0.35)
    // Otros ángulos por si una loma tapa al escalador (pasa cerca del campo base)
    for (const azimuth of [0.5, 0.3, 0.1, -0.1, 0.75, -0.3]) {
      fitView(azimuth)
      const f = foot()
      if (!f || !occluded(f)) break
    }
  }

  function fitView(azimuth: number) {
    baseAzimuth = azimuth
    camera.aspect = width / heightPx
    camera.clearViewOffset()
    camera.updateProjectionMatrix()
    if (hero) {
      goal.target.set(summit.x, summit.y * 0.52, summit.z + 0.6)
      goal.distance = clamp(9.5 / Math.min(1, camera.aspect * 0.9), 9.5, 12)
      goal.offsetY = 0
      return
    }
    const free = heightPx - insets.top - insets.bottom
    const top = insets.top + Math.min(64, free * 0.16)
    const bottom = heightPx - insets.bottom - Math.min(72, free * 0.17)
    const low = foot()
    goal.target.copy(low ?? summit).lerp(summit, 0.5)
    const fits = () => {
      place(baseAzimuth, goal)
      return !low || screenY(low) - screenY(summit) <= bottom - top
    }
    // Primero alejarse; si ni así entra (al principio de la ruta), abrir el lente
    goal.distance = MAX_DISTANCE
    for (goal.fov = 44; goal.fov < 72 && !fits(); goal.fov += 4);
    let lo = 2.1
    let hi = MAX_DISTANCE
    for (let i = 0; i < 16; i++) {
      goal.distance = (lo + hi) / 2
      if (fits()) hi = goal.distance
      else lo = goal.distance
    }
    place(baseAzimuth, goal)
    goal.offsetY = (top + bottom) / 2 - (screenY(low ?? summit) + screenY(summit)) / 2
    // Si la ruta no entra entera, se prioriza ver al escalador
    if (low) goal.offsetY = Math.min(goal.offsetY, bottom - screenY(low))
  }

  function applyOffset() {
    camera.setViewOffset(width, heightPx, -shift * width, -view.offsetY, width, heightPx)
  }

  function occluded(p: Vector3): boolean {
    const c = camera.position
    for (let s = 1; s < 48; s++) {
      const t = s / 48
      const y = c.y + (p.y - c.y) * t
      if (height(c.x + (p.x - c.x) * t, c.z + (p.z - c.z) * t) > y + 0.03) return true
    }
    return false
  }

  /** Punto visible más a la derecha de una curva de nivel alrededor de la cima. */
  function findOnLevel(levelM: number, out: Vector3): boolean {
    const y = toY(levelM)
    let bestX = -Infinity
    const p = new Vector3()
    for (let a = 0; a < 48; a++) {
      const ang = (a / 48) * Math.PI * 2
      for (let d = 0.05; d < 3.4; d += 0.025) {
        p.set(summit.x + Math.cos(ang) * d, 0, summit.z + Math.sin(ang) * d)
        if (height(p.x, p.z) > y) continue
        p.y = y + 0.015
        projected.copy(p).project(camera)
        const inside = projected.z < 1 && projected.x < (width < 640 ? 0.6 : 0.8)
        if (inside && projected.x > bestX && !occluded(p)) {
          bestX = projected.x
          out.copy(p)
        }
        break
      }
    }
    return bestX > -1
  }

  function moveTo(el: HTMLElement | undefined, p: Vector3 | null) {
    if (!el) return
    if (!p) {
      el.style.opacity = '0'
      return
    }
    projected.copy(p).project(camera)
    const x = ((projected.x + 1) / 2) * width
    const y = ((1 - projected.y) / 2) * heightPx
    el.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`
    el.style.opacity = projected.z < 1 ? '1' : '0'
  }

  let sinceVisibility = Infinity
  function updateOverlays(dt: number) {
    moveTo(opts.climberEl, climber)
    moveTo(opts.previewEl, preview)
    sinceVisibility += dt
    const recheck = sinceVisibility > 0.4
    if (recheck) sinceVisibility = 0
    let climberX = -Infinity
    let climberY = -Infinity
    if (climber) {
      climberY = screenY(climber)
      climberX = ((projected.x + 1) / 2) * width
    }
    for (const l of labels) {
      if (recheck) {
        const ok = l.level ? findOnLevel(l.level, l.pos) : !occluded(l.pos)
        l.el.dataset.ok = ok ? '1' : ''
      }
      projected.copy(l.pos).project(camera)
      const x = ((projected.x + 1) / 2) * width
      const y = ((1 - projected.y) / 2) * heightPx
      const inside = projected.z < 1 && x > 0 && x < width - 70 && y > insets.top + 12 && y < heightPx - insets.bottom - 12
      const clear = Math.abs(y - climberY) > 30 || x > climberX + 190 || x < climberX - 80
      l.el.style.transform = `translate(${(x + 12).toFixed(1)}px, ${y.toFixed(1)}px) translateY(-50%)`
      l.el.style.opacity = l.el.dataset.ok && inside && clear ? '1' : '0'
    }
  }

  // ----- Estado del juego -----
  let altitude: number | null = opts.altitude ?? null
  function placeClimber() {
    if (altitude == null) {
      climber = null
      setLine(done, [])
      setLine(doneEdge, [])
      setLine(ahead, route.map((p) => p.pos))
    } else {
      const idx = routeIndexFor(route, altitude)
      climber = pointAt(route, idx)
      const walked = [...route.slice(0, Math.floor(idx) + 1).map((p) => p.pos), climber]
      setLine(done, walked)
      setLine(doneEdge, walked)
      setLine(ahead, [climber, ...route.slice(Math.floor(idx) + 1).map((p) => p.pos)])
    }
    terrainUniforms.uInDeathZone!.value = altitude != null && altitude >= 8000 ? 1 : 0
    frameView()
  }
  placeClimber()

  // ----- Bucle -----
  let active = true
  let raf = 0
  let last = performance.now()
  let elapsed = 0
  let dirty = true
  let settled = false
  let slowFrames = 0

  function snapView() {
    view.target.copy(goal.target)
    view.distance = goal.distance
    view.offsetY = goal.offsetY
    view.fov = goal.fov
    view.azimuth = baseAzimuth
  }
  snapView()

  /** Si el equipo no llega, baja la resolución antes que los cuadros por segundo. */
  function adaptResolution(ms: number) {
    slowFrames = ms > 45 ? slowFrames + 1 : Math.max(0, slowFrames - 1)
    if (slowFrames < 24 || pixelRatio <= 0.7) return
    slowFrames = 0
    pixelRatio = Math.max(0.7, pixelRatio * 0.8)
    renderer.setPixelRatio(pixelRatio)
    renderer.setSize(width, heightPx, false)
  }

  function frame(now: number) {
    raf = 0
    const ms = now - last
    if (ms < quality.minFrameMs - 2 && !dirty) {
      raf = requestAnimationFrame(frame)
      return
    }
    last = now
    const dt = Math.min(0.1, ms / 1000)
    if (!reduced) {
      elapsed += dt
      if (elapsed > 2) adaptResolution(ms)
    }

    const k = reduced ? 1 : 1 - Math.exp(-dt * 2)
    view.target.lerp(goal.target, k)
    view.distance += (goal.distance - view.distance) * k
    view.offsetY += (goal.offsetY - view.offsetY) * k
    view.fov += (goal.fov - view.fov) * k
    view.azimuth += (baseAzimuth - view.azimuth) * k
    approach(air, airGoal, k)
    syncAir()
    shared.uTime!.value = elapsed
    flakeUniforms.uDrift!.value += dt * (reduced ? 0 : air.wind)

    const sway = reduced ? 0 : Math.sin(elapsed * (hero ? 0.09 : 0.12)) * (hero ? 0.3 : 0.05)
    place(view.azimuth + sway + dragAzimuth, view)
    applyOffset()
    sky.position.copy(camera.position)

    renderer.render(scene, camera)
    updateOverlays(dt)
    dirty = false
    settled = Math.abs(goal.distance - view.distance) < 1e-3 && Math.abs(goal.offsetY - view.offsetY) < 0.5
    if (active && (!reduced || !settled)) raf = requestAnimationFrame(frame)
  }

  function requestFrame() {
    dirty = true
    sinceVisibility = Infinity
    if (!raf && active) {
      last = performance.now()
      raf = requestAnimationFrame(frame)
    }
  }

  return {
    setAltitude(alt) {
      altitude = alt
      placeClimber()
      requestFrame()
    },
    setPreview(alt) {
      preview = alt == null || altitude == null ? null : pointAt(route, routeIndexFor(route, alt))
      requestFrame()
    },
    setAtmosphere(weather, night) {
      if (opts.dawn) return
      airGoal = atmosphereFor(weather, night)
      requestFrame()
    },
    setShift(s) {
      shift = s
      requestFrame()
    },
    setInsets(i) {
      insets = i
      frameView()
      requestFrame()
    },
    resize(w, h) {
      const first = width === 1
      width = Math.max(1, w)
      heightPx = Math.max(1, h)
      renderer.setSize(width, heightPx, false)
      flakeUniforms.uPixelHeight!.value = heightPx * pixelRatio
      for (const m of lineMaterials) m.resolution = new Vector2(width, heightPx)
      frameView()
      if (first) snapView()
      requestFrame()
    },
    setActive(a) {
      active = a
      if (!a && raf) {
        cancelAnimationFrame(raf)
        raf = 0
      } else if (a && (dirty || !reduced)) {
        requestFrame()
      }
    },
    nudge(d) {
      dragAzimuth = hero ? dragAzimuth + d : clamp(dragAzimuth + d, -0.75, 0.75)
      requestFrame()
    },
    dispose() {
      if (raf) cancelAnimationFrame(raf)
      raf = 0
      active = false
      for (const { el } of labels) el.remove()
      scene.traverse((o) => {
        const m = o as Mesh
        m.geometry?.dispose()
        ;(m.material as { dispose?: () => void } | undefined)?.dispose?.()
      })
      bake.dispose()
      renderer.dispose()
    },
  }
}
