<script setup lang="ts">
/** Quién sube. Los roles salen del backend (balance.toml): no hay números acá. */
import { computed, nextTick, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useGameStore } from '@/stores/gameStore'
import { useGameLoop } from '@/composables/useGameLoop'
import { getRoles } from '@/api/game'
import type { RoleCatalogEntry } from '@/api/types'
import ExpeditionLayout from '@/components/shared/ExpeditionLayout.vue'
import RoleOption from '@/components/roles/RoleOption.vue'
import K2Mountain from '@/components/terrain/K2Mountain.vue'
import { byDifficulty } from '@/utils/roles'
import { START_ALTITUDE } from '@/utils/turnRules'

const router = useRouter()
const game = useGameStore()
const { startFresh } = useGameLoop()

const roles = ref<RoleCatalogEntry[]>([])
const selectedId = ref('')
const selected = computed(() => roles.value.find((r) => r.id === selectedId.value) ?? null)
const loading = ref(true)
const loadError = ref<string | null>(null)

async function load() {
  loading.value = true
  loadError.value = null
  try {
    roles.value = [...(await getRoles())].sort(byDifficulty)
    selectedId.value = roles.value[0]?.id ?? ''
  } catch (e) {
    loadError.value = e instanceof Error ? e.message : 'No se pudieron cargar los roles'
  } finally {
    loading.value = false
  }
}
onMounted(load)

/** Al cerrarse el rol anterior la lista se corre: que el elegido quede a la vista. */
async function choose(id: string) {
  selectedId.value = id
  await nextTick()
  document.getElementById(`rol-${id}`)?.scrollIntoView?.({ block: 'nearest' })
}

async function onStart() {
  if (!selected.value) return
  await startFresh(selected.value.id)
  if (game.sessionId) router.push('/game')
}
</script>

<template>
  <ExpeditionLayout>
    <template #mountain>
      <K2Mountain :altitude="START_ALTITUDE" framing="route" interactive label="El K2 en 3D con toda la ruta Abruzzi, del campo base a la cima">
        <template #climber>
          <span class="font-display font-extrabold text-[23px] xl:text-[28px] leading-none">{{ START_ALTITUDE }} m</span>
        </template>
        <template #fallback>
          <div class="absolute inset-0 bg-peak bg-cover bg-center bg-[url(/images/k2-respaldo.jpg)]" />
        </template>
      </K2Mountain>
    </template>

    <button
      class="self-start h-11 -mt-3 text-[15px] text-ice underline underline-offset-[3px] hover:text-snow cursor-pointer focus-visible:outline-2 focus-visible:outline-snow"
      @click="router.push('/')"
    >
      Volver al menú
    </button>
    <h1 class="font-display font-extrabold text-[44px] xl:text-[56px] leading-none mb-5">¿Quién sube?</h1>

    <div v-if="loadError" role="alert" class="rounded bg-death-zone p-4 flex flex-col items-start gap-3">
      <p>No se pudieron cargar los roles: {{ loadError }}</p>
      <button class="btn-secondary" @click="load">Reintentar</button>
    </div>
    <p v-else-if="loading" class="text-ice">Preparando la expedición…</p>

    <div v-else class="flex flex-col gap-2" role="radiogroup" aria-label="Rol">
      <RoleOption v-for="r in roles" :id="`rol-${r.id}`" :key="r.id" class="scroll-mt-4 scroll-mb-24" :role="r" :open="r.id === selectedId" @choose="choose(r.id)" />
    </div>

    <div v-if="selected" class="sticky bottom-0 mt-auto -mx-4 px-4 pt-4 pb-1 xl:-mx-10 xl:px-10 xl:-bottom-9 xl:pb-9 bg-abyss">
      <p v-if="game.error" role="alert" class="mb-3 text-danger-soft">No se pudo empezar la partida: {{ game.error }}</p>
      <button id="btn-start" class="cta" :disabled="game.isLoading" @click="onStart">Subir como {{ selected.display_name }}</button>
    </div>
  </ExpeditionLayout>
</template>
