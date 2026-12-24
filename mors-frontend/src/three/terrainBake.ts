/**
 * Detalle del relieve, calculado una sola vez en la GPU al cargar la escena.
 *
 * El satélite da un punto cada 31 m: alcanza para la forma, no para la textura de
 * una pared. A partir de esas alturas se generan:
 *   1. `height`: relieve interpolado + canaletas que bajan por la línea de pendiente.
 *   2. `surface`: normal (x, z), oclusión ambiental y fondo de canaleta (donde se
 *      acumula la nieve).
 *   3. `shadow`: sombras proyectadas del sol (R) y de la luna (G).
 * Así no hay texturas para descargar.
 */
import {
  DataTexture,
  FloatType,
  HalfFloatType,
  LinearFilter,
  LinearMipmapLinearFilter,
  Mesh,
  NearestFilter,
  OrthographicCamera,
  PlaneGeometry,
  RedFormat,
  RGBAFormat,
  RGFormat,
  Scene,
  ShaderMaterial,
  UnsignedByteType,
  Vector3,
  WebGLRenderTarget,
  type IUniform,
  type Texture,
  type WebGLRenderer,
} from 'three'
import { EXTENT_KM, gridSampler, type HeightAt } from './terrainData'

export interface TerrainBake {
  height: Texture
  surface: Texture
  shadow: Texture
  /** Altura del relieve ya detallado, para apoyar ruta y etiquetas. */
  heightAt: HeightAt
  dispose(): void
}

const passVertex = /* glsl */ `
  void main() { gl_Position = vec4(position.xy, 0.0, 1.0); }
`

const heightFragment = /* glsl */ `
  precision highp float;
  uniform highp sampler2D uDem;
  uniform float uSize;
  uniform float uExtent;
  layout(location = 0) out vec4 outColor;

  vec4 cubic(float t) {
    float t2 = t * t, t3 = t2 * t;
    return 0.5 * vec4(-t3 + 2.0*t2 - t, 3.0*t3 - 5.0*t2 + 2.0, -3.0*t3 + 4.0*t2 + t, t3 - t2);
  }

  // Interpolación bicúbica: con bilineal se verían las celdas del satélite.
  float dem(vec2 km) {
    ivec2 size = textureSize(uDem, 0);
    vec2 g = clamp(km / uExtent + 0.5, 0.0, 1.0) * float(size.x - 1);
    vec2 f = fract(g);
    ivec2 i = ivec2(floor(g));
    vec4 wx = cubic(f.x), wy = cubic(f.y);
    float sum = 0.0;
    for (int r = 0; r < 4; r++)
      for (int c = 0; c < 4; c++)
        sum += wx[c] * wy[r] * texelFetch(uDem, clamp(i + ivec2(c - 1, r - 1), ivec2(0), size - 1), 0).r;
    return sum;
  }

  vec2 hash2(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yzx + 33.33);
    return fract((q.xx + q.yz) * q.zy);
  }

  // Ondas orientadas: \`across\` apunta a través de la pendiente, así los surcos bajan
  // con ella. Devuelve valor y derivada.
  vec3 gullies(vec2 p, vec2 across) {
    vec2 cell = floor(p), f = fract(p);
    vec3 acc = vec3(0.0);
    float total = 0.0;
    for (int j = -1; j <= 2; j++)
      for (int i = -1; i <= 2; i++) {
        vec2 o = vec2(i, j);
        vec2 d = f - o - (hash2(cell + o) - 0.5) * 0.9;
        float w = exp(-2.2 * dot(d, d));
        float phase = dot(d, across) * 6.28318;
        acc += vec3(cos(phase), -sin(phase) * across) * w;
        total += w;
      }
    return acc / total;
  }

  void main() {
    vec2 km = (gl_FragCoord.xy / uSize - 0.5) * uExtent;
    float h = dem(km);
    float e = 0.035;
    vec2 grad = vec2(dem(km + vec2(e, 0.0)) - dem(km - vec2(e, 0.0)),
                     dem(km + vec2(0.0, e)) - dem(km - vec2(0.0, e))) / (2.0 * e);
    float steep = smoothstep(0.30, 1.05, length(grad));

    vec2 across = vec2(-grad.y, grad.x) * 1.15;
    vec3 acc = vec3(0.0);
    float amp = 1.0, freq = 3.1, norm = 0.0;
    for (int o = 0; o < 6; o++) {
      vec2 dir = across + vec2(-acc.z, acc.y) * 0.32;
      vec3 g = gullies(km * freq + float(o) * 17.3, dir);
      // Crestas afiladas y fondos anchos
      g.x = 1.0 - 1.7 * pow(abs(g.x * 0.5 - 0.5), 0.8);
      acc += g * amp;
      norm += amp;
      amp *= 0.52;
      freq *= 1.93;
    }
    float carve = acc.x / norm;
    outColor = vec4(h + carve * 0.040 * steep, carve * steep, steep, 1.0);
  }
`

