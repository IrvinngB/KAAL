/**
 * K2 en 3D, estilo mapa topográfico.
 *
 * Relieve real: Copernicus DEM GLO-30 remuestreado a 257×257 sobre 12×12 km
 * (ver src/assets/k2-terrain.json y docs/CREDITOS.md). Unidades del mundo: km.
 * x crece hacia el este, z hacia el sur, y es la altitud sobre 4800 m.
 *
 * Este módulo se carga de forma diferida (import dinámico) para no sumar
 * three.js al bundle inicial.
 */
import {
  AdditiveBlending,
  BufferAttribute,
  BufferGeometry,
  CanvasTexture,
  Color,
  Line,
  LineBasicMaterial,
  LineDashedMaterial,
  Mesh,
  PerspectiveCamera,
  Points,
  PointsMaterial,
  Scene,
  ShaderMaterial,
  Sprite,
  SpriteMaterial,
  Vector3,
  WebGLRenderer,
} from 'three'
import terrain from '@/assets/k2-terrain.json'

export type K2Variant = 'hero' | 'mini'

export interface K2SceneOptions {
  variant: K2Variant
  /** Desplaza la montaña horizontalmente (fracción del ancho; + = a la derecha). */
  shift?: number
  /** Sin animación de cámara: se dibuja solo cuando algo cambia. */
  reducedMotion?: boolean
  /** Contenedor para las etiquetas HTML de campos. */
  labelLayer?: HTMLElement
  /** Altitud inicial del escalador (m). Sin valor no se dibuja el punto. */
  altitude?: number | null
}

export interface K2SceneController {
  setAltitude(altitudeM: number | null): void
  setShift(shift: number): void
  resize(width: number, height: number): void
  /** Pausa o reanuda el bucle (p. ej. fuera de pantalla). */
  setActive(active: boolean): void
  /** Arrastre horizontal: gira la cámara (radianes). */
  nudge(deltaAzimuth: number): void
  dispose(): void
}

// ---------------------------------------------------------------------------
// Datos del relieve
// ---------------------------------------------------------------------------

const N = terrain.size
const CELL_KM = terrain.extentKm / (N - 1)
const HALF = (N - 1) / 2
const BASE_M = 4800
const EXAGGERATION = 1.0

let heightsPromise: Promise<Uint16Array> | null = null

export function loadHeights(): Promise<Uint16Array> {
  if (!heightsPromise) {
    heightsPromise = fetch('/terrain/k2.bin')
      .then((r) => {
        if (!r.ok) throw new Error(`k2.bin: HTTP ${r.status}`)
        return r.arrayBuffer()
      })
      .then((buf) => new Uint16Array(buf))
      .catch((err) => {
        heightsPromise = null
        throw err
      })
  }
  return heightsPromise
}

function sampler(h: Uint16Array) {
  const at = (r: number, c: number) => h[r * N + c] ?? BASE_M
  /** Altura (m) interpolada en coordenadas de grilla (fila, columna). */
  return (row: number, col: number): number => {
    const r = Math.min(Math.max(row, 0), N - 1.001)
    const c = Math.min(Math.max(col, 0), N - 1.001)
    const r0 = Math.floor(r)
    const c0 = Math.floor(c)
    const fr = r - r0
    const fc = c - c0
    const top = at(r0, c0) * (1 - fc) + at(r0, c0 + 1) * fc
    const bot = at(r0 + 1, c0) * (1 - fc) + at(r0 + 1, c0 + 1) * fc
    return top * (1 - fr) + bot * fr
  }
}

const toX = (col: number) => (col - HALF) * CELL_KM
const toZ = (row: number) => (row - HALF) * CELL_KM
const toY = (m: number) => ((m - BASE_M) / 1000) * EXAGGERATION
const toCol = (x: number) => x / CELL_KM + HALF
const toRow = (z: number) => z / CELL_KM + HALF

// ---------------------------------------------------------------------------
// Ruta Abruzzi (campo base → cima) apoyada sobre el relieve
// ---------------------------------------------------------------------------

interface RoutePoint {
  pos: Vector3
  /** Altitud monótona usada para ubicar al escalador. */
  alt: number
}

