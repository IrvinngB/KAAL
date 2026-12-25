<script setup lang="ts">
/**
 * La guía es un ascenso: cada capítulo ocurre a una altitud y la montaña acompaña.
 * Los números salen del backend (GET /game/rules); acá no se copia ninguno.
 */
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { getRules } from '@/api/game'
import type { GameRules, WeatherState } from '@/api/types'
import ExpeditionLayout from '@/components/shared/ExpeditionLayout.vue'
import GuideRow from '@/components/guide/GuideRow.vue'
import K2Mountain from '@/components/terrain/K2Mountain.vue'
import { signed, WEATHER_LABEL } from '@/utils/turnRules'

const router = useRouter()

const rules = ref<GameRules | null>(null)
const loadError = ref<string | null>(null)

interface Chapter {
  id: string
  title: string
  altitude: number
  weather: WeatherState
  night: boolean
}
const chapters = computed<Chapter[]>(() => {
  const a = rules.value?.altitude
  if (!a) return []
  return [
    { id: 'turno', title: 'Cada turno cuenta', altitude: a.start, weather: 'CLEAR', night: false },
    { id: 'subir', title: 'Subir', altitude: 5800, weather: 'CLEAR', night: false },
    { id: 'recuperarte', title: 'Recuperarte', altitude: 6300, weather: 'CLOUDY', night: true },
    { id: 'clima', title: 'Leer el clima', altitude: 6700, weather: 'STORM', night: false },
    { id: 'altura', title: 'La altura mata', altitude: a.high + 60, weather: 'CLEAR', night: false },
    { id: 'zona', title: 'Zona de la muerte', altitude: a.death_zone + 60, weather: 'WIND', night: true },
    { id: 'plan', title: 'Tu plan de ataque', altitude: a.summit, weather: 'CLEAR', night: false },
  ]
})
const activeId = ref('turno')
const active = computed(() => chapters.value.find((c) => c.id === activeId.value) ?? chapters.value[0] ?? null)

const less = (mult: number) => `${Math.round((1 - mult) * 100)}%`
const more = (mult: number) => `${Math.round((mult - 1) * 100)}%`
const WEATHERS: WeatherState[] = ['CLEAR', 'CLOUDY', 'WIND', 'STORM', 'WHITEOUT']

// ----- Capítulo a la vista: el último cuyo título pasó la línea de lectura -----
let raf = 0
function track() {
  raf = 0
  // En móvil la montaña tapa el tercio de arriba: la línea va más abajo
  const wide = window.matchMedia?.('(min-width: 1280px)').matches
  const line = window.innerHeight * (wide ? 0.33 : 0.6)
  let current = chapters.value[0]?.id
  for (const c of chapters.value) {
    const top = document.getElementById(c.id)?.getBoundingClientRect().top
    if (top !== undefined && top <= line) current = c.id
  }
  if (current) activeId.value = current
}
function onScroll() {
  if (!raf) raf = requestAnimationFrame(track)
}
function goTo(id: string) {
  const reduced = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  document.getElementById(id)?.scrollIntoView({ behavior: reduced ? 'auto' : 'smooth', block: 'start' })
}

async function load() {
  loadError.value = null
  try {
    rules.value = await getRules()
    await nextTick()
    track()
  } catch (e) {
    loadError.value = e instanceof Error ? e.message : 'sin conexión'
  }
}
onMounted(() => {
  // En captura: en escritorio desplaza el panel; en móvil, la página
  document.addEventListener('scroll', onScroll, { capture: true, passive: true })
  load()
})
onBeforeUnmount(() => {
  document.removeEventListener('scroll', onScroll, { capture: true })
  if (raf) cancelAnimationFrame(raf)
})
</script>

