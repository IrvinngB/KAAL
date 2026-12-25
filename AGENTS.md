# MORS — Agent Instructions

## Proyecto

MORS — Roguelike de supervivencia en alta montaña (K2, 8611m). Backend FastAPI + Frontend Vue 3.

---

## Comandos Principales

### Backend (mors-backend)

```bash
# Tests unitarios (desde root del repo)
PYTHONPATH=mors-backend .venv/bin/python -m pytest mors-backend/tests/unit/ -v

# Levantar server con hot-reload
PYTHONPATH=mors-backend .venv/bin/uvicorn app.main:api --reload --port 8000

# Verificación de imports
PYTHONPATH=mors-backend .venv/bin/python -c "from app.main import api"
```

> ⚠️ El `.venv` en root fue creado con **Python 3.12** (`/opt/homebrew/bin/python3.12`). Si el interpreter es 3.14+ (el default del sistema), pydantic-core no compila — hay que usar el venv con Python 3.12.

### Frontend (mors-frontend)

```bash
cd mors-frontend
npm install          # primero, tras clon
npm run dev          # http://localhost:5173
npm run build        # producción
npm run type-check   # vue-tsc --build
```

> ⚠️ **Tailwind v4** — NO usa `tailwind.config.js` legacy. Configuración vía `@tailwindcss/vite` plugin + `@import "tailwindcss"` + `@theme {}` en CSS. Si agregas colors, van en `src/assets/main.css` bajo `@theme {}`, no en un archivo de configuración separado.

### Motor en Rust (mors-core) — opcional, para simulación y balance

```bash
cd mors-core && maturin develop --release        # instala el módulo mors_core en el venv
PYTHONPATH=mors-backend .venv/bin/python -m pytest mors-backend/tests/parity -q   # paridad Python ↔ Rust
PYTHONPATH=mors-backend .venv/bin/python mors-backend/bench/run_benchmarks.py     # benchmarks
```

```bash
# Laboratorio de balance: compara una variante contra el balance actual (millones de partidas en segundos)
PYTHONPATH=mors-backend .venv/bin/python mors-backend/bench/balance_lab.py --set stamina.base_cost=13 --set events.weights.death_zone.PULMONARY_EDEMA=0.3
```

> ⚠️ **Números → `mors-backend/app/balance.toml`** (lo leen Python y Rust; Rust lo incluye al compilar, así que recompilá con `maturin develop --release`). **Lógica nueva → en ambos motores** (`app/core/` y `mors-core/src/`), o los tests de paridad fallan. La API sigue usando el motor Python.

---

## Arquitectura

### Backend (`mors-backend/`)

- **Entry point:** `app/main.py` — FastAPI con CORS y lifespan
- **Turno completo:** `app/core/turn.py` — `resolve_turn(state, action, rng) → TurnOutcome` (acción + clima + evento) y `create_initial_state(role, seed)`. **Toda la mecánica vive en `app/core`**; los services no deciden reglas.
- **Engine puro:** `app/core/game_engine.py` — `process(state, action, rng)`: acción + efectos pasivos. `role_modifiers(role_id)` es el único lugar que traduce habilidades de rol a números.
- **Weather:** `app/core/markov_weather.py` — cadena de Markov con forecast ruidoso
- **Eventos:** `app/core/events.py` (`app/services/event_service.py` solo re-exporta)
- **Balance:** `app/balance.toml` — **todos los números del juego** (costos, probabilidades, clima, eventos, roles, estado inicial). `app/balance.py` lo valida (clave mal escrita = error al arrancar) y expone `balance.CURRENT`. El motor lo lee en cada llamada; `balance.use_balance(cfg)` lo cambia temporalmente (tests/laboratorio). `MORS_BALANCE_FILE` usa otro archivo.
- **Azar:** `app/core/rng.py` — cada partida tiene `seed` y cada acción usa `turn_rng(seed, rng_step)`. Misma semilla + mismas acciones = misma partida. `POST /game/new` acepta `seed` opcional; la semilla nunca se serializa al cliente.
- **Models:** `app/models/game_state.py`, `app/models/enums.py`
- **Schemas:** `app/schemas/game.py`
- **Repositories:** `app/repositories/base.py` (Protocol) → `app/repositories/memory_repo.py` (MVP singleton)
- **Services:** `app/services/game_service.py` (sesión + narrativa + guardado), `narrative_service.py`, `session_service.py`
- **Routers:** `app/routers/game.py`, `app/routers/session.py`

### Frontend (`mors-frontend/`)

- **Estado global:** Pinia (`gameStore.ts`, `uiStore.ts`)
- **Motor de turnos:** `composables/useGameLoop.ts`
- **Navegación:** watch en `App.vue` sobre `game.status` → auto-route a `/summit` o `/gameover`
- **API client:** `src/api/game.ts` — fetch wrapper, assume BE en `http://localhost:8000`
- **Tipos:** `src/api/types.ts` — todos los tipos TypeScript del dominio

- **K2 en 3D:** `components/terrain/K2Mountain.vue` + `three/k2Scene.ts` (three.js cargado de forma diferida). Relieve real Copernicus en `public/terrain/k2.bin`; detalles en `docs/terreno-3d.md`. Lo usan `MainMenu` (fondo) y `GameView` (tablero de la partida, ver `docs/partida.md`).

### Contracto clave: Deltas y previews

