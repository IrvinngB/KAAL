# mors-core — el motor de KAAL en Rust

Port 1:1 de la mecánica de `mors-backend` (motor, clima Markov, eventos y orquestación del turno) a Rust, expuesto a Python con PyO3. **Con la misma semilla juega exactamente las mismas partidas que el motor Python, bit a bit.**

## Qué incluye

| Archivo | Qué es | Original en Python |
|---|---|---|
| `src/engine.rs` | `process()`: validación, acciones, tick pasivo y daño | `app/core/game_engine.py` |
| `src/weather.rs` | Cadena de Markov y pronóstico | `app/core/markov_weather.py` |
| `src/events.rs` | Tirada de eventos (sin el texto) | `app/services/event_service.py` |
| `src/sim.rs` | Turno completo, bots y simulación masiva con rayon | `GameService.process_turn` |
| `src/rng.rs` | SplitMix64 con la misma API que `random` | — |
| `src/lib.rs` | Módulo Python `mors_core` | — |

Del lado de Python (`mors-backend/`):

- `bench/sim_py.py`: el mismo simulador sobre el motor Python real.
- `bench/rust_adapter.py`: así se usaría Rust desde FastAPI (GameState ↔ dict ↔ Rust).
- `bench/run_benchmarks.py`: los benchmarks.
- `tests/parity/`: pruebas de paridad Python ↔ Rust.

## Uso

```bash
# Desde la raíz del repo, con el venv activo
cd mors-core && maturin develop --release && cd ..

# Paridad (4.000 partidas completas + turno a turno vía Pydantic)
PYTHONPATH=mors-backend python -m pytest mors-backend/tests/parity -q

# Benchmarks
PYTHONPATH=mors-backend python mors-backend/bench/run_benchmarks.py
cd mors-core && cargo run --release --bin bench -- 100000
```

```python
import mors_core
mors_core.simulate("medico", "balanced", 1_000_000)   # Monte Carlo, libera el GIL
mors_core.play_game("sherpa", "rush", seed=7)          # una partida
mors_core.process_turn(state_dict, "CAMP", seed=123)   # un turno (para la API)
```

## Balance compartido

Todos los números del juego viven en `mors-backend/app/balance.toml`. Python lo valida y lo lee en tiempo de ejecución, y Rust lo incluye al compilar (`src/balance.rs`). Además, todas las funciones aceptan `balance=` (un dict con el mismo esquema) para probar variantes sin recompilar:

```python
from app import balance
variant = balance.CURRENT.with_changes({"events": {"weights": {"death_zone": {"PULMONARY_EDEMA": 0.3}}}})
mors_core.simulate("medico", "balanced", 1_000_000, balance=variant.to_dict())
```

O desde la terminal, con `mors-backend/bench/balance_lab.py --set clave.anidada=valor`.

La paridad también se prueba **con un balance modificado** (6 secciones cambiadas a la vez): si Python y Rust interpretaran distinto un parámetro, el test falla.

## Calibración de dificultad (dic 2026)

**Objetivo** (tasa de cima de un jugador competente): Sherpa (Easy) 60 % · Técnico (Normal) 45 % · Investigador y Médico (Medium) 35 % · Clásico (Hard) 20 %.

**Problema encontrado:** con el balance anterior, un bot paciente ganaba el **96 %** con cualquier rol. Acampaba cada vez que bajaba de 50 de stamina, esperaba en el campamento alto hasta estar casi lleno y cruzaba la zona de la muerte sin parar. Como esperar no costaba nada, la paciencia siempre ganaba y el rol apenas importaba (91–99 %).

**Cambios:**

| | Antes | Ahora |
|---|---|---|
| Hipoxia (nueva) | — | −3 HP/turno desde 7000 m, −6 en la zona de la muerte, ×0,5 con oxígeno |
| Acampar sin comida | recupera igual | recupera la mitad |
| Peso del edema en la zona de la muerte | 0,40 | 0,30 (alucinación y congelamiento 0,35) |
| Sherpa | ×0,85 · 3 tanques | ×0,82 · 2 tanques |
| Técnico | ×0,95 · 3 tanques | ×0,91 · 1 tanque |
| Investigador | ×1,00 · 4 tanques | ×0,99 · 1 tanque |
| Médico | ×1,00 · 4 tanques | ×1,13 · 1 tanque |
| Clásico | ×1,10 · 0 tanques | ×1,13 · 0 tanques |

(×N = `stamina_cost_multiplier`. Las habilidades especiales no cambiaron.)

**Método:** el bot `smart` se re-tunea para cada balance (`bench/calibrate.py::tune_bot`), así se mide a un jugador que se adapta a las reglas. Primero se eligió la hipoxia para que el Clásico, el rol sin habilidad, quedara en 20 %. Después, por rol, se fijaron los tanques (ajuste grueso) y se buscó el multiplicador por bisección (ajuste fino).