<template>
  <ExpeditionLayout pinned>
    <template #mountain>
      <K2Mountain
        :altitude="active?.altitude ?? 5200"
        :weather="active?.weather"
        :night="active?.night"
        framing="route"
        label="El K2 en 3D. El punto sube por la ruta Abruzzi a medida que avanzás en la guía."
      >
        <template #climber>
          <span class="font-display font-extrabold text-[23px] xl:text-[28px] leading-none">{{ active?.altitude ?? 5200 }} m</span>
        </template>
        <template #fallback>
          <div class="absolute inset-0 bg-peak bg-cover bg-center bg-[url(/images/k2-respaldo.jpg)]" />
        </template>
      </K2Mountain>
    </template>

    <button
      class="self-start h-11 -mt-3 text-[15px] text-ice underline underline-offset-[3px] hover:text-snow cursor-pointer focus-visible:outline-2 focus-visible:outline-snow"
      @click="router.push('/')"
    >
      Volver al menú
    </button>
    <h1 class="font-display font-extrabold text-[44px] xl:text-[56px] leading-[0.95]">Guía de supervivencia</h1>

    <div v-if="loadError" role="alert" class="mt-6 rounded bg-death-zone p-4 flex flex-col items-start gap-3">
      <p>No se pudo cargar la guía: {{ loadError }}</p>
      <button class="btn-secondary" @click="load">Reintentar</button>
    </div>
    <p v-else-if="!rules" class="mt-6 text-ice">Abriendo la guía…</p>

    <template v-else>
      <nav class="mt-5 flex flex-wrap gap-2" aria-label="Capítulos">
        <button
          v-for="c in chapters"
          :key="c.id"
          class="min-h-11 rounded border px-3 text-[15px] cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-snow"
          :class="c.id === activeId ? 'border-snow bg-peak' : 'border-edge text-ice hover:border-ice'"
          :aria-current="c.id === activeId ? 'true' : undefined"
          @click="goTo(c.id)"
        >
          {{ c.title }}
        </button>
      </nav>

      <section id="turno" class="chapter">
        <h2>Cada turno cuenta</h2>
        <p>
          Ganás si llegás a los {{ rules.altitude.summit }} m con vida; no hace falta bajar. Cada acción gasta un turno, y cada turno
          es una hora.
        </p>
        <p>
          Desde la hora {{ rules.night.starts }} es de noche, hasta que empieza el día siguiente. Avanzar de noche cuesta
          {{ more(rules.night.stamina_multiplier) }} más stamina y hace más frío.
        </p>
        <ul>
          <GuideRow icon="hp" name="HP" color="text-danger">
            En cero morís, y no se recupera solo. El único que puede curarse es el Médico, una vez por expedición.
          </GuideRow>
          <GuideRow icon="stamina" name="Stamina" color="text-warning">
            Es lo que gastás para moverte. En cero podés seguir, pero perdés {{ rules.exhaustion_hp }} HP por turno.
          </GuideRow>
          <GuideRow icon="temp" name="Temperatura" color="text-frost">
            Baja sola. Con menos de {{ rules.hypothermia.threshold }}° perdés {{ rules.hypothermia.hp_per_degree }} HP por turno por
            cada grado que te falte.
          </GuideRow>
          <GuideRow icon="willpower" name="Voluntad">
            Con menos de {{ rules.low_willpower }} todo te cansa más, y es más fácil que algo salga mal.
          </GuideRow>
        </ul>
      </section>

      <section id="subir" class="chapter">
        <h2>Subir</h2>
        <ul>
          <GuideRow icon="ascend" name="Avanzar" :value="`${signed(rules.advance_gain)} m`" color="text-signal">
            El paso seguro: no hay riesgo de caída.
          </GuideRow>
          <GuideRow icon="ascend" name="Avance agresivo" :value="`${signed(rules.aggressive.gain)} m`" color="text-signal">
            Podés caer y perder entre {{ rules.aggressive.damage_min }} y {{ rules.aggressive.damage_max }} HP. El riesgo crece con el
            cansancio, el mal clima y cada avance agresivo seguido.
          </GuideRow>
          <GuideRow icon="rope" name="Asegurar ruta" value="1 cuerda">
            Deja cuerdas fijas para los {{ rules.fixed_ropes.advances }} turnos siguientes.
          </GuideRow>
          <GuideRow icon="descend" name="Descender" :value="`${signed(-rules.descend_loss)} m`">
            Cansa poco. Sirve para escapar de la altura cuando te falta aire.
          </GuideRow>
        </ul>
        <div class="tip">
          <h3>La jugada clave</h3>
          <p>
            Asegurá la ruta y encadená {{ rules.fixed_ropes.advances }} avances agresivos. Sobre cuerdas fijas, el riesgo de caída baja
            {{ less(rules.fixed_ropes.risk_multiplier) }} y el avance cuesta {{ less(rules.fixed_ropes.stamina_multiplier) }} menos
            stamina.
          </p>
        </div>
      </section>

      <section id="recuperarte" class="chapter">
        <h2>Recuperarte</h2>
        <ul>
          <GuideRow icon="camp" name="Acampar" value="1 ración, 1 gas">
            Recuperás {{ rules.camp.clear }} de stamina con cielo despejado, {{ rules.camp.default }} con nubes o viento y
            {{ rules.camp.bad_weather }} en tormenta. También te calienta. De noche rinde algo menos y, sin comida, la stamina que recuperás baja
            {{ less(rules.camp.without_food_multiplier) }}.
          </GuideRow>
          <GuideRow icon="food" name="Comer" value="1 ración">
            {{ signed(rules.eat.low) }} de stamina. Arriba el cuerpo aprovecha menos: {{ signed(rules.eat.high) }} desde
            {{ rules.altitude.high }} m y {{ signed(rules.eat.death_zone) }} desde {{ rules.altitude.death_zone }} m.
          </GuideRow>
          <GuideRow icon="rest" name="Descansar" :value="`${signed(rules.rest_stamina)} stamina`">
            No gasta provisiones, pero te baja un poco la voluntad.
          </GuideRow>
        </ul>
        <div class="tip is-danger">
          <h3>Nunca acampes sin gas en tormenta</h3>
          <p>
            Tampoco en ventisca. Perdés {{ Math.abs(rules.camp.lethal_hp) }} HP, te congelás y no recuperás nada.
          </p>
        </div>
      </section>

      <section id="clima" class="chapter">
        <h2>Leer el clima</h2>
        <p>El clima multiplica lo que te cuesta moverte.</p>
        <ul>
          <GuideRow
            v-for="w in WEATHERS"
            :key="w"
            :icon="w"
            :name="WEATHER_LABEL[w]"
            :value="`×${rules.weather[w]}`"
            :color="w === 'STORM' || w === 'WHITEOUT' ? 'text-danger-soft' : undefined"
          >
            <template v-if="w === 'WHITEOUT'">
              Solo podés avanzar si llevás al menos una cuerda en la mochila. Las que ya fijaste no cuentan: guardá una.
            </template>
          </GuideRow>
        </ul>
        <p>
          Arriba de la pantalla ves los próximos {{ rules.forecast_turns }} turnos, con su porcentaje de acierto. Baja cuanto más lejos
          está el turno, y también de noche, con mal tiempo y en altura. El Investigador ve más lejos y con más acierto.
        </p>
      </section>

      <section id="altura" class="chapter">
        <h2>La altura mata</h2>
        <p>
          Desde los {{ rules.altitude.high }} m perdés {{ rules.hypoxia.high }} HP por turno, hagas lo que hagas. Es la hipoxia, y es el
          reloj de la partida.
        </p>
        <ul>
          <GuideRow icon="oxygen" name="Válvula de oxígeno" value="No gasta turno" color="text-glacier">
            Abierta, la hipoxia te quita {{ less(rules.oxygen.hypoxia_multiplier) }} menos y te cansás menos al moverte. Consume
            {{ rules.oxygen.drain_per_turn }}% de oxígeno por turno.
          </GuideRow>
          <GuideRow icon="oxygen" name="Usar oxígeno" value="1 tanque" color="text-glacier">
            Suma {{ rules.oxygen.tank_refill }}% a tu reserva y te sube la voluntad. No abre la válvula: eso lo hacés vos.
          </GuideRow>
        </ul>
        <div class="tip">
          <h3>Descansá antes, no acá</h3>
          <p>
            Debajo de {{ rules.altitude.high }} m la altura no te quita HP. Recuperá la stamina ahí abajo y cruzá la línea con las barras
            llenas.
          </p>
        </div>
      </section>

      <section id="zona" class="chapter">
        <h2>Zona de la muerte</h2>
        <p>
          Desde los {{ rules.altitude.death_zone }} m la hipoxia te quita {{ rules.hypoxia.death_zone }} HP por turno. Además, cada turno
          acá arriba hace más probable una alucinación, una congelación o un edema.
        </p>
        <p>
          La primera vez que entrás, la adrenalina te da {{ signed(rules.death_zone_willpower) }} de voluntad. Aprovechala: acá solo se
          sube.
        </p>
      </section>

      <section id="plan" class="chapter">
        <h2>Tu plan de ataque</h2>
        <ol class="flex flex-col gap-4 text-[17px] leading-relaxed list-decimal pl-6 marker:font-mono marker:text-signal">
          <li>Subí tranquilo hasta cerca de {{ rules.altitude.high }} m y esperá una ventana de buen clima.</li>
          <li>Llegá ahí con stamina llena, cuerdas y oxígeno. Lo que gastes abajo te falta arriba.</li>
          <li>Abrí la válvula, asegurá la ruta y encadená avances agresivos.</li>
          <li>Guardá una cuerda por si te agarra una ventisca.</li>
          <li>Pasados los {{ rules.altitude.death_zone }} m no te detengas.</li>
        </ol>
        <button id="btn-roles" class="cta mt-4" @click="router.push('/role-selection')">Elegir quién sube</button>
      </section>
    </template>
  </ExpeditionLayout>
</template>

<style scoped>
.chapter {
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding-top: 56px;
  scroll-margin-top: calc(max(32dvh, 200px) - 24px);
}
.chapter:last-of-type {
  min-height: 62dvh;
}
.chapter h2 {
  font: 800 36px/1 var(--font-display);
}
.chapter > p {
  font-size: 17px;
  line-height: 1.6;
}
.chapter > ul {
  border-bottom: 1px solid var(--color-line);
}
.tip {
  border-radius: 4px;
  padding: 16px;
  background: var(--color-peak);
}
.tip h3 {
  margin-bottom: 6px;
  font: 800 24px/1 var(--font-display);
  color: var(--color-signal-soft);
}
.tip p {
  line-height: 1.6;
}
.tip.is-danger {
  background: var(--color-death-zone);
}
.tip.is-danger h3 {
  color: var(--color-snow);
}
@media (min-width: 1280px) {
  .chapter {
    padding-top: 72px;
    scroll-margin-top: 0;
  }
  .chapter:last-of-type {
    min-height: 82dvh;
  }
}
</style>
