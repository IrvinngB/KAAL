<script setup lang="ts">
/**
 * La partida: el K2 es el tablero. Arriba, la montaña (cuánto le queda y qué prepara);
 * abajo, vos (vitales y acciones). Diseño en docs/partida.md.
 */
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { useGameStore } from '@/stores/gameStore'
import { useUiStore } from '@/stores/uiStore'
import { useGameLoop } from '@/composables/useGameLoop'
import MountainPanel from '@/components/hud/MountainPanel.vue'
import VitalsPanel from '@/components/hud/VitalsPanel.vue'
import OxygenValve from '@/components/hud/OxygenValve.vue'
import HypoxiaAlert from '@/components/hud/HypoxiaAlert.vue'
import ActionDeck from '@/components/gameplay/ActionDeck.vue'
import EventBanner from '@/components/gameplay/EventBanner.vue'
import LogCaption from '@/components/narrative/LogCaption.vue'
import LogDrawer from '@/components/narrative/LogDrawer.vue'
import ConfirmModal from '@/components/shared/ConfirmModal.vue'
import K2Mountain from '@/components/terrain/K2Mountain.vue'
import type { ActionType, WeatherState } from '@/api/types'
import { signed, WEATHER_LABEL } from '@/utils/turnRules'

const router = useRouter()
const game = useGameStore()
const ui = useUiStore()
const { confirmAction, startFresh } = useGameLoop()

// ----- Vista previa de la acción elegida -----
const selected = ref<ActionType>('ADVANCE_NORMAL')
const preview = computed(() => {
  const p = game.previews[selected.value]
  return p?.available ? p : null
})
const altitudeGain = computed(() => preview.value?.altitude_delta ?? 0)
const previewAltitude = computed(() => (altitudeGain.value ? game.altitude + altitudeGain.value : null))

// ----- El pronóstico miente: avisar cuando el clima real no fue el anunciado -----
const surprise = ref<WeatherState | null>(null)
let expected: WeatherState | null = null
let surpriseTimer: ReturnType<typeof setTimeout> | undefined
watch(
  () => game.state?.turn,
  () => {
    const s = game.state
    if (!s) return
    clearTimeout(surpriseTimer)
    surprise.value = expected && s.weather !== expected ? s.weather : null
    if (surprise.value) surpriseTimer = setTimeout(() => (surprise.value = null), 5000)
    expected = s.weather_forecast
  },
  { immediate: true },
)

// ----- Lo que tapa el HUD: la escena encuadra la ruta en el resto -----
const header = ref<InstanceType<typeof MountainPanel> | null>(null)
const dock = ref<HTMLElement | null>(null)
const insets = ref({ top: 116, bottom: 236 })
let observer: ResizeObserver | null = null
onMounted(() => {
  const top = header.value?.$el as HTMLElement | undefined
  if (!top || !dock.value) return
  observer = new ResizeObserver(() => {
    insets.value = { top: top.offsetHeight, bottom: dock.value?.offsetHeight ?? 0 }
  })
  observer.observe(top)
  observer.observe(dock.value)
})
onBeforeUnmount(() => {
  observer?.disconnect()
  clearTimeout(surpriseTimer)
})

const logOpen = ref(false)

async function onNewGame() {
  await game.endGame()
  await startFresh()
}

/** La partida queda guardada: "Continuar" la retoma desde el menú. */
function onGoToMenu() {
  router.push('/')
}
</script>

<template>
  <div class="relative min-h-dvh xl:h-dvh flex flex-col overflow-hidden bg-abyss text-snow" :class="{ 'is-despair': game.willpowerState === 'DESPAIR' }">
    <div class="mountain absolute inset-0">
      <K2Mountain
        variant="board"
        interactive
        :altitude="game.altitude"
        :preview-altitude="previewAltitude"
        :weather="game.state?.weather"
        :night="game.isNight"
        :insets="insets"
        :label="`El K2 en 3D. Estás a ${Math.round(game.altitude)} metros en la ruta Abruzzi.`"
      >
        <template #climber>
          <span class="font-display font-extrabold text-[23px] xl:text-[28px] leading-none">{{ Math.round(game.altitude) }} m</span>
          <span v-if="altitudeGain" class="font-mono text-[13px] xl:text-sm text-signal-soft">{{ signed(altitudeGain) }}</span>
        </template>
        <template #fallback>
          <div class="absolute inset-0 bg-peak bg-cover bg-center bg-[url(/images/k2-respaldo.jpg)]" />
        </template>
      </K2Mountain>
    </div>

    <ConfirmModal @confirm="confirmAction" @cancel="ui.closeConfirm" />
    <LogDrawer v-model:open="logOpen" />

    <MountainPanel ref="header" :altitude-gain="altitudeGain" @menu="onGoToMenu" />

    <main class="relative z-10 flex-1 min-h-[190px] pointer-events-none">
      <EventBanner />
      <div class="absolute left-4 bottom-2.5 xl:left-8 xl:bottom-5 xl:w-[368px] flex flex-col items-start gap-2 *:pointer-events-auto">
        <p v-if="ui.actionError" role="alert" class="rounded bg-death-zone px-3 py-2 text-sm">{{ ui.actionError }}</p>
        <p v-if="surprise" role="status" class="rounded bg-warning text-abyss px-3 py-1.5 text-sm font-semibold">
          El pronóstico falló: {{ WEATHER_LABEL[surprise].toLowerCase() }}
        </p>
        <p v-if="game.fixedRopeTurns > 0" class="rounded bg-abyss text-success px-3 py-1.5 text-sm">
          Cuerdas fijas: {{ game.fixedRopeTurns }} turno{{ game.fixedRopeTurns === 1 ? '' : 's' }}
        </p>
        <div class="xl:hidden"><OxygenValve /></div>
        <HypoxiaAlert class="max-xl:hidden w-full" />
        <LogCaption class="max-xl:hidden" @open="logOpen = true" />
      </div>
    </main>

    <section ref="dock" class="relative z-10 bg-abyss xl:h-[236px] xl:px-8 xl:pt-[22px] xl:pb-6 xl:flex xl:gap-10" aria-label="Tu turno">
      <HypoxiaAlert class="xl:hidden" />
      <div class="px-4 pt-2 pb-2.5 xl:p-0 xl:w-[328px] xl:shrink-0 flex flex-col gap-2.5 xl:gap-3">
        <LogCaption class="xl:hidden" @open="logOpen = true" />
        <VitalsPanel :preview="preview" class="xl:flex-1" />
        <div class="max-xl:hidden"><OxygenValve /></div>
      </div>
      <div class="px-4 pb-[max(18px,env(safe-area-inset-bottom))] xl:p-0 xl:flex-1 xl:min-w-0">
        <div v-if="game.isTerminal" class="h-full grid place-items-center">
          <button class="btn-primary" @click="onNewGame">Nueva partida</button>
        </div>
        <ActionDeck v-else v-model:selected="selected" />
      </div>
    </section>
  </div>
</template>

<style scoped>
/* Sin voluntad el mundo pierde color */
.mountain {
  transition: filter 1.5s ease;
}
.is-despair .mountain {
  filter: saturate(0.35) brightness(0.85);
}
</style>