**Resultado** (1M de partidas por rol, IC95 % ±0,1):

| Bot | Sherpa | Técnico | Investigador | Médico | Clásico |
|---|---:|---:|---:|---:|---:|
| Experto | 59,4 % | 45,2 % | 34,4 % | 34,7 % | 19,7 % |
| Experto sin pronóstico | 59,6 % | 45,3 % | 34,4 % | 34,8 % | 19,9 % |
| `balanced` (descuidado) | 4,4 % | 2,0 % | 1,2 % | 1,2 % | 0,1 % |

**Hallazgos de diseño pendientes:**

1. **El pronóstico no aporta nada**: el bot gana lo mismo con o sin él. El clima es tan persistente que ver el actual alcanza, así que la habilidad del Investigador está vacía.
2. **Avanzar agresivo y asegurar ruta son acciones dominadas**: el bot experto nunca las usa.
3. **Los bonus positivos de los roles no hacen nada**: +5 HP, +15 stamina o +15 voluntad se recortan a 100 al empezar.
4. **Jugar descuidado ya no alcanza** (`balanced` ≈ 1–4 %). La hipoxia castiga esperar en altura, y el juego tiene que enseñárselo al jugador (UI/narrativa).

## Mecánicas de profundidad (dic 2026, segunda ronda)

Se atacaron los hallazgos de la calibración anterior:

| Problema | Solución | Resultado medido (bot experto) |
|---|---|---|
| Bonus de rol inútiles (se recortaban a 100) | Suben/bajan el **máximo** de cada stat | Sherpa con 115 de stamina, Médico con 90, etc. |
| Avanzar agresivo y asegurar ruta dominadas | **Combo cuerda fija**: tras asegurar, el agresivo tiene caída ×0,1 y cuesta ×0,6 | Se usan en el 16–19 % de las acciones (5 % el Clásico, que tiene una sola cuerda) y suben la tasa media de 41 a 53 % antes de recalibrar |
| La hipoxia mataba sin avisar | Narrativa siempre, avisos, HUD y vista previa por acción | — (UX) |
| El pronóstico no servía | **Ventana de 3 turnos** (5 el Investigador) con cola de clima real oculta | **Sigue sin aportar** (±0,5 pts), ver abajo |

Hipoxia recalibrada a 4,9 / 9,7 HP por turno, y roles dentro de bandas de eficiencia que respetan su identidad (Sherpa ×0,84 < Técnico ×0,87 < Investigador ×0,96 < Médico ×0,97 < Clásico ×1,13). Validación con 1M partidas por rol: **59,9 · 45,4 · 34,5 · 35,1 · 20,1 %**.

### Investigador: aclimatación

Como el pronóstico no aporta, el Investigador pasó a ser **científico de altura**: además de la ventana de 5 turnos, la hipoxia le hace −30 % de daño (`hypoxia_mult = 0.7`). Ahora arranca sin tanques extra (sube aclimatado) y con ×0,98, recalibrado al 34,9 %.

- **La habilidad vale ~9 pts:** con el mismo equipo y sin aclimatación ganaría el 26,0 %.
- **No cambia la estrategia óptima:** el bot tuneado solo para el Investigador juega igual que el general, incluso con un umbral propio para acampar en altura. La ventaja es de **margen**: sobrevive a ventiscas y mala suerte que matan a otros roles. Con jugadores humanos eso pesa más que con un bot óptimo.

### Por qué el pronóstico todavía no aporta

Se probaron ventanas de 1 a 5 turnos, tolerancia a turnos malos, esperar bajo 7000 u 8000 m, clima "de frentes" (menos persistente, tormentas en racha), frío y costo de stamina en tormenta, y un multiplicador de hipoxia por mal clima (`hypoxia.bad_weather_mult`, hasta ×4). En ningún caso el bot ganó más de 0,5 pts usando el pronóstico, ni siquiera con información perfecta (Investigador):

- **El ataque desde 7000 m dura ~8 turnos**, más que cualquier ventana, y una tormenta en el medio solo cuesta algo de stamina.
- **Dentro de la zona de la muerte el pronóstico es el menos fiable** (65–85 %), y el clima actual predice casi igual de bien.

Hacer que el pronóstico importe requiere una decisión de diseño estructural (p. ej., ventanas de cumbre anunciadas con días de anticipación, o eventos pronosticables), no solo números. `bad_weather_mult` queda en 1,0 (neutral) para usarlo en esa iteración.

## Cómo se garantiza la paridad

Python y Rust usan el mismo PRNG (SplitMix64). En los tests, el motor Python recibe esa implementación como `rng` (el motor acepta cualquier objeto con la interfaz de `random`), y en Rust se respetan el orden de las operaciones de punto flotante, el `bisect` de `random.choices` y la suma compensada (Neumaier) que usa `sum()` desde Python 3.12. Resultado: **4.000 partidas (5 roles × 2 bots × 400 semillas) idénticas** y **todos los turnos de 200 partidas idénticos** pasando por el adaptador Pydantic.

