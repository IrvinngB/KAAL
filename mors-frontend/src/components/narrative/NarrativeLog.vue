<script setup lang="ts">
/** Bitácora completa de la expedición, de lo más nuevo a lo más viejo. */
import { computed } from 'vue'
import { useGameStore } from '@/stores/gameStore'

const game = useGameStore()

const entries = computed(() => {
  const log = (game.state?.narrative_log ?? []).slice(-25)
  return log
    .map((text, i) => {
      const [main = '', ...notes] = text.split('\n\n').filter(Boolean)
      return { main, notes, turn: game.turn - (log.length - 1 - i) }
    })
    .reverse()
})

function formatTurn(turn: number): string {
  if (turn <= 0) return 'Inicio'
  return `Turno ${turn}, ${(turn - 1) % 24 >= 12 ? 'noche' : 'día'}`
}
</script>

<template>
  <div class="flex flex-col h-full min-h-0">
    <h2 class="font-display font-extrabold text-2xl leading-none mb-5 shrink-0">Bitácora</h2>
    <ol class="flex-1 overflow-y-auto pr-2 min-h-0 flex flex-col gap-5">
      <li v-for="(e, i) in entries" :key="e.turn" class="flex flex-col gap-1.5">
        <span class="font-mono text-[13px] text-ice">{{ formatTurn(e.turn) }}</span>
        <p class="text-[15px] leading-relaxed" :class="i === 0 ? 'text-snow' : 'text-ice'">{{ e.main }}</p>
        <p v-for="n in e.notes" :key="n" class="text-[15px] leading-relaxed text-warning">{{ n }}</p>
      </li>
    </ol>
  </div>
</template>
