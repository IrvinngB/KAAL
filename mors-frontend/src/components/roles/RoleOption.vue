<script setup lang="ts">
import { computed } from 'vue'
import GameIcon from '@/components/shared/GameIcon.vue'
import { ICONS, type IconName } from '@/components/gameplay/icons'
import type { RoleCatalogEntry } from '@/api/types'
import { DIFFICULTY } from '@/utils/roles'

const props = defineProps<{ role: RoleCatalogEntry; open: boolean }>()
defineEmits<{ choose: [] }>()

const icon = computed<IconName>(() => (props.role.id in ICONS ? (props.role.id as IconName) : 'hp'))
const difficulty = computed(() => DIFFICULTY[props.role.difficulty])

/** 100 es el máximo sin rol. La barra va de 80 a 120 para que se note la diferencia. */
const stats = computed(() =>
  (
    [
      ['HP', 'hp', props.role.max_hp, 'text-danger'],
      ['Stamina', 'stamina', props.role.max_stamina, 'text-warning'],
      ['Voluntad', 'willpower', props.role.max_willpower, 'text-ice'],
    ] as const
  ).map(([label, id, value, color]) => ({
    label,
    id,
    value,
    color,
    width: Math.min(100, Math.max(4, ((value - 80) / 40) * 100)),
  })),
)

const effort = computed(() => {
  const pct = Math.round((props.role.stamina_cost_multiplier - 1) * 100)
  if (pct === 0) return 'Cada acción cuesta la stamina normal.'
  return `Cada acción cuesta ${Math.abs(pct)}% ${pct < 0 ? 'menos' : 'más'} stamina.`
})

const kit = computed(() => {
  const e = props.role.equipment
  return [
    { icon: 'food' as const, n: e.food_rations, label: 'raciones' },
    { icon: 'camp' as const, n: e.gas_canisters, label: 'de gas' },
    { icon: 'oxygen' as const, n: e.oxygen_tanks, label: e.oxygen_tanks === 1 ? 'tanque' : 'tanques' },
    { icon: 'rope' as const, n: e.rope_sections, label: e.rope_sections === 1 ? 'cuerda' : 'cuerdas' },
  ]
})
/** "Pie firme: riesgo de caída ×0.7" → nombre y efecto. */
const ability = computed(() => {
  const [name = '', ...rest] = props.role.ability.split(': ')
  return rest.length ? { name, effect: rest.join(': ') } : { name: '', effect: props.role.ability }
})
</script>

<template>
  <div class="rounded border" :class="open ? 'border-snow bg-peak' : 'border-edge bg-mors'">
    <button
      class="w-full min-h-14 px-4 flex items-center gap-3 text-left cursor-pointer rounded focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-snow"
      role="radio"
      :aria-checked="open"
      @click="$emit('choose')"
    >
      <GameIcon :name="icon" :class="open ? 'text-signal' : 'text-ice'" />
      <span class="flex-1 font-display font-extrabold leading-none" :class="open ? 'text-[28px]' : 'text-2xl'">{{ role.display_name }}</span>
      <span class="text-sm font-semibold" :class="difficulty.color">{{ difficulty.label }}</span>
    </button>

    <div v-if="open" class="px-4 pb-4 flex flex-col gap-4">
      <p class="text-[15px] leading-relaxed text-ice">{{ role.description }}</p>
      <p class="text-[15px] leading-relaxed">
        <span v-if="ability.name" class="font-semibold">{{ ability.name }}: </span>{{ ability.effect }}
      </p>
      <dl class="flex flex-col gap-2">
        <div v-for="s in stats" :key="s.id" class="flex items-center gap-3 text-[15px]">
          <dt class="w-[68px]">{{ s.label }}</dt>
          <dd class="contents">
            <span class="relative flex-1 h-2.5 bg-line" :class="s.color" aria-hidden="true">
              <span class="absolute inset-y-0 left-0 bg-current" :style="{ width: `${s.width}%` }" />
              <span class="absolute -inset-y-1 left-1/2 w-0.5 bg-snow" />
            </span>
            <span class="w-10 text-right font-mono font-semibold">{{ s.value }}</span>
          </dd>
        </div>
      </dl>
      <p class="text-[15px]" :class="role.stamina_cost_multiplier > 1 ? 'text-danger-soft' : role.stamina_cost_multiplier < 1 ? 'text-success' : 'text-ice'">
        {{ effort }}
      </p>
      <ul class="grid grid-cols-4 gap-2" aria-label="Equipo inicial">
        <li v-for="k in kit" :key="k.icon" class="flex flex-col items-center gap-1 rounded bg-mors py-2 text-[13px] text-ice">
          <GameIcon :name="k.icon" class="size-5" />
          <span><span class="font-mono font-semibold text-snow">{{ k.n }}</span> {{ k.label }}</span>
        </li>
      </ul>
    </div>
  </div>
</template>
