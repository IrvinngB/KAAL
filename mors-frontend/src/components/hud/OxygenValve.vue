<script setup lang="ts">
import { computed } from 'vue'
import { useGameStore } from '@/stores/gameStore'
import GameIcon from '@/components/shared/GameIcon.vue'

const game = useGameStore()
const pct = computed(() => Math.round(game.state?.consumables.oxygen_pct ?? 0))
const open = computed(() => !!game.state?.consumables.oxygen_valve_open && pct.value > 0)
const label = computed(() => (pct.value === 0 ? 'Sin oxígeno' : open.value ? 'Válvula abierta' : 'Válvula cerrada'))
</script>

<template>
  <button
    id="action-TOGGLE_OXYGEN"
    class="h-11 rounded bg-abyss flex items-center gap-2 pl-2 pr-3 text-left cursor-pointer xl:w-full xl:gap-2.5 xl:border xl:border-edge xl:pl-2.5 xl:pr-3.5 hover:border-ice disabled:cursor-not-allowed focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-snow"
    :aria-pressed="open"
    :disabled="game.isLoading || pct === 0"
    title="Abrir o cerrar la válvula no gasta turno. Abierta, reduce la hipoxia a la mitad y consume oxígeno."
    @click="game.takeTurn('TOGGLE_OXYGEN')"
  >
    <GameIcon name="oxygen" class="max-xl:size-[22px]" :class="pct > 0 ? 'text-glacier' : 'text-ice'" />
    <span class="flex flex-col xl:flex-row xl:items-center xl:flex-1 leading-tight">
      <span class="text-[15px]">
        <span class="hidden xl:inline">Oxígeno</span><span class="xl:hidden font-mono font-semibold text-sm">O₂</span>
        <span class="font-mono font-semibold text-sm xl:text-base ml-1 xl:ml-2.5" :class="pct <= 20 ? 'text-danger-soft' : ''">{{ pct }}%</span>
      </span>
      <span class="text-xs xl:text-[15px] xl:ml-auto" :class="open ? 'text-glacier' : 'text-ice'">{{ label }}</span>
    </span>
  </button>
</template>