const surfaceFragment = /* glsl */ `
  precision highp float;
  uniform highp sampler2D uHeight;
  uniform float uSize;
  uniform float uExtent;
  layout(location = 0) out vec4 outColor;

  float H(vec2 px) { return texelFetch(uHeight, ivec2(clamp(px, vec2(0.0), vec2(uSize - 1.0))), 0).r; }

  void main() {
    vec2 px = floor(gl_FragCoord.xy);
    float cell = uExtent / uSize;
    vec3 n = normalize(vec3(H(px - vec2(1, 0)) - H(px + vec2(1, 0)), 2.0 * cell,
                            H(px - vec2(0, 1)) - H(px + vec2(0, 1))));

    // Oclusión: cuánto cielo tapa el horizonte en 12 direcciones
    float h0 = H(px);
    float occ = 0.0;
    float spin = fract(sin(dot(px, vec2(12.9898, 78.233))) * 43758.5453);
    for (int a = 0; a < 12; a++) {
      float ang = (float(a) + spin) * 0.5235988;
      vec2 dir = vec2(cos(ang), sin(ang));
      float hor = 0.0, d = 0.012;
      for (int s = 0; s < 9; s++) {
        hor = max(hor, (H(px + dir * d / cell) - h0) / d);
        d *= 1.72;
      }
      occ += hor / sqrt(1.0 + hor * hor);
    }
    float ao = 1.0 - occ / 12.0;
    outColor = vec4(n.x, n.z, ao, texelFetch(uHeight, ivec2(px), 0).g);
  }
`

const shadowFragment = /* glsl */ `
  precision highp float;
  uniform highp sampler2D uHeight;
  uniform float uSize;
  uniform float uExtent;
  uniform vec3 uSun;
  uniform vec3 uMoon;
  layout(location = 0) out vec4 outColor;

  float H(vec2 px) { return texelFetch(uHeight, ivec2(clamp(px, vec2(0.0), vec2(uSize - 1.0))), 0).r; }

  // Penumbra según lo cerca que pasa el rayo del relieve
  float lit(vec2 px, vec3 l) {
    float cell = uExtent / uSize;
    float h0 = H(px) + 0.004;
    vec2 dir = normalize(l.xz);
    float rise = l.y / length(l.xz);
    float vis = 1.0, d = cell * 1.5;
    for (int s = 0; s < 56; s++) {
      float gap = h0 + rise * d - H(px + dir * d / cell);
      vis = min(vis, 0.5 + 0.5 * gap / (0.035 * d + 0.002));
      if (vis <= 0.0) break;
      d = d * 1.075 + cell * 0.6;
    }
    return smoothstep(0.0, 1.0, clamp(vis, 0.0, 1.0));
  }

  void main() {
    vec2 px = floor(gl_FragCoord.xy);
    outColor = vec4(lit(px, uSun), lit(px, uMoon), 0.0, 1.0);
  }
`

