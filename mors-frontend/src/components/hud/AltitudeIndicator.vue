<script setup lang="ts">
import { computed } from 'vue'
import { useGameStore } from '@/stores/gameStore'
import K2Mountain from '@/components/terrain/K2Mountain.vue'
import terrain from '@/assets/k2-terrain.json'

const game = useGameStore()

const MIN = 5200
const MAX = 8611

// Barra de respaldo (sin WebGL)
const progress = computed(() => Math.min(100, Math.max(0, ((game.altitude - MIN) / (MAX - MIN)) * 100)))
const deathZoneStart = ((8000 - MIN) / (MAX - MIN)) * 100

// Próximo hito de la ruta, para orientar al jugador
const nextCamp = computed(() => {
  const alt = game.altitude
  return terrain.camps.filter((c) => c.alt > alt + 1).sort((a, b) => a.alt - b.alt)[0] ?? null
})
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="flex items-baseline justify-between">
      <h2 class="text-xs uppercase tracking-[0.2em] text-ice/60 font-medium">Altitud</h2>
      <p class="text-xl font-bold font-mono text-snow">
        {{ game.altitude.toFixed(0) }}<span class="text-sm text-ice/60 ml-1">m</span>
      </p>
    </div>

    <div class="relative h-56 -mx-2 rounded-md overflow-hidden bg-abyss/60 border border-line">
      <K2Mountain
        variant="mini"
        :altitude="game.altitude"
        interactive
        :label="`Tu posición en la ruta Abruzzi del K2: ${game.altitude.toFixed(0)} metros`"
      >
        <template #fallback>
          <div class="absolute inset-y-3 left-1/2 -translate-x-1/2 w-12 bg-abyss/50 rounded-lg overflow-hidden border border-white/10">
            <div
              class="absolute left-0 right-0 bg-gradient-to-t from-death-zone/40 to-death-zone/10"
              :style="{ bottom: `${deathZoneStart}%`, height: `${100 - deathZoneStart}%` }"
            />
            <div
              class="absolute bottom-0 left-0 right-0 bg-gradient-to-t from-glacier to-frost transition-all duration-700 ease-out"
              :style="{ height: `${progress}%` }"
            />
            <div
              class="absolute -left-1 w-14 h-0.5 bg-snow shadow-[0_0_8px_rgba(255,255,255,0.8)] transition-all duration-700"
              :style="{ bottom: `${progress}%` }"
            />
          </div>
        </template>
      </K2Mountain>
      <span class="absolute right-2 top-1.5 font-mono text-[9px] uppercase tracking-[0.14em] text-ice/40 pointer-events-none">
        Arrastrá para girar
      </span>
    </div>

    <div class="flex flex-col gap-1 font-mono text-[10px] uppercase tracking-[0.14em]">
      <p v-if="nextCamp" class="text-ice/80">
        Próximo: <span class="text-snow">{{ nextCamp.label }}</span> · {{ nextCamp.alt }} m
      </p>
      <div class="flex flex-wrap gap-x-3 gap-y-1 text-ice/60">
        <span class="flex items-center gap-1.5 whitespace-nowrap"><span class="h-px w-3 bg-warning" />7000 m hipoxia</span>
        <span class="flex items-center gap-1.5 whitespace-nowrap"><span class="h-px w-3 bg-danger" />8000 m zona de la muerte</span>
      </div>
    </div>
  </div>
</template>
