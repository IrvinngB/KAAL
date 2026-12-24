/** Shaders de la escena del K2: cielo, relieve y nieve en el aire. */

const common = /* glsl */ `
  uniform vec3 uZenith;
  uniform vec3 uHorizon;
  uniform vec3 uLight;
  uniform vec3 uAmbient;
  uniform vec3 uSun;
  uniform vec3 uMoon;
  uniform float uNight;
  uniform float uStars;
  uniform float uClouds;
  uniform float uHaze;
  uniform float uValley;
  uniform float uTime;
  uniform float uWind;
  uniform float uExposure;

  float hash(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
  }
  float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y);
  }
  float fbm(vec2 p) {
    float a = 0.5, s = 0.0;
    for (int i = 0; i < 5; i++) { s += a * noise(p); p = mat2(1.6, 1.2, -1.2, 1.6) * p + 7.1; a *= 0.5; }
    return s;
  }

  // Cielo sin estrellas ni nubes: también es el color de la bruma, para que el
  // relieve se funda con el horizonte sin costura.
  vec3 skyBase(vec3 dir) {
    float up = clamp(dir.y, 0.0, 1.0);
    vec3 col = mix(uHorizon, uZenith, 1.0 - exp(-up * 4.2));
    vec3 l = normalize(mix(uSun, uMoon, step(0.5, uNight)));
    float glow = pow(clamp(dot(dir, l) * 0.5 + 0.5, 0.0, 1.0), 6.0);
    return col + uLight * 0.045 * glow * (1.0 - uClouds * 0.7);
  }

  // Curva filmica: conserva detalle en la nieve al sol
  vec3 film(vec3 x) {
    x *= 0.70 * uExposure;
    x = clamp((x * (2.51 * x + 0.03)) / (x * (2.43 * x + 0.59) + 0.14), 0.0, 1.0);
    return pow(x, vec3(1.0 / 2.2));
  }
  float dither() { return (hash(gl_FragCoord.xy) - 0.5) / 255.0; }
`

export const skyVertex = /* glsl */ `
  varying vec3 vDir;
  void main() {
    vDir = position;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }
`

export const skyFragment = /* glsl */ `
  ${common}
  varying vec3 vDir;
  void main() {
    vec3 dir = normalize(vDir);
    vec3 col = skyBase(dir);
    if (uStars > 0.01 && dir.y > 0.02) {
      vec2 p = vec2(atan(dir.x, dir.z) * 90.0, asin(dir.y) * 100.0);
      vec2 cell = floor(p);
      float s = hash(cell);
      vec2 at = vec2(hash(cell + 3.1), hash(cell + 9.7)) * 0.6 + 0.2;
      float star = smoothstep(0.16, 0.0, length(fract(p) - at)) * step(0.93, s) * (0.3 + 0.7 * fract(s * 91.0));
      col += star * uStars * smoothstep(0.02, 0.3, dir.y) * 0.9;
    }
    if (dir.y > 0.0) {
      vec2 p = dir.xz / (dir.y + 0.16) * vec2(0.9, 1.5) + vec2(uTime * 0.008 * (0.4 + uWind), 0.0);
      float n = fbm(p * 1.5 + fbm(p * 2.6) * 0.7);
      float cover = smoothstep(0.78 - uClouds * 0.62, 1.02 - uClouds * 0.35, n);
      vec3 lit = uHorizon * 0.75 + uAmbient * 0.3 + uLight * 0.11 * smoothstep(0.35, 0.8, n);
      col = mix(col, lit * (1.0 - uClouds * 0.35), cover * smoothstep(0.0, 0.16, dir.y) * 0.85);
    }
    gl_FragColor = vec4(film(col) + dither(), 1.0);
  }
`

export const terrainVertex = /* glsl */ `
  uniform highp sampler2D uHeight;
  uniform float uExtent;
  varying vec3 vPos;

  float H(ivec2 p) { return texelFetch(uHeight, clamp(p, ivec2(0), textureSize(uHeight, 0) - 1), 0).r; }

  void main() {
    vec2 g = (position.xz / uExtent + 0.5) * vec2(textureSize(uHeight, 0)) - 0.5;
    ivec2 i = ivec2(floor(g));
    vec2 f = fract(g);
    float y = mix(mix(H(i), H(i + ivec2(1, 0)), f.x), mix(H(i + ivec2(0, 1)), H(i + ivec2(1, 1)), f.x), f.y);
    vPos = vec3(position.x, y, position.z);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(vPos, 1.0);
  }
`