function buildRoute(height: (r: number, c: number) => number): RoutePoint[] {
  const camps = terrain.camps
  const byId = (id: string) => camps.find((c) => c.id === id)
  const control: [number, number][] = []
  for (const id of ['base-camp', 'advanced-base-camp', 'camp-1', 'camp-2', 'camp-3', 'camp-4']) {
    const c = byId(id)
    if (c) control.push([c.row, c.col])
  }
  for (const p of terrain.traverse) control.push([p[0] ?? 0, p[1] ?? 0])
  const summit = byId('summit')
  if (summit) control.push([summit.row, summit.col])

  const out: RoutePoint[] = []
  let maxAlt = 0
  for (let i = 0; i < control.length - 1; i++) {
    const a = control[i]!
    const b = control[i + 1]!
    const steps = Math.max(6, Math.ceil(Math.hypot(b[0] - a[0], b[1] - a[1]) * 2))
    for (let s = 0; s < steps; s++) {
      const t = s / steps
      const r = a[0] + (b[0] - a[0]) * t
      const c = a[1] + (b[1] - a[1]) * t
      const m = height(r, c)
      maxAlt = Math.max(maxAlt, m)
      out.push({ pos: new Vector3(toX(c), toY(m) + 0.012, toZ(r)), alt: maxAlt })
    }
  }
  const last = control[control.length - 1]!
  const m = height(last[0], last[1])
  out.push({ pos: new Vector3(toX(last[1]), toY(m) + 0.012, toZ(last[0])), alt: Math.max(maxAlt, m) })
  return out
}

/** Índice fraccional del punto de la ruta que corresponde a una altitud de juego. */
function routeIndexFor(route: RoutePoint[], altitudeM: number): number {
  const first = route[0]!
  const last = route[route.length - 1]!
  // La cima del DEM (~8571 m) queda por debajo de 8611 m: se escala el tramo final.
  const target = altitudeM >= 8611 ? last.alt : Math.min(altitudeM, last.alt)
  if (target <= first.alt) return 0
  for (let i = 1; i < route.length; i++) {
    const p = route[i]!
    const q = route[i - 1]!
    if (p.alt >= target) {
      const span = p.alt - q.alt
      return i - 1 + (span > 0 ? (target - q.alt) / span : 1)
    }
  }
  return route.length - 1
}

function pointAt(route: RoutePoint[], idx: number): Vector3 {
  const i = Math.floor(idx)
  const a = route[Math.min(i, route.length - 1)]!.pos
  const b = route[Math.min(i + 1, route.length - 1)]!.pos
  return a.clone().lerp(b, idx - i)
}

// ---------------------------------------------------------------------------
// Shader topográfico
// ---------------------------------------------------------------------------

const vertexShader = /* glsl */ `
  attribute float aElev;
  varying float vElev;
  varying vec3 vNormal;
  varying vec2 vXZ;
  void main() {
    vElev = aElev;
    vNormal = normalize(normal);
    vXZ = position.xz;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`

const fragmentShader = /* glsl */ `
  uniform vec3 uLight;
  uniform vec3 uLow;
  uniform vec3 uHigh;
  uniform vec3 uMinor;
  uniform vec3 uMajor;
  uniform vec3 uWarn;
  uniform vec3 uDeath;
  uniform float uRadius;
  varying float vElev;
  varying vec3 vNormal;
  varying vec2 vXZ;

  // Línea de nivel antialiasada: 1 sobre la isolínea, 0 lejos de ella.
  float isoline(float v, float interval, float width) {
    float x = v / interval;
    float d = abs(fract(x - 0.5) - 0.5) / max(fwidth(x), 1e-4);
    return 1.0 - clamp(d / width, 0.0, 1.0);
  }

  float level(float v, float at, float width) {
    float d = abs(v - at) / max(fwidth(v), 1e-4);
    return 1.0 - clamp(d / width, 0.0, 1.0);
  }

  void main() {
    vec3 n = normalize(vNormal);
    float shade = clamp(dot(n, uLight), 0.0, 1.0);
    float t = smoothstep(4800.0, 8600.0, vElev);
    vec3 col = mix(uLow, uHigh, t) * (0.38 + 0.95 * shade);

    // Retícula de 1 km, apenas visible
    float grid = max(isoline(vXZ.x, 1.0, 0.6), isoline(vXZ.y, 1.0, 0.6));
    col = mix(col, uMinor, grid * 0.18);

    // Curvas cada 100 m y maestras cada 500 m
    col = mix(col, uMinor, isoline(vElev, 100.0, 0.75) * 0.55);
    col = mix(col, uMajor, isoline(vElev, 500.0, 1.0) * 0.55);

    // Cotas de juego: 7000 m (la altura empieza a matar) y 8000 m (zona de la muerte)
    col = mix(col, uWarn, level(vElev, 7000.0, 1.3) * 0.95);
    col = mix(col, uDeath, level(vElev, 8000.0, 1.6));
    col = mix(col, uDeath, step(8000.0, vElev) * 0.10);

    // Bordes que se disuelven en el fondo
    float r = length(vXZ) / uRadius;
    float alpha = 1.0 - smoothstep(0.62, 1.0, r);
    if (alpha < 0.01) discard;
    gl_FragColor = vec4(col, alpha);
  }
`

