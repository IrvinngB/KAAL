<script setup lang="ts">
/** Lo último que pasó, sobre la montaña. La bitácora completa se abre aparte. */
import { computed, onUnmounted, ref, watch } from 'vue'
import { useGameStore } from '@/stores/gameStore'

defineEmits<{ open: [] }>()

const game = useGameStore()

const paragraphs = computed(() => (game.state?.narrative_log.at(-1) ?? '').split('\n\n').filter(Boolean))
const text = computed(() => paragraphs.value[0] ?? 'La expedición comienza en silencio.')

// Se escribe letra a letra; más lento cuando falta voluntad
const typed = ref(0)
let timer: ReturnType<typeof setInterval> | null = null
const stop = () => {
  if (timer) clearInterval(timer)
  timer = null
}
watch(
  text,
  (t) => {
    stop()
    if (window.matchMedia?.('(prefers-reduced-motion: reduce)').matches) {
      typed.value = t.length
      return
    }
    typed.value = 0
    const speed = game.willpowerState === 'DESPAIR' ? 48 : game.willpowerState === 'DOUBT' ? 34 : 18
    timer = setInterval(() => {
      typed.value++
      if (typed.value >= t.length) stop()
    }, speed)
  },
  { immediate: true },
)
onUnmounted(stop)
</script>

<template>
  <button
    class="w-full min-h-11 flex items-center gap-3 text-left cursor-pointer xl:flex-col xl:items-start xl:gap-1.5 xl:rounded xl:bg-abyss xl:px-4 xl:py-3.5 focus-visible:outline-2 focus-visible:outline-snow group"
    @click="$emit('open')"
  >
    <!-- El texto completo reserva el alto: la caja no salta mientras se escribe -->
    <span class="flex-1 text-[15px] leading-[1.35] xl:text-base xl:leading-[1.45] line-clamp-2 xl:line-clamp-4">
      <span class="sr-only">{{ text }}</span>
      <span aria-hidden="true">{{ text.slice(0, typed) }}<span class="opacity-0">{{ text.slice(typed) }}</span></span>
    </span>
    <span
      v-for="(p, i) in paragraphs.slice(1)"
      :key="i"
      class="hidden xl:line-clamp-2 text-[15px] leading-snug text-warning"
    >{{ p }}</span>
    <svg class="xl:hidden size-5 shrink-0 fill-none stroke-ice stroke-[1.75]" viewBox="0 0 24 24" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
      <path d="M6 15l6-6 6 6" />
    </svg>
    <span class="max-xl:sr-only text-sm text-ice underline underline-offset-[3px] group-hover:text-snow">Abrir la bitácora</span>
  </button>
</template>