export const terrainFragment = /* glsl */ `
  ${common}
  uniform sampler2D uSurface;
  uniform sampler2D uShadow;
  uniform float uExtent;
  uniform float uInDeathZone;
  uniform float uLines;
  uniform vec3 uWarn;
  uniform vec3 uDanger;
  varying vec3 vPos;

  float isoline(float v, float interval, float width) {
    float x = v / interval;
    float d = abs(fract(x - 0.5) - 0.5) / max(fwidth(x), 1e-4);
    return 1.0 - clamp(d / width, 0.0, 1.0);
  }
  float level(float v, float at, float width) {
    float d = abs(v - at) / max(fwidth(v), 1e-4);
    return 1.0 - smoothstep(width * 0.5, width, d);
  }

  void main() {
    vec2 uv = vPos.xz / uExtent + 0.5;
    vec4 surf = texture2D(uSurface, uv);
    vec2 shade = texture2D(uShadow, uv).rg;
    float elev = vPos.y * 1000.0 + 4800.0;
    vec3 toCam = cameraPosition - vPos;
    float dist = length(toCam);
    vec3 V = toCam / dist;

    vec3 n = normalize(vec3(surf.x, sqrt(max(0.02, 1.0 - dot(surf.xy, surf.xy))), surf.y));
    float ao = surf.z;
    float ridge = surf.w; // + en crestas, - en el fondo de las canaletas

    // Grano fino, solo de cerca: a lo lejos titilaría
    float near = 1.0 - smoothstep(2.0, 6.5, dist);
    float g1 = fbm(vPos.xz * 55.0 + vPos.y * 21.0);
    float g2 = fbm(vPos.xz * 170.0 - vPos.y * 60.0);

    // Nieve: se sostiene en lo tendido y en las canaletas; la roca asoma en lo empinado
    float hold = n.y + (g1 - 0.5) * 0.24 - ridge * 0.20 + smoothstep(5200.0, 8200.0, elev) * 0.03;
    float snow = smoothstep(0.60, 0.69, hold);
    float dust = smoothstep(0.46, 0.64, hold) * 0.34;

    // Roca: gneis oscuro con vetas inclinadas
    float strata = noise(vec2(elev * 0.021 + vPos.x * 3.5, vPos.z * 2.0)) * 0.6 + g1 * 0.4;
    vec3 rock = mix(vec3(0.050, 0.047, 0.048), vec3(0.185, 0.160, 0.140), strata);
    rock *= 0.7 + 0.6 * mix(0.5, g2, near);
    vec3 alb = mix(rock, vec3(0.80, 0.83, 0.87), max(snow, dust));

    vec3 nr = normalize(n + vec3(g1 - 0.5, 0.0, g2 - 0.5) * mix(0.7, 0.16, snow) * (0.35 + 0.65 * near));
    vec3 L = mix(uSun, uMoon, step(0.5, uNight));
    float sh = mix(shade.r, shade.g, step(0.5, uNight));
    float diff = max(dot(nr, L), 0.0);
    // La nieve reparte la luz: su sombra nunca es dura
    diff = mix(diff, diff * 0.85 + 0.15 * max(dot(nr, L) * 0.5 + 0.5, 0.0), snow);
    vec3 direct = uLight * diff * sh;
    vec3 fill = uAmbient * (0.35 + 0.65 * nr.y) * ao * ao + uHorizon * 0.05 * ao;
    vec3 col = alb * (direct + fill * 0.95);
    // Brillo rasante de la nieve helada
    float spec = pow(max(dot(nr, normalize(L + V)), 0.0), 38.0) * snow * sh;
    col += uLight * spec * 0.10;

    // Zona de la muerte: se tiñe más cuando estás dentro
    float above = smoothstep(7985.0, 8015.0, elev);
    float lum = dot(col, vec3(0.3, 0.55, 0.15));
    col = mix(col, lum * vec3(1.42, 0.74, 0.72), above * mix(0.22, 0.75, uInDeathZone));

    // Bruma y niebla de valle
    vec3 air = skyBase(normalize(-V * vec3(1.0, 0.35, 1.0)));
    float fog = 1.0 - exp(-pow(dist * uHaze, 1.35) * 1.6);
    float wisps = fbm(vPos.xz * 0.55 + vec2(uTime * 0.012, uTime * 0.004));
    float sea = 1.0 - smoothstep(4950.0, 5900.0, elev + (wisps - 0.5) * 1100.0);
    fog = max(fog, sea * uValley * smoothstep(1.2, 5.0, dist));
    // Los bordes del relieve se pierden en el horizonte
    float r = length(vPos.xz) / (uExtent * 0.5);
    fog = max(fog, smoothstep(0.58, 0.95, r));
    col = mix(col, air, clamp(fog, 0.0, 1.0));
    col = film(col);

    // Cartografía: curvas de nivel y las dos cotas que importan en el juego
    float seen = (1.0 - fog) * uLines;
    col = mix(col, vec3(0.85, 0.91, 0.95), isoline(elev, 500.0, 0.9) * 0.16 * seen);
    col = mix(col, uWarn, level(elev, 7000.0, 1.7) * 0.85 * seen);
    col = mix(col, uDanger, level(elev, 8000.0, 2.0) * seen);
    gl_FragColor = vec4(col + dither(), 1.0);
  }
`

