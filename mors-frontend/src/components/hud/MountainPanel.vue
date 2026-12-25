<script setup lang="ts">
/** El rival: cuánto le queda al K2 y qué prepara para los próximos turnos. */
import { computed } from 'vue'
import { useGameStore } from '@/stores/gameStore'
import GameIcon from '@/components/shared/GameIcon.vue'
import KaalSymbol from '@/components/brand/KaalSymbol.vue'
import {
  DEATH_ZONE_ALTITUDE,
  HYPOXIA_ALTITUDE,
  isBadWeather,
  percent,
  routeProgress,
  START_ALTITUDE,
  SUMMIT_ALTITUDE,
  WEATHER_LABEL,
  zoneName,
} from '@/utils/turnRules'

const props = defineProps<{ altitudeGain: number }>()
defineEmits<{ menu: [] }>()

const game = useGameStore()

const done = computed(() => routeProgress(game.altitude))
const gain = computed(() =>
  props.altitudeGain > 0 ? routeProgress(game.altitude + props.altitudeGain) - done.value : 0,
)
const left = computed(() => Math.max(0, Math.round(SUMMIT_ALTITUDE - game.altitude)))
const hypoxiaMark = routeProgress(HYPOXIA_ALTITUDE)
const deathMark = routeProgress(DEATH_ZONE_ALTITUDE)
const forecast = computed(() => game.state?.forecast_window ?? [])
/** El Investigador ve 5 turnos: las fichas van sin icono para que entren. */
const compact = computed(() => forecast.value.length > 3)
const weather = computed(() => WEATHER_LABEL[game.state?.weather ?? 'CLEAR'].toLowerCase())
</script>

<template>
  <header
    class="relative z-20 bg-abyss px-4 pt-2 pb-2.5 grid gap-x-3 gap-y-2.5 items-center grid-cols-[44px_minmax(0,1fr)_auto] xl:h-[116px] xl:px-8 xl:py-0 xl:gap-x-8 xl:grid-cols-[52px_15rem_minmax(0,1fr)_auto]"
  >
    <button
      class="size-11 xl:size-[52px] grid place-items-center rounded-full cursor-pointer focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-snow"
      aria-label="Volver al menú"
      title="Volver al menú"
      @click="$emit('menu')"
    >
      <KaalSymbol simple class="size-9 xl:size-[52px]" label="" aria-hidden="true" />
    </button>

    <div class="min-w-0 flex flex-col gap-0.5">
      <h1
        class="font-display font-extrabold leading-none text-2xl xl:text-[34px]"
        :class="game.inDeathZone ? 'text-danger-soft' : 'text-snow'"
      >
        {{ zoneName(game.altitude) }}
      </h1>
      <p class="text-[13px] xl:text-[15px] leading-tight text-ice">
        Turno {{ game.turn }}, de {{ game.isNight ? 'noche' : 'día' }}, {{ weather }}
      </p>
    </div>

    <p class="xl:hidden text-right text-[13px] leading-tight text-ice">
      <span class="block font-mono font-semibold text-lg leading-tight text-snow">{{ left }} m</span>
      a la cima
    </p>

    <div class="col-span-full xl:col-span-1 flex flex-col gap-2 min-w-0">
      <div class="hidden xl:flex justify-between items-baseline">
        <span class="font-display font-extrabold text-2xl leading-none">K2</span>
        <span class="text-[15px] text-ice">
          Faltan <span class="font-mono font-semibold text-snow">{{ left }} m</span> para la cima
        </span>
      </div>
      <div class="relative h-2.5 xl:h-4 bg-line overflow-hidden" role="img" :aria-label="`Faltan ${left} metros para la cima`">
        <div class="absolute inset-y-0 right-0 bg-snow transition-[width] duration-700" :style="{ width: `${100 - done}%` }" />
        <div class="absolute inset-y-0 bg-signal transition-all duration-300" :style="{ left: `${done}%`, width: `${gain}%` }" />
        <div class="absolute inset-y-0 w-1 bg-warning ring-2 ring-abyss xl:w-[3px] xl:bg-abyss xl:ring-0" :style="{ left: `${hypoxiaMark}%` }" />
        <div class="absolute inset-y-0 w-1 bg-danger ring-2 ring-abyss xl:w-[3px] xl:bg-abyss xl:ring-0" :style="{ left: `${deathMark}%` }" />
      </div>
      <div class="hidden xl:block relative h-[17px] font-mono text-[13px] leading-[17px]" aria-hidden="true">
        <span class="absolute left-0 text-ice">{{ START_ALTITUDE }}</span>
        <span class="absolute text-warning" :style="{ left: `${hypoxiaMark}%` }">{{ HYPOXIA_ALTITUDE }} hipoxia</span>
        <span class="absolute text-danger-soft" :style="{ left: `${deathMark}%` }">{{ DEATH_ZONE_ALTITUDE }}</span>
        <span class="absolute right-0">{{ SUMMIT_ALTITUDE }}</span>
      </div>
    </div>

    <section class="col-span-full xl:col-span-1 flex flex-col gap-2" aria-label="Lo que prepara la montaña">
      <h2 class="hidden xl:block text-sm text-ice">Lo que prepara la montaña</h2>
      <ol class="grid gap-1.5" :style="{ gridTemplateColumns: `repeat(${forecast.length || 1}, minmax(0, 1fr))` }">
        <li
          v-for="(slot, i) in forecast"
          :key="i"
          class="h-11 rounded flex items-center gap-2"
          :class="[
            isBadWeather(slot.weather) ? 'bg-death-zone text-white' : 'bg-peak',
            compact ? 'px-1.5 xl:px-2.5 xl:w-[88px]' : 'px-2 xl:px-2.5 xl:w-[118px]',
          ]"
          :title="`En ${i + 1} turno${i ? 's' : ''}: ${WEATHER_LABEL[slot.weather]}, ${percent(slot.reliability)} de fiabilidad`"
        >
          <GameIcon v-if="!compact" :name="slot.weather" class="max-xl:size-[22px]" />
          <span class="min-w-0 leading-tight">
            <span class="block font-semibold" :class="compact ? 'text-xs xl:text-[13px]' : 'text-[13px]'">
              {{ WEATHER_LABEL[slot.weather] }}
            </span>
            <span class="block font-mono whitespace-nowrap" :class="compact ? 'text-[11px] xl:text-xs' : 'text-xs'">+{{ i + 1 }} {{ percent(slot.reliability) }}</span>
          </span>
        </li>
      </ol>
    </section>
  </header>
</template>
