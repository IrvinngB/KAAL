<script setup lang="ts">
/** Las decisiones del turno: moverse (grande) o sostenerse (chico). */
import { computed } from 'vue'
import { useGameStore } from '@/stores/gameStore'
import { useGameLoop } from '@/composables/useGameLoop'
import GameIcon from '@/components/shared/GameIcon.vue'
import type { ActionType } from '@/api/types'
import type { IconName } from '@/components/gameplay/icons'
import { percent, signed } from '@/utils/turnRules'

const selected = defineModel<ActionType>('selected', { required: true })

const game = useGameStore()
const { executeAction } = useGameLoop()

interface ActionDef {
  id: ActionType
  /** Etiqueta según la voluntad: normal, duda, desesperación. */
  labels: [string, string, string]
  short?: string
  icon?: IconName
  stock?: string
  blocked?: string
}

const plural = (n: number, one: string, many: string) => (n === 1 ? `1 ${one}` : `${n} ${many}`)
const items = computed(() => game.state?.consumables)

const NO_ROPE = 'Sin cuerda no podés avanzar en la ventisca'
const moves = computed<ActionDef[]>(() => [
  {
    id: 'ADVANCE_NORMAL',
    labels: ['Avanzar', 'Intentar avanzar…', '¿Para qué avanzar?'],
    blocked: game.canAdvance ? undefined : NO_ROPE,
  },
  {
    id: 'ADVANCE_AGGRESSIVE',
    labels: ['Avance agresivo', 'Forzar el paso…', 'Lanzarse al vacío'],
    short: 'Agresivo',
    blocked: game.canAdvance ? undefined : NO_ROPE,
  },
])
const descend = computed<ActionDef>(() => ({
  id: 'DESCEND',
  labels: ['Descender', 'Quizás bajar…', 'Huir de aquí'],
  icon: 'descend',
}))

const supports = computed<ActionDef[]>(() => {
  const c = items.value
  const list: ActionDef[] = [
    {
      id: 'SECURE_ROUTE',
      labels: ['Asegurar ruta', 'Asegurar la salida…', '¿Tiene sentido?'],
      short: 'Asegurar',
      icon: 'rope',
      stock: plural(c?.rope_sections ?? 0, 'cuerda', 'cuerdas'),
      blocked: game.canSecureRoute ? undefined : 'Sin cuerdas',
    },
    {
      id: 'CAMP',
      labels: ['Acampar', 'Parar un momento…', 'Rendirse al frío'],
      short: 'Acampar',
      icon: 'camp',
      stock: c?.gas_canisters ? `${c.gas_canisters} de gas` : 'Sin gas',
    },
    {
      id: 'USE_OXYGEN',
      labels: ['Usar oxígeno', 'Necesito respirar…', 'El último tanque'],
      short: 'Oxígeno',
      icon: 'oxygen',
      stock: plural(c?.oxygen_tanks ?? 0, 'tanque', 'tanques'),
      blocked: game.canUseOxygen ? undefined : 'Sin tanques',
    },
    {
      id: 'EAT',
      labels: ['Comer', 'Comer algo…', 'La última ración'],
      short: 'Comer',
      icon: 'food',
      stock: plural(c?.food_rations ?? 0, 'ración', 'raciones'),
      blocked: game.canEat ? undefined : 'Sin raciones',
    },
    { id: 'REST', labels: ['Descansar', 'Solo un momento…', 'No puedo más'], short: 'Descansar', icon: 'rest' },
  ]
  if (game.canFreeHeal) {
    list.push({
      id: 'USE_FREE_HEAL',
      labels: ['Curarse', 'Abrir el botiquín…', 'La última jeringa'],
      short: 'Curarse',
      icon: 'heal',
      stock: 'Una sola vez',
    })
  }
  return list
})

const mood = computed(() => (game.willpowerState === 'DESPAIR' ? 2 : game.willpowerState === 'DOUBT' ? 1 : 0))
const previewOf = (id: ActionType) => game.previews[id]
const isOff = (a: ActionDef) => !!a.blocked || previewOf(a.id)?.available === false
const whyOff = (a: ActionDef) => a.blocked ?? previewOf(a.id)?.reason ?? ''

