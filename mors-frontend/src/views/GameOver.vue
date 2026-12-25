<script setup lang="ts">
/** El final: dónde quedaste en la montaña y cuánto faltaba. */
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useGameStore } from '@/stores/gameStore'
import { useGameLoop } from '@/composables/useGameLoop'
import ExpeditionLayout from '@/components/shared/ExpeditionLayout.vue'
import K2Mountain from '@/components/terrain/K2Mountain.vue'
import { SUMMIT_ALTITUDE } from '@/utils/turnRules'

const router = useRouter()
const game = useGameStore()
const { startFresh } = useGameLoop()

const HEADLINES: Record<string, string> = {
  DEAD_EXHAUSTION: 'El cuerpo no dio más',
  DEAD_COLD: 'Te venció el frío',
  DEAD_FALL: 'Caíste',
  DEAD_STORM: 'Te alcanzó la tormenta',
  DEAD_EDEMA: 'Tus pulmones no dieron más',
}
const headline = computed(() => HEADLINES[game.state?.death_cause ?? ''] ?? 'La montaña ganó')
// El último paso puede pasarse de la cumbre y terminar en caída: la montaña mide 8611 m
const toMountain = (m: number) => Math.round(Math.min(m, SUMMIT_ALTITUDE))
const altitude = computed(() => toMountain(game.altitude))
const left = computed(() => SUMMIT_ALTITUDE - altitude.value)
/** Al retomar una partida terminada no hay epitafio: queda lo último que pasó. */
const words = computed(() => (game.epitaph || game.lastNarrative).split('\n\n').filter(Boolean))

async function onRetry() {
  const role = game.state?.role
  await game.endGame()
  await startFresh(role)
  if (game.sessionId) router.push('/game')
}
</script>

<template>
  <ExpeditionLayout v-if="game.state">
    <template #mountain>
      <div class="absolute inset-0">
        <K2Mountain
          class="mourning"
          :altitude="game.altitude"
          :weather="game.state.weather"
          :night="game.isNight"
          fallen
          interactive
          :label="`El K2 en 3D. Quedaste a ${altitude} metros; la línea punteada es lo que faltaba.`"
        >
          <template #climber>
            <span class="font-display font-extrabold text-[23px] xl:text-[28px] leading-none">{{ altitude }} m</span>
          </template>
          <template #fallback>
            <div class="absolute inset-0 bg-peak bg-cover bg-center bg-[url(/images/k2-respaldo.jpg)]" />
          </template>
        </K2Mountain>
      </div>
    </template>

    <div class="my-auto flex flex-col gap-6 xl:gap-8">
      <div class="flex flex-col gap-3">
        <h1 class="font-display font-extrabold text-[44px] xl:text-[64px] leading-[0.95] text-danger-soft text-balance">{{ headline }}</h1>
        <p v-if="left === 0" class="text-lg xl:text-xl">Fue en el último paso, con la cima delante.</p>
        <p v-else class="text-lg xl:text-xl">
          Te faltaban <span class="font-mono font-semibold">{{ left }} m</span> para la cima.
        </p>
      </div>

      <div class="flex flex-col gap-3 text-base xl:text-[17px] leading-relaxed text-ice">
        <p v-for="(p, i) in words" :key="i">{{ p }}</p>
      </div>

      <dl class="grid grid-cols-3 gap-4 border-y border-line py-4">
        <div>
          <dt class="text-sm text-ice">Punto más alto</dt>
          <dd class="font-mono font-semibold text-lg">{{ toMountain(game.maxAltitude) }} m</dd>
        </div>
        <div>
          <dt class="text-sm text-ice">Turnos</dt>
          <dd class="font-mono font-semibold text-lg">{{ game.turn }}</dd>
        </div>
        <div>
          <dt class="text-sm text-ice">Rol</dt>
          <dd class="font-semibold leading-snug">{{ game.roleDisplayName }}</dd>
        </div>
      </dl>

      <div class="flex flex-col gap-3">
        <p v-if="game.error" role="alert" class="text-danger-soft">No se pudo empezar la partida: {{ game.error }}</p>
        <button id="btn-retry" class="cta" :disabled="game.isLoading" @click="onRetry">Volver a intentarlo</button>
        <div class="grid grid-cols-2 gap-3">
          <button class="cta-quiet" @click="router.push('/role-selection')">Cambiar de rol</button>
          <button id="btn-menu" class="cta-quiet" @click="router.push('/')">Ir al menú</button>
        </div>
      </div>
    </div>
  </ExpeditionLayout>
</template>

<style scoped>
.mourning :deep(canvas) {
  filter: saturate(0.5) brightness(0.8);
}
</style>