## Resultados

Entorno: Python 3.13, Rust 1.97, Linux x86_64, **2 vCPU** (con más núcleos, la columna paralela escala casi lineal).

### 1. Un turno (lo que pasa en cada request)

| Implementación | µs/turno | vs Python original |
|---|---:|---:|
| Python original (`model_copy(deep=True)`) | 96,2 | 1× |
| **Python con copia dirigida (este PR)** | **71,0** | **1,4×** |
| Rust vía adaptador Pydantic (GameState → dict → Rust → GameState) | 13,7 | 7× |
| Rust vía dicts puros | 3,5 | 27× |
| Rust nativo (sin Python) | 0,08 | ~1.200× |

### 2. Endpoint `POST /game/turn` completo (TestClient)

| | p50 | p95 |
|---|---:|---:|
| Antes | 1,60 ms | 2,38 ms |
| Con la copia dirigida en Python | **1,39 ms** | **2,03 ms** |

El motor ya es solo ~5 % del request. Cambiarlo por Rust ahorraría ~57 µs más (≈4 %), a cambio de compilar Rust en el Dockerfile. **No vale la pena para la API.**

### 3. Simulación masiva (bot `balanced`, partidas completas)

| Rol | Python (part/s) | Rust 1 hilo | Rust 2 hilos | Aceleración |
|---|---:|---:|---:|---:|
| sherpa | 266 | 200.949 | 561.241 | ~2.100× |
| clasico | 280 | 213.140 | 557.618 | ~2.000× |
| investigador | 271 | 277.033 | 624.208 | ~2.300× |
| tecnico | 259 | 300.895 | 601.260 | ~2.300× |
| medico | 264 | 299.250 | 547.174 | ~2.100× |

**10 millones de partidas en 10,6 s.** En Python serían unas 10 horas.

## Lo que dicen 10M de partidas sobre el balance

Tasa de cima con 1M de partidas por combinación. Ojo: son bots, no jugadores reales.

| Rol | Dificultad declarada | Bot `balanced` | Bot `rush` | Causa de muerte principal (balanced) |
|---|---|---:|---:|---|
| medico | Medium | **81,9 %** | 0,7 % | Edema 10,8 % |
| sherpa | Easy | 62,3 % | 7,3 % | Edema 24,3 % |
| investigador | Medium | 58,7 % | 0,7 % | Edema 26,3 % |
| tecnico | Normal | 57,4 % | 1,1 % | Edema 27,3 % |
| clasico | Hard | 41,2 % | 1,0 % | Edema 34,0 % |

_Actualizado tras los arreglos de `TOGGLE_OXYGEN` y `death_cause`._

- **El Médico es el rol más fácil, no el Sherpa.** La mitigación del 20 % más la curación gratis le reduce a la mitad las muertes por edema.
- **El edema pulmonar decide la partida**: pesa 0,4 en la zona de la muerte y la probabilidad de evento sube 5 % por turno sobre 8000 m.
- **Ir a lo loco no funciona**: entre 66 y 68 % de las partidas del bot `rush` terminan en caídas (el Sherpa baja a 50 % gracias a su resistencia).

## Hallazgos colaterales en el backend

1. **Bug arreglado**: `generate_narrative` lanzaba `UnboundLocalError` (`willpower_tier`) en cualquier turno con willpower < 50 que tuviera narrativa previa, y el endpoint devolvía 500. Incluye una prueba de regresión.
2. **Rendimiento arreglado**: `model_copy(deep=True)` recorría el `narrative_log` entero en cada turno, así que costaba más mientras más larga la partida (22 µs → 47 µs con 150 entradas). Se cambió por una copia dirigida equivalente (~5 µs, constante).
3. ~~`TOGGLE_OXYGEN` no gasta turno, pero igual avanza el clima, tira un evento y suma `turns_above_8000`.~~ **Arreglado:** ahora es una acción libre de verdad.
4. ~~Acampar en tormenta sin gas marca `DEAD_STORM` aunque el jugador sobreviva.~~ **Arreglado:** `death_cause` solo existe si el jugador está muerto.
5. ~~Tests que ya fallaban~~ **Arreglados:** `test_oxygen_recovery` ahora da tanques al jugador y `test_forecast_reliability_varies` cruza a la noche (antes dependía del azar).

## Paridad tras la unificación del motor

El simulador de Python (`bench/sim_py.py`) ya no replica nada: llama directamente a `app.core.turn.resolve_turn` con un `rng` inyectado. La prueba de paridad compara, por lo tanto, **el código que corre en la API** contra Rust.
