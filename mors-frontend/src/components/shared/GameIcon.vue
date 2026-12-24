<script setup lang="ts">
import { ICONS, type IconName } from '@/components/gameplay/icons'

defineProps<{ name: IconName }>()
</script>

<template>
  <svg
    viewBox="0 0 24 24"
    class="size-6 shrink-0 fill-none stroke-current stroke-[1.75]"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <path :d="ICONS[name]" />
  </svg>
</template>
