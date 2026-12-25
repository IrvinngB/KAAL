<script setup lang="ts">
import { ref, watch } from 'vue'
import NarrativeLog from '@/components/narrative/NarrativeLog.vue'

const open = defineModel<boolean>('open', { required: true })
const dialog = ref<HTMLDialogElement | null>(null)

watch(open, (v) => {
  if (v) dialog.value?.showModal()
  else dialog.value?.close()
})
</script>

<template>
  <dialog
    ref="dialog"
    class="log-drawer m-0 h-dvh max-h-none w-full max-w-md bg-mors text-snow border-r border-line p-5"
    aria-label="Bitácora"
    @close="open = false"
    @click.self="open = false"
  >
    <div v-if="open" class="relative h-full">
      <button
        class="absolute right-0 -top-2 z-10 h-11 px-3 text-sm text-ice hover:text-snow underline underline-offset-[3px] cursor-pointer"
        @click="open = false"
      >
        Cerrar
      </button>
      <NarrativeLog />
    </div>
  </dialog>
</template>

<style scoped>
.log-drawer::backdrop {
  background: rgb(6 9 12 / 0.6);
}
</style>
