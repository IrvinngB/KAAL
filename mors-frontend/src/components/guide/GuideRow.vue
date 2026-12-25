<script setup lang="ts">
/** Una regla: icono, nombre, número y explicación. */
import GameIcon from '@/components/shared/GameIcon.vue'
import type { IconName } from '@/components/gameplay/icons'

defineProps<{ icon: IconName; name: string; value?: string; color?: string }>()
</script>

<template>
  <li class="grid grid-cols-[24px_minmax(0,1fr)_auto] gap-x-3 gap-y-1 py-3 border-t border-line">
    <GameIcon :name="icon" :class="color ?? 'text-ice'" />
    <h3 class="font-semibold text-[17px] leading-6">{{ name }}</h3>
    <span v-if="value" class="font-mono font-semibold leading-6">{{ value }}</span>
    <p class="col-start-2 col-span-2 text-[15px] leading-relaxed text-ice"><slot /></p>
  </li>
</template>