const copyFragment = /* glsl */ `
  precision highp float;
  uniform highp sampler2D uHeight;
  uniform float uSize;
  layout(location = 0) out vec4 outColor;
  void main() {
    vec2 uv = floor(gl_FragCoord.xy) / (uSize - 1.0);
    ivec2 s = textureSize(uHeight, 0);
    outColor = vec4(texelFetch(uHeight, min(ivec2(uv * vec2(s)), s - 1), 0).r, 0.0, 0.0, 1.0);
  }
`

export function bakeTerrain(
  renderer: WebGLRenderer,
  dem: Float32Array<ArrayBuffer>,
  size: number,
  sun: Vector3,
  moon: Vector3,
): TerrainBake {
  if (!renderer.extensions.has('EXT_color_buffer_float')) {
    throw new Error('la GPU no puede dibujar en texturas de coma flotante')
  }

  const demSize = Math.sqrt(dem.length)
  const demTex = new DataTexture(dem, demSize, demSize, RedFormat, FloatType)
  demTex.needsUpdate = true

  const scene = new Scene()
  const camera = new OrthographicCamera(-1, 1, 1, -1, 0, 1)
  const quad = new Mesh(new PlaneGeometry(2, 2))
  quad.frustumCulled = false
  scene.add(quad)

  const run = (target: WebGLRenderTarget, fragmentShader: string, uniforms: Record<string, IUniform>) => {
    const material = new ShaderMaterial({
      glslVersion: '300 es',
      vertexShader: passVertex,
      fragmentShader,
      uniforms: { uSize: { value: target.width }, uExtent: { value: EXTENT_KM }, ...uniforms },
      depthTest: false,
      depthWrite: false,
    })
    quad.material = material
    renderer.setRenderTarget(target)
    renderer.render(scene, camera)
    renderer.setRenderTarget(null)
    material.dispose()
  }

  const heightRT = new WebGLRenderTarget(size, size, {
    format: RGBAFormat,
    type: FloatType,
    minFilter: NearestFilter,
    magFilter: NearestFilter,
    depthBuffer: false,
  })
  run(heightRT, heightFragment, { uDem: { value: demTex } })

  const mipmapped = { minFilter: LinearMipmapLinearFilter, magFilter: LinearFilter, generateMipmaps: true, depthBuffer: false }
  const anisotropy = Math.min(8, renderer.capabilities.getMaxAnisotropy())
  const surfaceRT = new WebGLRenderTarget(size, size, { ...mipmapped, format: RGBAFormat, type: HalfFloatType, anisotropy })
  run(surfaceRT, surfaceFragment, { uHeight: { value: heightRT.texture } })

  const shadowRT = new WebGLRenderTarget(size, size, { ...mipmapped, format: RGFormat, type: UnsignedByteType, anisotropy })
  run(shadowRT, shadowFragment, {
    uHeight: { value: heightRT.texture },
    uSun: { value: sun },
    uMoon: { value: moon },
  })

  // Copia chica a la CPU: la ruta y las etiquetas se apoyan en el relieve detallado
  const cpuSize = 768
  const cpuRT = new WebGLRenderTarget(cpuSize, cpuSize, {
    format: RGBAFormat,
    type: FloatType,
    minFilter: NearestFilter,
    magFilter: NearestFilter,
    depthBuffer: false,
  })
  run(cpuRT, copyFragment, { uHeight: { value: heightRT.texture } })
  const rgba = new Float32Array(cpuSize * cpuSize * 4)
  renderer.readRenderTargetPixels(cpuRT, 0, 0, cpuSize, cpuSize, rgba)
  const cpu = new Float32Array(cpuSize * cpuSize)
  for (let i = 0; i < cpu.length; i++) cpu[i] = rgba[i * 4]!

  cpuRT.dispose()
  demTex.dispose()
  quad.geometry.dispose()

  return {
    height: heightRT.texture,
    surface: surfaceRT.texture,
    shadow: shadowRT.texture,
    heightAt: gridSampler(cpu, cpuSize),
    dispose() {
      heightRT.dispose()
      surfaceRT.dispose()
      shadowRT.dispose()
    },
  }
}
