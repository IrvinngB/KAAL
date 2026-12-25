<script setup lang="ts">
/** Panel de un lado, el K2 del otro (arriba en móvil). Roles, muerte y cima. */
</script>

<template>
  <div class="min-h-dvh bg-abyss text-snow flex flex-col xl:grid xl:h-dvh xl:grid-cols-[minmax(480px,34vw)_minmax(0,1fr)] xl:overflow-hidden">
    <div class="relative shrink-0 h-[38dvh] min-h-[220px] xl:order-2 xl:h-dvh">
      <slot name="mountain" />
    </div>
    <main class="relative flex-1 flex flex-col px-4 pt-5 pb-[max(20px,env(safe-area-inset-bottom))] mx-auto w-full max-w-2xl xl:max-w-none xl:min-h-0 xl:overflow-y-auto xl:px-10 xl:py-9">
      <slot />
    </main>
  </div>
</template>