export const flakeVertex = /* glsl */ `
  attribute vec4 aSeed;
  uniform float uFlakes;
  uniform float uWind;
  uniform float uTime;
  uniform float uDrift;
  uniform float uPixelHeight;
  varying float vAlpha;
  varying float vStreak;

  void main() {
    // Caja que acompaña a la cámara: los copos dan la vuelta al salir
    vec3 box = vec3(1.3, 0.85, 0.7);
    vec3 fall = vec3(uDrift * (0.7 + 0.6 * aSeed.w), -uTime * 0.035 * (0.6 + aSeed.w) - uDrift * 0.28, 0.0);
    vec3 p = aSeed.xyz * box + fall;
    p.x += sin(uTime * 0.7 + aSeed.w * 40.0) * 0.01;
    // El viento cruza la pantalla de derecha a izquierda
    vec3 right = vec3(viewMatrix[0][0], viewMatrix[1][0], viewMatrix[2][0]);
    vec3 fwd = normalize(cross(vec3(0.0, 1.0, 0.0), right));
    p = mod(p, box) - vec3(box.xy * 0.5, 0.0);
    vec3 world = cameraPosition - right * p.x + vec3(0.0, p.y, 0.0) + fwd * p.z;
    vec4 mv = viewMatrix * vec4(world, 1.0);
    gl_Position = projectionMatrix * mv;
    float depth = max(-mv.z, 0.02);
    vStreak = clamp(uWind * 1.6, 0.0, 0.92);
    float size = uPixelHeight * 0.0017 * (0.6 + aSeed.w) / depth * (1.0 + vStreak * 5.0);
    gl_PointSize = clamp(size, 1.5, 46.0);
    float shown = step(aSeed.w * 0.999, uFlakes);
    vAlpha = shown * smoothstep(0.04, 0.14, depth) * (1.0 - smoothstep(0.55, 0.8, depth)) * 0.9;
  }
`

export const flakeFragment = /* glsl */ `
  ${common}
  varying float vAlpha;
  varying float vStreak;
  void main() {
    if (vAlpha < 0.01) discard;
    vec2 p = gl_PointCoord - 0.5;
    p = mat2(0.94, 0.34, -0.34, 0.94) * vec2(p.x, -p.y);
    p.y *= 1.0 + vStreak * 9.0;
    float a = smoothstep(0.5, 0.12, length(p)) * vAlpha * mix(1.0, 0.7, vStreak);
    vec3 col = film(uHorizon * 1.1 + uAmbient * 0.7 + uLight * 0.4 + 0.06);
    gl_FragColor = vec4(col, a);
  }
`
