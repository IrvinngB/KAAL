<script setup lang="ts">
import { computed } from 'vue'
import { useGameStore } from '@/stores/gameStore'

const game = useGameStore()
const severe = computed(() => game.inDeathZone || (game.hypoxiaTurnsLeft ?? 99) <= 6)
</script>

<template>
  <p
    v-if="game.hypoxiaRate > 0"
    class="flex justify-between gap-4 px-4 py-1.5 xl:py-2.5 xl:rounded text-sm xl:text-[15px]"
    :class="severe ? 'bg-death-zone text-white' : 'bg-warning text-abyss'"
    title="El HP no se regenera. Con la válvula de oxígeno abierta perdés la mitad."
  >
    <span class="font-semibold">Hipoxia: −{{ game.hypoxiaRate.toFixed(1) }} HP por turno</span>
    <span v-if="game.hypoxiaTurnsLeft !== null">Te quedan unos {{ game.hypoxiaTurnsLeft }}</span>
  </p>
</template>