El backend devuelve `TurnDeltas` en cada respuesta. El frontend los usa para animaciones. No recalcular valores en el frontend — usar lo que devuelve el server.

- **`previews`** (en `/game/new`, `/game/turn` y `/game/state`): por acción, `stamina_delta`, `hp_delta`, `hypoxia_delta`, `altitude_delta`, `fall_chance`, `fixed_ropes`, `available/reason`. Los calcula `app/core/preview.py` corriendo el motor real; `ActionDeck` los muestra. **Nunca** copiar fórmulas del motor al frontend.
- **`GET /game/roles`**: catálogo de roles desde `balance.toml` (máximos, equipo total, texto de habilidad). `RoleSelection` lo consume; no hay roles escritos a mano en el frontend.
- **`GET /game/rules`**: números del juego para la guía (`rules_service.py`). `GameGuide` los muestra; si cambia el balance, la guía cambia sola. Una regla nueva que el jugador deba conocer va también ahí.

---

## Reglas de Negocio Críticas

> Valores por defecto; la fuente es `app/balance.toml`.

- **Altitud inicial:** 5200m. **Cima:** 8611m. **Zona de la Muerte:** ≥8000m
- **Stamina cost:** `12 × (1 + (alt/8000)²) × weather_mod × oxygen_mod × willpower_mod × rol`
- **Weather modifiers:** CLEAR=1.0, CLOUDY=1.2, WIND=1.5, STORM=2.0, WHITEOUT=3.0
- **Noche (turno % 24 >= 12):** penalty 1.3×, forecast reliability −0.10
- **Willpower:** <30 → +5%, <20 → +15%, <10 → +25% stamina cost
- **Hipoxia (presión de tiempo):** desde 7000 m se pierden 4,9 HP/turno (9,7 en la zona de la muerte); con oxígeno fluyendo, la mitad. El HP no se regenera. Si mata → `DEAD_EDEMA`. Se comunica en narrativa (siempre), avisos (al cruzar 7000/8000 m y con ≤6 turnos de vida) y HUD (`state.hypoxia_per_turn`, `deltas.hypoxia_delta`)
- **Máximos por rol:** los bonus de hp/stamina/willpower suben (o bajan) `player.max_*`; la partida arranca llena y todo se recorta al máximo del jugador, no a 100
- **Combo cuerda fija:** `SECURE_ROUTE` deja cuerdas fijas (`route_secured`, 4 turnos incluido el actual → cubre 3 avances). Sobre cuerdas fijas el avance agresivo tiene riesgo de caída ×0,1 y cuesta ×0,6
- **Investigador = científico de altura:** pronóstico de 5 turnos (+25 % fiabilidad) y aclimatación (`ability_params.hypoxia_mult` 0,7: −30 % de daño por hipoxia); arranca sin tanques extra. La habilidad vale ~9 pts de tasa de cima (26 % → 35 %)
- **Pronóstico de ventana:** `state.forecast_window` (3 turnos; 5 el Investigador), fiabilidad ×0,85 por turno de distancia. El clima real sale de `weather_queue` (oculto, nunca se serializa)
- **Comida como reloj:** acampar sin comida recupera la mitad de stamina
- **Dificultad calibrada** (bot experto, que espera bajo 7000 m y sube con el combo): Sherpa 60 % · Técnico 45 % · Investigador 35 % · Médico 35 % · Clásico 20 %. `tests/parity/test_calibration.py` falla si el balance se aleja ±2,5 pts; para cambiar la dificultad a propósito usá `bench/calibrate.py`
- **TOGGLE_OXYGEN es libre:** no pasa el turno, no avanza clima, no tira evento, no cuenta en la zona de la muerte
- **`death_cause` solo existe si el jugador está muerto** (invariante del motor)
- **HP llega a 0:** muerte. Causa según contexto (DEAD_EXHAUSTION, DEAD_COLD, DEAD_FALL…)
- **Un evento por turno máximo.** SECOND_WIND solo si 10+ turnos sin recuperar stamina
- **El forecast miente ~25%** — `forecast_reliability` reduce esa chance con altitud y noche

---

## Convenciones

- **TypeScript frontend:** `noUncheckedIndexedAccess: true` en tsconfig — accesos a array/obj pueden ser `undefined`, verificar
- **Números en el motor:** nunca escribir un número de balance en `app/core` ni en `mors-core/src`; agregarlo a `balance.toml` (+ `app/balance.py` y `mors-core/src/balance.rs`) y leerlo de `balance.CURRENT` / `cfg`.
- **Azar en el motor:** nunca llamar `random.*` directo en `app/core`; usar el `rng` que se recibe por parámetro (default = módulo `random`, para que los tests con `patch("random.random")` sigan funcionando).
- **Python datetime:** usar `datetime.now(timezone.utc)` — NO `datetime.utcnow()` (deprecated)
- **Session management:** session_id en `localStorage` bajo key `mors_session_id`
- **Pinia store en composables:** `useGameLoop` inyecta stores explícitamente — no hace `useStore()` sin argumento
- **ConfirmModal:** se abre desde `useGameLoop.executeAction()` solo para acciones que pueden matarte (`confirmationFor` en `utils/turnRules.ts`)
- **Tailwind custom colors:** `snow`, `ice`, `glacier`, `peak`, `danger`, `warning`, `success`, `mors`, `death-zone`

---

## Fuentes

- Diseño completo: `mvp.md` (root)
- Backend: `mors-backend/README.md`
- Frontend: `mors-frontend/README.md`