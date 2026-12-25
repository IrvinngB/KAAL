<script setup lang="ts">
/** Panel de un lado, el K2 del otro (arriba en móvil). Roles, muerte, cima y guía. */
defineProps<{
  /** En móvil la montaña queda fija arriba mientras se lee. */
  pinned?: boolean
}>()
</script>

<template>
  <div class="min-h-dvh bg-abyss text-snow flex flex-col xl:grid xl:h-dvh xl:grid-cols-[minmax(480px,34vw)_minmax(0,1fr)] xl:overflow-hidden">
    <div class="shrink-0 xl:order-2 xl:h-dvh xl:relative"
      :class="pinned ? 'sticky top-0 z-10 h-[32dvh] min-h-[200px]' : 'relative h-[38dvh] min-h-[220px]'">
      <slot name="mountain" />
    </div>
    <main class="relative flex-1 flex flex-col px-4 pt-5 pb-[max(20px,env(safe-area-inset-bottom))] mx-auto w-full max-w-2xl xl:max-w-none xl:min-h-0 xl:overflow-y-auto xl:px-10 xl:py-9">
      <slot />
    </main>
  </div>
</template>