/**
 * "−13 stamina, −10 HP": lo que cuesta o recupera, según el motor.
 * `own` descuenta la hipoxia, que se cobra igual en cualquier acción y ya tiene su aviso.
 */
function cost(id: ActionType, own = false): string {
  const p = previewOf(id)
  if (!p) return ''
  const parts: string[] = []
  if (Math.abs(p.stamina_delta) >= 0.5) parts.push(`${signed(p.stamina_delta)} stamina`)
  const hp = own ? p.hp_delta - p.hypoxia_delta : p.hp_delta
  if (Math.abs(hp) >= (own ? 2 : 0.5)) parts.push(`${signed(hp)} HP`)
  return parts.join(', ')
}
const gain = (id: ActionType) => {
  const d = previewOf(id)?.altitude_delta ?? 0
  return d ? `${signed(d)} m` : ''
}
const fall = (id: ActionType) => previewOf(id)?.fall_chance ?? null
const hurts = (id: ActionType) => (previewOf(id)?.hp_delta ?? 0) <= -20

function choose(a: ActionDef) {
  if (!isOff(a)) selected.value = a.id
}
function run(a: ActionDef) {
  choose(a)
  executeAction(a.id)
}
</script>

<template>
  <div class="deck flex flex-col gap-2 xl:gap-2.5 xl:h-full" :class="{ 'is-despair': mood === 2 }">
    <div class="grid grid-cols-2 xl:grid-cols-[1.1fr_1.15fr_0.95fr] gap-2 xl:gap-2.5 xl:h-[100px]">
      <button
        v-for="a in [...moves, descend]"
        :id="`action-${a.id}`"
        :key="a.id"
        class="action move items-center justify-between gap-2 max-xl:h-[88px] px-2.5 xl:px-4 2xl:px-5"
        :class="[a.id === 'ADVANCE_NORMAL' ? 'main' : '', a.id === 'DESCEND' ? 'hidden xl:flex' : 'flex', selected === a.id && !isOff(a) ? 'chosen' : '']"
        :disabled="isOff(a) || game.isLoading"
        :title="whyOff(a)"
        @click="run(a)"
        @mouseenter="choose(a)"
        @focus="choose(a)"
      >
        <span class="min-w-0 flex flex-col gap-1.5">
          <span class="font-display font-extrabold leading-none text-balance" :class="mood ? 'text-xl xl:text-2xl' : 'text-[25px] xl:text-[28px] 2xl:text-[32px]'">
            <span class="xl:hidden">{{ mood ? a.labels[mood] : (a.short ?? a.labels[0]) }}</span>
            <span class="max-xl:hidden">{{ a.labels[mood] }}</span>
          </span>
          <span v-if="isOff(a)" class="text-[13px] leading-tight">{{ whyOff(a) }}</span>
          <template v-else>
            <span class="xl:hidden flex gap-2.5 text-sm font-semibold leading-none whitespace-nowrap">
              <span class="font-mono">{{ gain(a.id) }}</span>
              <span v-if="fall(a.id) !== null" :class="(fall(a.id) ?? 0) > 0.35 ? 'text-danger-soft' : (fall(a.id) ?? 0) < 0.1 ? 'text-success' : 'text-warning'">
                Caída {{ percent(fall(a.id) ?? 0) }}
              </span>
            </span>
            <span class="font-mono text-xs tracking-tight xl:text-[13px] 2xl:text-sm leading-none whitespace-nowrap">{{ cost(a.id) }}</span>
          </template>
        </span>
        <span v-if="!isOff(a)" class="max-xl:hidden flex flex-col items-end gap-1.5 shrink-0 leading-none">
          <span class="font-mono font-semibold text-lg 2xl:text-xl leading-none whitespace-nowrap">{{ gain(a.id) }}</span>
          <span
            v-if="fall(a.id) !== null"
            class="text-[15px] font-semibold"
            :class="(fall(a.id) ?? 0) > 0.35 ? 'text-danger-soft' : (fall(a.id) ?? 0) < 0.1 ? 'text-success' : 'text-warning'"
          >
            Caída {{ percent(fall(a.id) ?? 0) }}
          </span>
        </span>
      </button>
    </div>

    <div class="supports grid gap-2 xl:gap-2.5 xl:flex-1" :class="supports.length > 5 ? 'grid-cols-4' : 'grid-cols-3'" :style="{ '--n': supports.length }">
      <button
        v-for="a in [...supports, descend]"
        :id="a.id === 'DESCEND' ? 'action-DESCEND-m' : `action-${a.id}`"
        :key="a.id"
        class="action items-center max-xl:h-[54px] px-1.5 gap-1.5 xl:px-2.5 xl:gap-2 2xl:px-3 2xl:gap-2.5"
        :class="[a.id === 'DESCEND' ? 'flex xl:hidden' : 'flex', selected === a.id && !isOff(a) ? 'chosen' : '']"
        :disabled="isOff(a) || game.isLoading"
        :title="whyOff(a)"
        @click="run(a)"
        @mouseenter="choose(a)"
        @focus="choose(a)"
      >
        <GameIcon :name="a.icon ?? 'rest'" class="max-xl:size-5" :class="supports.length > 5 ? 'max-xl:hidden' : ''" />
        <span class="min-w-0 flex flex-col gap-0.5">
          <span class="font-semibold leading-tight xl:text-base" :class="supports.length > 5 ? 'text-[13px]' : 'text-sm'">
            <span class="xl:hidden whitespace-nowrap">{{ a.short ?? a.labels[0] }}</span>
            <span class="max-xl:hidden">{{ !mood && supports.length > 5 ? a.short : a.labels[mood] }}</span>
          </span>
          <span v-if="!isOff(a) && cost(a.id, true)" class="max-xl:hidden font-mono text-xs 2xl:text-[13px] leading-tight whitespace-nowrap" :class="hurts(a.id) ? 'text-danger-soft' : 'text-ice'">
            {{ cost(a.id, true) }}
          </span>
          <span class="xl:text-[13px] leading-tight whitespace-nowrap" :class="[supports.length > 5 ? 'text-[11px]' : 'text-xs', hurts(a.id) ? 'max-xl:text-danger-soft text-ice' : 'text-ice']">
            <template v-if="isOff(a)">{{ whyOff(a) }}</template>
            <template v-else>
              <span class="xl:hidden">{{ hurts(a.id) ? `${signed(previewOf(a.id)?.hp_delta ?? 0)} HP` : (a.stock ?? (gain(a.id) || cost(a.id).split(',')[0])) }}</span>
              <span class="max-xl:hidden">{{ a.stock }}</span>
            </template>
          </span>
        </span>
      </button>
    </div>
  </div>