function terrainMesh(h: Uint16Array): Mesh {
  const positions = new Float32Array(N * N * 3)
  const elev = new Float32Array(N * N)
  for (let r = 0; r < N; r++) {
    for (let c = 0; c < N; c++) {
      const i = r * N + c
      const m = h[i] ?? BASE_M
      positions[i * 3] = toX(c)
      positions[i * 3 + 1] = toY(m)
      positions[i * 3 + 2] = toZ(r)
      elev[i] = m
    }
  }
  const index = new Uint32Array((N - 1) * (N - 1) * 6)
  let k = 0
  for (let r = 0; r < N - 1; r++) {
    for (let c = 0; c < N - 1; c++) {
      const a = r * N + c
      const b = a + 1
      const d = a + N
      const e = d + 1
      index[k++] = a
      index[k++] = d
      index[k++] = b
      index[k++] = b
      index[k++] = d
      index[k++] = e
    }
  }
  const geo = new BufferGeometry()
  geo.setAttribute('position', new BufferAttribute(positions, 3))
  geo.setAttribute('aElev', new BufferAttribute(elev, 1))
  geo.setIndex(new BufferAttribute(index, 1))
  geo.computeVertexNormals()

  // Luz rasante desde el oeste-suroeste: modela la cara sur, que es la que mira la cámara
  const az = (245 * Math.PI) / 180
  const el = (38 * Math.PI) / 180
  const light = new Vector3(Math.sin(az) * Math.cos(el), Math.sin(el), -Math.cos(az) * Math.cos(el)).normalize()

  const mat = new ShaderMaterial({
    vertexShader,
    fragmentShader,
    transparent: true,
    uniforms: {
      uLight: { value: light },
      uLow: { value: new Color('#0E161D') },
      uHigh: { value: new Color('#7D909F') },
      uMinor: { value: new Color('#5B6B78') },
      uMajor: { value: new Color('#A9B8C4') },
      uWarn: { value: new Color('#FFC53D') },
      uDeath: { value: new Color('#F2495C') },
      uRadius: { value: terrain.extentKm / 2 },
    },
  })
  return new Mesh(geo, mat)
}

function dotTexture(): CanvasTexture {
  const size = 64
  const cv = document.createElement('canvas')
  cv.width = cv.height = size
  const g = cv.getContext('2d')!
  const grad = g.createRadialGradient(size / 2, size / 2, 0, size / 2, size / 2, size / 2)
  grad.addColorStop(0, 'rgba(255,107,44,0.9)')
  grad.addColorStop(0.35, 'rgba(255,107,44,0.35)')
  grad.addColorStop(1, 'rgba(255,107,44,0)')
  g.fillStyle = grad
  g.fillRect(0, 0, size, size)
  g.beginPath()
  g.arc(size / 2, size / 2, size * 0.13, 0, Math.PI * 2)
  g.fillStyle = '#FF6B2C'
  g.fill()
  g.lineWidth = size * 0.045
  g.strokeStyle = '#EAF0F4'
  g.stroke()
  const tex = new CanvasTexture(cv)
  tex.needsUpdate = true
  return tex
}

// ---------------------------------------------------------------------------
// Escena
// ---------------------------------------------------------------------------

const LABELED: Record<K2Variant, string[]> = {
  hero: ['base-camp', 'camp-1', 'camp-2', 'camp-3', 'camp-4', 'summit'],
  mini: ['camp-1', 'camp-2', 'camp-3', 'camp-4', 'summit'],
}

