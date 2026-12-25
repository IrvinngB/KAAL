<script setup lang="ts">
/** La recompensa: el K2 entero con la primera luz y la ruta completa en naranja. */
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useGameStore } from '@/stores/gameStore'
import ExpeditionLayout from '@/components/shared/ExpeditionLayout.vue'
import K2Mountain from '@/components/terrain/K2Mountain.vue'
import { SUMMIT_ALTITUDE } from '@/utils/turnRules'

const router = useRouter()
const game = useGameStore()

// Con la partida en la cima, `epitaph` trae la narrativa de cumbre
const words = computed(() => (game.epitaph || game.lastNarrative).split('\n\n').filter(Boolean))

const verdict = computed(() => {
  const p = game.state?.player
  const score = ((p?.hp ?? 100) + (p?.stamina ?? 100)) / 2
  if (score > 60) return 'Expedición dominante.'
  if (score > 25) return 'Victoria sufrida.'
  return 'Un milagro en la montaña.'
})
const facts = computed(() => [
  { label: 'Turnos', value: game.turn },
  { label: 'HP', value: Math.ceil(game.state?.player.hp ?? 0) },
  { label: 'Stamina', value: Math.ceil(game.state?.player.stamina ?? 0) },
])
</script>

<template>
  <ExpeditionLayout v-if="game.state">
    <template #mountain>
      <K2Mountain :altitude="SUMMIT_ALTITUDE" framing="route" dawn interactive label="El K2 en 3D al amanecer, con la ruta Abruzzi completa hasta la cima">
        <template #climber>
          <span class="font-display font-extrabold text-[23px] xl:text-[28px] leading-none">{{ SUMMIT_ALTITUDE }} m</span>
        </template>
        <template #fallback>
          <div class="absolute inset-0 bg-peak bg-cover bg-center bg-[url(/images/k2-respaldo.jpg)]" />
        </template>
      </K2Mountain>
    </template>

    <div class="my-auto flex flex-col gap-6 xl:gap-8">
      <div class="flex flex-col gap-3">
        <h1 class="font-display font-extrabold text-[52px] xl:text-[80px] leading-[0.92] text-balance">Llegaste a la cima</h1>
        <p class="text-lg xl:text-xl"><span lang="ne">टुप्पोमा पुग्यो</span>. {{ verdict }}</p>
      </div>

      <div class="flex flex-col gap-3 text-base xl:text-[17px] leading-relaxed text-ice">
        <p v-for="(p, i) in words" :key="i" :class="i === 0 ? 'text-snow' : ''">{{ p }}</p>
      </div>

      <dl class="grid grid-cols-[auto_auto_auto_minmax(0,1fr)] gap-x-6 border-y border-line py-4">
        <div v-for="f in facts" :key="f.label">
          <dt class="text-sm text-ice">{{ f.label }}</dt>
          <dd class="font-mono font-semibold text-lg">{{ f.value }}</dd>
        </div>
        <div>
          <dt class="text-sm text-ice">Rol</dt>
          <dd class="font-semibold leading-snug">{{ game.roleDisplayName }}</dd>
        </div>
      </dl>

      <div class="flex flex-col gap-3">
        <button id="btn-new" class="cta" @click="router.push('/role-selection')">Nueva expedición</button>
        <button class="cta-quiet" @click="router.push('/')">Ir al menú</button>
      </div>
    </div>
  </ExpeditionLayout>
</template>