</template>

<style scoped>
.action {
  text-align: left;
  border-radius: 4px;
  border: 1px solid var(--color-edge);
  background: var(--color-mors);
  color: var(--color-snow);
  cursor: pointer;
  transition: border-color 0.12s ease, background 0.12s ease;
}
.move {
  border-width: 2px;
  background: var(--color-peak);
}
.main {
  border-color: var(--color-signal);
  background: var(--color-signal);
  color: var(--color-abyss);
}
.chosen {
  border-color: var(--color-snow);
}
.action:active:not(:disabled) {
  transform: translateY(1px);
}
.action:focus-visible {
  outline: 2px solid var(--color-snow);
  outline-offset: 2px;
}
.action:disabled {
  cursor: not-allowed;
  border-color: var(--color-line);
  background: var(--color-abyss);
  color: #8493a0;
}
@media (min-width: 1280px) {
  .supports {
    grid-template-columns: repeat(var(--n), minmax(0, 1fr));
  }
}
/* Sin voluntad, al escalador le tiembla el pulso */
@media (prefers-reduced-motion: no-preference) {
  .is-despair .action {
    animation: tremble 5s ease-in-out infinite;
  }
  .is-despair .action:nth-child(odd) {
    animation-delay: 0.3s;
  }
}
@keyframes tremble {
  0%, 88%, 96%, 100% { transform: none; }
  90%, 94% { transform: translateX(-0.5px) rotate(-0.1deg); }
  92% { transform: translateX(0.5px) rotate(0.1deg); }
}
</style>