export async function createK2Scene(
  canvas: HTMLCanvasElement,
  opts: K2SceneOptions,
): Promise<K2SceneController> {
  const heights = await loadHeights()
  const height = sampler(heights)
  const variant = opts.variant
  const hero = variant === 'hero'

  const renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'low-power' })
  renderer.setClearColor(0x000000, 0)
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, hero ? 1.5 : 2))

  const scene = new Scene()
  const camera = new PerspectiveCamera(hero ? 34 : 38, 1, 0.05, 80)

  const ground = terrainMesh(heights)
  scene.add(ground)

  // Ruta: tramo por delante (punteado, hielo) y tramo recorrido (naranja)
  const route = buildRoute(height)
  const routeGeo = new BufferGeometry().setFromPoints(route.map((p) => p.pos))
  const ahead = new Line(
    routeGeo,
    new LineDashedMaterial({ color: '#A9B8C4', dashSize: 0.06, gapSize: 0.05, transparent: true, opacity: 0.75 }),
  )
  ahead.computeLineDistances()
  scene.add(ahead)

  const doneGeo = new BufferGeometry()
  const done = new Line(doneGeo, new LineBasicMaterial({ color: '#FF6B2C' }))
  scene.add(done)

  // Campos: puntos cuadrados, estilo plano
  const campPos = terrain.camps.map(
    (c) => new Vector3(toX(c.col), toY(height(c.row, c.col)) + 0.02, toZ(c.row)),
  )
  const camps = new Points(
    new BufferGeometry().setFromPoints(campPos),
    new PointsMaterial({ color: '#EAF0F4', size: hero ? 4 : 5, sizeAttenuation: false }),
  )
  scene.add(camps)

  // Escalador
  const marker = new Sprite(
    new SpriteMaterial({ map: dotTexture(), depthTest: false, transparent: true, blending: AdditiveBlending }),
  )
  const markerCore = new Sprite(new SpriteMaterial({ map: marker.material.map, depthTest: false, transparent: true }))
  marker.renderOrder = 10
  markerCore.renderOrder = 11
  scene.add(marker, markerCore)

  // Etiquetas HTML
  const labelIds = new Set(LABELED[variant])
  const labels: { el: HTMLElement; pos: Vector3 }[] = []
  if (opts.labelLayer) {
    terrain.camps.forEach((c, i) => {
      if (!labelIds.has(c.id)) return
      const el = document.createElement('span')
      const isSummit = c.id === 'summit'
      el.className = [
        'absolute left-0 top-0 whitespace-nowrap font-mono uppercase pointer-events-none',
        'transition-opacity duration-300 will-change-transform',
        hero ? 'text-[10px] tracking-[0.18em]' : 'text-[9px] tracking-[0.14em]',
        isSummit ? 'text-snow' : 'text-ice/80',
      ].join(' ')
      el.textContent = isSummit ? `K2 · ${c.alt} m` : hero && c.id === 'base-camp' ? `${c.label} · ${c.alt} m` : c.label
      opts.labelLayer!.appendChild(el)
      labels.push({ el, pos: campPos[i]! })
    })
  }

  // ----- Estado de cámara -----
  const summit = terrain.camps.find((c) => c.id === 'summit')!
  const summitPos = new Vector3(toX(summit.col), toY(height(summit.row, summit.col)), toZ(summit.row))
  // Vista desde el sur-sureste (Concordia / campo base): se ve la arista Abruzzi
  const baseAzimuth = hero ? 0.35 : 0.45
  let dragAzimuth = 0
  let shift = opts.shift ?? 0
  let width = 1
  let heightPx = 1

  const target = new Vector3()
  const desiredTarget = new Vector3()
  let distance = hero ? 15 : 4.2
  let desiredDistance = distance
  let elevation = hero ? 0.42 : 0.5

  let climberIdx: number | null = null

  function placeClimber(alt: number | null) {
    if (alt == null) {
      climberIdx = null
      marker.visible = markerCore.visible = false
      doneGeo.setFromPoints([])
    } else {
      climberIdx = routeIndexFor(route, alt)
      const p = pointAt(route, climberIdx)
      marker.position.copy(p)
      markerCore.position.copy(p)
      marker.visible = markerCore.visible = true
      const pts = route.slice(0, Math.floor(climberIdx) + 1).map((q) => q.pos)
      pts.push(p)
      doneGeo.setFromPoints(pts)
    }
    if (hero) {
      // Encuadre fijo: toda la pirámide, centrada un poco bajo la cima
      desiredTarget.set(summitPos.x, summitPos.y * 0.42, summitPos.z + 1.2)
      desiredDistance = 15
    } else {
      // La cámara acompaña al escalador y se acerca a medida que sube
      const p = climberIdx != null ? pointAt(route, climberIdx) : summitPos
      const climb = alt != null ? Math.min(1, Math.max(0, (alt - 5000) / 3611)) : 0.5
      desiredTarget.copy(p).lerp(summitPos, 0.25)
      desiredDistance = 4.6 - climb * 1.2
    }
  }

  placeClimber(opts.altitude ?? null)
  target.copy(desiredTarget)
  distance = desiredDistance

  // ----- Oclusión de etiquetas (marcha sobre el relieve) -----
  const camPos = new Vector3()
  function occluded(p: Vector3): boolean {
    const steps = 32
    for (let s = 1; s < steps; s++) {
      const t = s / steps
      const x = camPos.x + (p.x - camPos.x) * t
      const y = camPos.y + (p.y - camPos.y) * t
      const z = camPos.z + (p.z - camPos.z) * t
      const ground = toY(height(toRow(z), toCol(x)))
      if (ground > y + 0.02) return true
    }
    return false
  }

  const projected = new Vector3()
  function updateLabels() {
    for (const { el, pos } of labels) {
      projected.copy(pos).project(camera)
      const visible = projected.z < 1 && Math.abs(projected.x) < 1.1 && Math.abs(projected.y) < 1.1 && !occluded(pos)
      const x = ((projected.x + 1) / 2) * width
      const y = ((1 - projected.y) / 2) * heightPx
      el.style.transform = `translate(${Math.round(x + 7)}px, ${Math.round(y - 6)}px)`
      el.style.opacity = visible ? '1' : '0'
    }
  }

  function applyView() {
    const w = width
    const h = heightPx
    camera.aspect = w / h
    if (shift) camera.setViewOffset(w, h, -shift * w, 0, w, h)
    else camera.clearViewOffset()
    camera.updateProjectionMatrix()
  }

  // ----- Bucle -----
  const reduced = !!opts.reducedMotion
  let active = true
  let raf = 0
  let last = performance.now()
  let elapsed = 0
  let dirty = true

  function frame(now: number) {
    raf = 0
    const dt = Math.min(0.1, (now - last) / 1000)
    last = now
    elapsed += dt

    const k = reduced ? 1 : 1 - Math.exp(-dt * 2.2)
    target.lerp(desiredTarget, k)
    distance += (desiredDistance - distance) * k

    // Balanceo lento alrededor de la vista sur (la ruta siempre queda a la vista)
    const sway = reduced ? 0 : Math.sin(elapsed * ((Math.PI * 2) / (hero ? 70 : 50))) * (hero ? 0.55 : 0.4)
    const az = baseAzimuth + sway + dragAzimuth
    camPos.set(
      target.x + Math.sin(az) * Math.cos(elevation) * distance,
      target.y + Math.sin(elevation) * distance,
      target.z + Math.cos(az) * Math.cos(elevation) * distance,
    )
    camera.position.copy(camPos)
    camera.lookAt(target)

    if (marker.visible) {
      const pulse = reduced ? 0.5 : (Math.sin(elapsed * 3) + 1) / 2
      const base = hero ? 0.05 : 0.07
      marker.material.sizeAttenuation = false
      markerCore.material.sizeAttenuation = false
      marker.scale.setScalar(base * (1.4 + pulse * 1.2))
      marker.material.opacity = 0.55 - pulse * 0.35
      markerCore.scale.setScalar(base)
    }

    renderer.render(scene, camera)
    updateLabels()
    dirty = false

    const settling = Math.abs(desiredDistance - distance) > 1e-3 || target.distanceTo(desiredTarget) > 1e-3
    if (active && (!reduced || settling)) raf = requestAnimationFrame(frame)
  }

  function requestFrame() {
    dirty = true
    if (!raf && active) {
      last = performance.now()
      raf = requestAnimationFrame(frame)
    }
  }

  return {
    setAltitude(alt) {
      placeClimber(alt)
      requestFrame()
    },
    setShift(s) {
      shift = s
      applyView()
      requestFrame()
    },
    resize(w, h) {
      width = Math.max(1, w)
      heightPx = Math.max(1, h)
      renderer.setSize(width, heightPx, false)
      applyView()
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
      dragAzimuth += d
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
        const mat = m.material as { dispose?: () => void; map?: { dispose(): void } } | undefined
        mat?.map?.dispose()
        mat?.dispose?.()
      })
      renderer.dispose()
    },
  }
}
