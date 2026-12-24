<script setup lang="ts">
/** Vitales del escalador, con lo que cambiaría la acción elegida. */
import { computed } from 'vue'
import { useGameStore } from '@/stores/gameStore'
import { useAnimatedStats } from '@/composables/useAnimatedStats'
import GameIcon from '@/components/shared/GameIcon.vue'
import type { ActionPreview } from '@/api/types'
import type { IconName } from '@/components/gameplay/icons'
import { signed } from '@/utils/turnRules'

const props = defineProps<{ preview: ActionPreview | null }>()

const game = useGameStore()
const player = computed(() => game.state?.player ?? null)
const animated = useAnimatedStats(player, ['hp', 'stamina', 'body_temp', 'willpower'])

const TEMP_MIN = 30
const TEMP_MAX = 38

interface Vital {
  id: IconName
  label: string
  text: string
  solid: number
  ghost: number
  bar: string
  low: boolean
  change: string
}

function vital(
  id: IconName,
  label: string,
  bar: string,
  key: 'hp' | 'stamina' | 'body_temp' | 'willpower',
  range: [number, number],
  previewDelta: number,
  turnDelta: number,
  low: (v: number) => boolean,
): Vital {
  const real = player.value?.[key] ?? 0
  const now = animated.value[key] ?? real
  const [min, max] = range
  const pct = (v: number) => ((Math.min(max, Math.max(min, v)) - min) / (max - min)) * 100
  const after = pct(now + previewDelta)
  const decimals = key === 'body_temp' ? 1 : 0
  return {
    id,
    label,
    bar,
    text: key === 'body_temp' ? `${now.toFixed(1)}°` : String(Math.ceil(now)),
    solid: Math.min(pct(now), after),
    ghost: Math.abs(after - pct(now)),
    low: low(real),
    change: Math.abs(turnDelta) >= (decimals ? 0.05 : 0.5) ? signed(turnDelta, decimals) : '',
  }
}

const vitals = computed<Vital[]>(() => {
  const p = player.value
  const d = game.deltas
  return [
    vital('hp', 'HP', 'text-danger', 'hp', [0, p?.max_hp ?? 100], props.preview?.hp_delta ?? 0, d?.hp_delta ?? 0, (v) => v < 35),
    vital('stamina', 'Stamina', 'text-warning', 'stamina', [0, p?.max_stamina ?? 100], props.preview?.stamina_delta ?? 0, d?.stamina_delta ?? 0, (v) => v < 15),
    vital('temp', 'Temp', 'text-frost', 'body_temp', [TEMP_MIN, TEMP_MAX], 0, d?.temp_delta ?? 0, (v) => v < 34),
    vital('willpower', 'Voluntad', 'text-ice', 'willpower', [0, p?.max_willpower ?? 100], 0, d?.willpower_delta ?? 0, (v) => v < 30),
  ]
})
</script>

<template>
  <dl class="grid grid-cols-2 gap-x-[18px] gap-y-2 xl:grid-cols-1 xl:gap-y-0 xl:h-full xl:content-between">
    <div v-for="v in vitals" :key="v.id" class="flex items-center gap-2 xl:gap-3">
      <dt class="flex items-center gap-3">
        <GameIcon :name="v.id" class="max-xl:size-5" :class="v.bar" />
        <span class="max-xl:sr-only xl:w-[68px] text-[15px]">{{ v.label }}</span>
      </dt>
      <dd class="contents">
        <span class="relative flex-1 h-2 xl:h-2.5 bg-line" :class="v.bar" aria-hidden="true">
          <span class="absolute inset-y-0 left-0 bg-current" :style="{ width: `${v.solid}%` }" />
          <span
            v-if="v.ghost > 0.5"
            class="absolute inset-y-0 border-[1.5px] border-current"
            :style="{ left: `${v.solid}%`, width: `${v.ghost}%` }"
          />
        </span>
        <span
          class="relative w-11 xl:w-[62px] text-right font-mono font-semibold text-[15px] xl:text-base leading-tight"
          :class="v.low ? 'text-danger-soft' : 'text-snow'"
        >
          {{ v.text }}
          <span v-if="v.change" :key="game.turn" class="vital-change" aria-hidden="true">{{ v.change }}</span>
        </span>
      </dd>
    </div>
  </dl>
</template>

<style scoped>
.vital-change {
  position: absolute;
  right: 0;
  bottom: 100%;
  padding: 0 4px;
  background: var(--color-abyss);
  font-size: 13px;
  opacity: 0;
  animation: change-rise 2.2s ease-out;
}
@keyframes change-rise {
  0% { opacity: 0; transform: translateY(8px); }
  15%, 70% { opacity: 1; transform: translateY(2px); }
  100% { opacity: 0; transform: translateY(-4px); }
}
</style>
