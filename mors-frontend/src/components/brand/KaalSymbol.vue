<script setup lang="ts">
/**
 * Símbolo de KAAL: la capucha de expedición con gafas naranjas que reflejan el K2
 * y dientes de calavera debajo ("la muerte vestida de alpinista").
 * Geometría del logo "Capucha" (oct 2026). `simple` = versión para tamaños < 48 px.
 */
withDefaults(defineProps<{
  size?: number | string
  accent?: string
  ink?: string
  face?: string
  simple?: boolean
  label?: string
}>(), {
  size: 96,
  accent: 'var(--color-signal)',
  ink: 'var(--color-snow)',
  face: 'var(--color-abyss)',
  simple: false,
  label: 'KAAL',
})
</script>

<template>
  <svg
    viewBox="0 0 240 240"
    :width="size"
    :height="size"
    role="img"
    :aria-label="label"
    class="shrink-0"
  >
    <template v-if="simple">
      <circle cx="120" cy="120" r="112" :fill="ink" />
      <circle cx="120" cy="120" r="78" :fill="face" />
      <rect x="54" y="90" width="132" height="56" rx="26" :fill="accent" />
    </template>
    <template v-else>
      <circle cx="120" cy="120" r="104" :fill="ink" />
      <!-- borde de piel de la capucha -->
      <circle cx="120" cy="120" r="88" fill="none" :stroke="face" stroke-width="26" stroke-dasharray="3 10" />
      <circle cx="120" cy="120" r="72" :fill="face" />
      <!-- gafas de glaciar con el reflejo del K2 -->
      <rect x="62" y="92" width="116" height="46" rx="20" :fill="accent" />
      <polygon points="84,138 102,112 110,120 126,102 156,138" :fill="face" />
      <!-- dientes -->
      <path d="M104 162h32M112 155v14M120 155v14M128 155v14" fill="none" :stroke="ink" stroke-width="3" stroke-linecap="round" />
    </template>
  </svg>
</template>
