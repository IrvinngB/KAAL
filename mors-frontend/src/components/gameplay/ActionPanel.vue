<script setup lang="ts">
import { computed } from 'vue'
import { useGameStore } from '@/stores/gameStore'
import { useUiStore } from '@/stores/uiStore'
import { useGameLoop } from '@/composables/useGameLoop'
import type { ActionType } from '@/api/types'

const game = useGameStore()
const ui = useUiStore()
const { executeAction } = useGameLoop()

interface ActionDef {
  id: ActionType
  label: string
  labelDoubt: string
  labelDespair: string
  description: string
  costly?: boolean
}

const actions = computed<ActionDef[]>(() => [
  {
    id: 'ADVANCE_NORMAL',
    label: 'Avanzar',
    labelDoubt: 'Intentar avanzar...',
    labelDespair: '¿Para qué avanzar?',
    description: 'Sube aproximadamente 150m',
    costly: false,
  },
  {
    id: 'ADVANCE_AGGRESSIVE',
    label: 'Avanzar Agresivo',
    labelDoubt: 'Forzar el paso...',
    labelDespair: 'Lanzarse al vacío',
    description: 'Sube ~280 m. Con cuerdas fijas, casi sin riesgo',
    costly: true,
  },
  {
    id: 'SECURE_ROUTE',
    label: 'Asegurar Ruta',
    labelDoubt: 'Asegurar la salida...',
    labelDespair: '¿Tiene sentido?',
    description: 'Fija una cuerda: los próximos avances agresivos son seguros',
    costly: true,
  },
  {
    id: 'CAMP',
    label: 'Acampar',
    labelDoubt: 'Descansar un momento',
    labelDespair: 'Rendirse al frío',
    description: 'Recupera stamina y temperatura',
    costly: true,
  },
  {
    id: 'USE_OXYGEN',
    label: 'Usar Oxígeno',
    labelDoubt: 'Necesito respirar...',
    labelDespair: 'El último tanque',
    description: 'Consume 1 tanque O₂, recupera O₂ y voluntad',
    costly: false,
  },
  {
    id: 'EAT',
    label: 'Comer',
    labelDoubt: 'Comer algo...',
    labelDespair: 'La última ración',
    description: 'Recupera stamina',
    costly: false,
  },
  {
    id: 'DESCEND',
    label: 'Descender',
    labelDoubt: 'Quizás bajar...',
    labelDespair: 'Huir de aquí',
    description: 'Baja aproximadamente 200m',
    costly: false,
  },
  {
    id: 'REST',
    label: 'Descansar',
    labelDoubt: 'Solo un momento...',
    labelDespair: 'No puedo más',
    description: 'Recupera stamina en ruta',
    costly: false,
  },
  ...(game.state?.role === 'medico' && !game.state?.free_heal_used ? [{
    id: 'USE_FREE_HEAL' as ActionType,
    label: 'Curación de Emergencia',
    labelDoubt: 'Usar los suministros médicos...',
    labelDespair: 'La última jeringa',
    description: 'Recupera +15 HP (uso único)',
    costly: false,
  }] : []),
])

const movementActionIds = ['ADVANCE_NORMAL', 'ADVANCE_AGGRESSIVE', 'DESCEND']

const movementActions = computed(() => {
  return actions.value.filter(a => movementActionIds.includes(a.id))
})

const survivalActions = computed(() => {
  return actions.value.filter(a => !movementActionIds.includes(a.id))
})

const willpowerState = computed(() => game.willpowerState)

const WEATHER_MODIFIERS: Record<string, number> = {
  CLEAR: 1.0,
  CLOUDY: 1.2,
  WIND: 1.5,
  STORM: 2.0,
  WHITEOUT: 3.0,
}

// Costos y riesgos: los calcula el motor del backend (game.previews), nunca el frontend.
/** Resumen corto bajo el nombre de la acción: lo que cuesta y lo que arriesga. */
function getPreviewLine(actionId: ActionType): string {
  const p = game.previews[actionId]
  if (!p || !p.available) return ''
  const parts: string[] = []
  if (p.stamina_delta !== 0) {
    parts.push(`${p.stamina_delta > 0 ? '+' : '−'}${Math.round(Math.abs(p.stamina_delta))} stamina`)
  }
  if (p.altitude_delta !== 0) {
    parts.push(`${p.altitude_delta > 0 ? '+' : '−'}${Math.abs(p.altitude_delta).toFixed(0)} m`)
  }
  if (p.fall_chance !== null) {
    parts.push(`caída ${(p.fall_chance * 100).toFixed(0)}%${p.fixed_ropes ? ' (cuerdas fijas)' : ''}`)
  }
  if (p.hypoxia_delta < 0 && p.ends_turn) {
    parts.push(`${p.hypoxia_delta.toFixed(1)} HP altura`)
  }
  return parts.join(' · ')
}

function getActionTooltip(actionId: ActionType): string {
  const p = game.previews[actionId]
  if (!p) return ''
  if (!p.available) return p.reason ?? ''
  const lines = [`Si haces esto este turno:`]
  if (p.stamina_delta !== 0) lines.push(`• Stamina: ${p.stamina_delta > 0 ? '+' : ''}${p.stamina_delta.toFixed(1)}`)
  if (p.altitude_delta !== 0) lines.push(`• Altitud: ${p.altitude_delta > 0 ? '+' : ''}${p.altitude_delta.toFixed(0)} m`)
  if (p.hp_delta !== 0) lines.push(`• HP (sin eventos): ${p.hp_delta > 0 ? '+' : ''}${p.hp_delta.toFixed(1)}`)
  if (p.hypoxia_delta < 0) lines.push(`  ↳ por hipoxia: ${p.hypoxia_delta.toFixed(1)}`)
  if (p.fall_chance !== null) {
    lines.push(`• Riesgo de caída: ${(p.fall_chance * 100).toFixed(1)}%`)
    lines.push(p.fixed_ropes ? '  ↳ sobre cuerdas fijas: casi sin riesgo y menos esfuerzo' : '  ↳ asegura la ruta antes para usar cuerdas fijas')
  }
  if (!p.ends_turn) lines.push('• No consume turno')
  return lines.join('\n')
}

function getLabel(action: ActionDef): string {
  if (willpowerState.value === 'DESPAIR') return action.labelDespair
  if (willpowerState.value === 'DOUBT') return action.labelDoubt
  return action.label
}

function isActionDisabled(actionId: ActionType): boolean {
  if (game.isLoading) return true

  switch (actionId) {
    case 'EAT':
      return !game.canEat
    case 'USE_OXYGEN':
      return !game.canUseOxygen
    case 'SECURE_ROUTE':
      return !game.canSecureRoute
    case 'USE_FREE_HEAL':
      return !game.canFreeHeal
    case 'ADVANCE_NORMAL':
    case 'ADVANCE_AGGRESSIVE':
      return !game.canAdvance
    default:
      return false
  }
}

function getDisabledReason(actionId: ActionType): string {
  switch (actionId) {
    case 'EAT':
      return 'Sin raciones de comida disponibles'
    case 'USE_OXYGEN':
      return 'Sin tanques de oxígeno disponibles'
    case 'SECURE_ROUTE':
      return 'Sin cuerdas disponibles'
    case 'USE_FREE_HEAL':
      return game.state?.role !== 'medico'
        ? 'Solo disponible para el Médico de Expedición'
        : 'Curación gratuita ya utilizada'
    case 'ADVANCE_NORMAL':
    case 'ADVANCE_AGGRESSIVE':
      return 'Visibilidad cero por ventisca — se necesita cuerda para avanzar'
    default:
      return ''
  }
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <!-- Validation Error Banner -->
    <Transition name="error-fade">
      <div
        v-if="ui.actionError"
        class="px-3 py-2 rounded-lg border border-danger/40 bg-danger/10 text-xs text-danger flex items-center gap-2"
      >
        <svg class="w-3.5 h-3.5 shrink-0" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" stroke-linecap="round" stroke-linejoin="round">
          <circle cx="12" cy="12" r="10" />
          <line x1="12" y1="8" x2="12" y2="12" />
          <line x1="12" y1="16" x2="12.01" y2="16" />
        </svg>
        <span>{{ ui.actionError }}</span>
        <button
          class="ml-auto text-danger/50 hover:text-danger transition-colors"
          @click="ui.clearActionError()"
        >
          <svg class="w-3 h-3" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" stroke-linecap="round">
            <line x1="18" y1="6" x2="6" y2="18" />
            <line x1="6" y1="6" x2="18" y2="18" />
          </svg>
        </button>
      </div>
    </Transition>

    <!-- Block: Movement Actions -->
    <div class="flex flex-col gap-2 relative">
      <h3 
        class="text-[10px] uppercase tracking-[0.2em] font-bold mb-1 select-none"
        :class="willpowerState === 'DESPAIR' ? 'text-danger/50' : 'text-glacier/60'"
      >
        Movimiento de Ascenso
      </h3>

      <!-- WHITEOUT advance warning -->
      <Transition name="warn-slide">
        <div
          v-if="game.state?.weather === 'WHITEOUT' && !game.canAdvance"
          class="px-3 py-2 rounded-lg border border-danger/30 bg-danger/8 text-[11px] text-danger/90 flex items-start gap-2 mb-1"
        >
          <svg class="w-3.5 h-3.5 shrink-0 mt-0.5" fill="none" stroke="currentColor" stroke-width="2" viewBox="0 0 24 24" stroke-linecap="round" stroke-linejoin="round">
            <path d="M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z" />
            <line x1="12" y1="9" x2="12" y2="13" />
            <line x1="12" y1="17" x2="12.01" y2="17" />
          </svg>
          <span>No podés avanzar sin cuerda asegurada en visibilidad cero</span>
        </div>
      </Transition>

      <div 
        class="flex flex-col gap-1.5 relative"
        :class="game.state?.weather === 'WHITEOUT' ? 'whiteout-blur' : ''"
      >
        <!-- WHITEOUT overlay -->
        <div
          v-if="game.state?.weather === 'WHITEOUT'"
          class="absolute inset-0 z-10 flex items-center justify-center bg-mors/40 backdrop-blur-[1px] rounded-lg"
        >
          <span class="text-xs font-bold text-danger/90 uppercase tracking-wider animate-pulse">
            Visibilidad cero
          </span>
        </div>
        <button
          v-for="action in movementActions"
          :key="action.id"
          :id="'action-' + action.id"
          class="group relative px-3 py-2.5 rounded-lg border transition-all duration-200 text-left overflow-hidden"
          :class="[
            isActionDisabled(action.id)
              ? 'opacity-30 cursor-not-allowed border-white/5 bg-white/[0.02]'
              : game.isLoading
                ? 'opacity-40 cursor-not-allowed border-white/5 bg-white/[0.02]'
                : action.costly
                  ? 'border-warning/30 bg-warning/[0.03] hover:border-warning/50 hover:bg-warning/[0.06] cursor-pointer'
                  : 'border-glacier/15 bg-glacier/[0.02] hover:border-glacier/30 hover:bg-glacier/[0.05] cursor-pointer',
            willpowerState === 'DESPAIR' ? 'despair-button' : '',
          ]"
          :disabled="isActionDisabled(action.id)"
          :title="isActionDisabled(action.id) ? getDisabledReason(action.id) : getActionTooltip(action.id)"
          @click="executeAction(action.id)"
        >
          <!-- Shiny hover effect (only when not disabled) -->
          <div v-if="!isActionDisabled(action.id)" class="absolute inset-0 bg-gradient-to-r from-transparent via-white/5 to-transparent translate-x-[-100%] group-hover:translate-x-[100%] transition-transform duration-700 pointer-events-none" />

          <div class="flex justify-between items-center relative z-10">
            <div>
              <p
                class="text-xs font-semibold tracking-wide transition-all duration-500"
                :class="
                  isActionDisabled(action.id) ? 'text-ice/30' :
                  willpowerState === 'DESPAIR' ? 'text-danger/80' :
                  willpowerState === 'DOUBT'   ? 'text-ice/70' :
                                                 'text-snow'
                "
              >
                {{ getLabel(action) }}
              </p>
              <p class="text-[10px] mt-0.5 leading-tight"
                :class="isActionDisabled(action.id) ? 'text-ice/20' : 'text-ice/45'"
              >{{ action.description }}</p>
              <p v-if="!isActionDisabled(action.id) && getPreviewLine(action.id)" class="text-[10px] mt-0.5 font-mono text-glacier/70 leading-tight">
                {{ getPreviewLine(action.id) }}
              </p>
            </div>
          </div>
        </button>
      </div>
    </div>

    <!-- Block: Survival / Resource Actions -->
    <div class="flex flex-col gap-2">
      <h3 
        class="text-[10px] uppercase tracking-[0.2em] font-bold mb-1 select-none"
        :class="willpowerState === 'DESPAIR' ? 'text-danger/50' : 'text-ice/50'"
      >
        Supervivencia y Soporte
      </h3>
      <div class="flex flex-col gap-1.5">
        <button
          v-for="action in survivalActions"
          :key="action.id"
          :id="'action-' + action.id"
          class="group relative px-3 py-2.5 rounded-lg border transition-all duration-200 text-left overflow-hidden"
          :class="[
            isActionDisabled(action.id)
              ? 'opacity-30 cursor-not-allowed border-white/5 bg-white/[0.02]'
              : game.isLoading
                ? 'opacity-40 cursor-not-allowed border-white/5 bg-white/[0.02]'
                : action.costly
                  ? 'border-warning/30 bg-warning/[0.03] hover:border-warning/50 hover:bg-warning/[0.06] cursor-pointer'
                  : 'border-white/10 bg-white/[0.02] hover:border-white/25 hover:bg-white/[0.06] cursor-pointer',
            willpowerState === 'DESPAIR' ? 'despair-button' : '',
          ]"
          :disabled="isActionDisabled(action.id)"
          :title="isActionDisabled(action.id) ? getDisabledReason(action.id) : getActionTooltip(action.id)"
          @click="executeAction(action.id)"
        >
          <!-- Shiny hover effect (only when not disabled) -->
          <div v-if="!isActionDisabled(action.id)" class="absolute inset-0 bg-gradient-to-r from-transparent via-white/5 to-transparent translate-x-[-100%] group-hover:translate-x-[100%] transition-transform duration-700 pointer-events-none" />

          <div class="flex justify-between items-center relative z-10">
            <div>
              <p
                class="text-xs font-semibold tracking-wide transition-all duration-500"
                :class="
                  isActionDisabled(action.id) ? 'text-ice/30' :
                  willpowerState === 'DESPAIR' ? 'text-danger/80' :
                  willpowerState === 'DOUBT'   ? 'text-ice/70' :
                                                 'text-snow'
                "
              >
                {{ getLabel(action) }}
              </p>
              <p class="text-[10px] mt-0.5 leading-tight"
                :class="isActionDisabled(action.id) ? 'text-ice/20' : 'text-ice/45'"
              >{{ action.description }}</p>
              <p v-if="!isActionDisabled(action.id) && getPreviewLine(action.id)" class="text-[10px] mt-0.5 font-mono text-glacier/70 leading-tight">
                {{ getPreviewLine(action.id) }}
              </p>
            </div>
          </div>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* Error banner transition */
.error-fade-enter-active { transition: all 0.3s ease-out; }
.error-fade-leave-active { transition: all 0.3s ease-in; }
.error-fade-enter-from,
.error-fade-leave-to {
  opacity: 0;
  transform: translateY(-8px);
}

/* Warning slide transition */
.warn-slide-enter-active { transition: all 0.3s ease-out; }
.warn-slide-leave-active { transition: all 0.2s ease-in; }
.warn-slide-enter-from,
.warn-slide-leave-to {
  opacity: 0;
  transform: translateY(-6px);
}

/* DESPAIR: buttons tremble slightly */
.despair-button {
  animation: button-tremble 5s ease-in-out infinite;
}

.despair-button:nth-child(odd) {
  animation-delay: 0.3s;
}

.despair-button:nth-child(3n) {
  animation-delay: 0.7s;
}

@keyframes button-tremble {
  0%, 88%, 100% { transform: translateX(0); }
  90%           { transform: translateX(-0.5px) rotate(-0.1deg); }
  92%           { transform: translateX(0.5px) rotate(0.1deg); }
  94%           { transform: translateX(-0.5px); }
  96%           { transform: translateX(0); }
}
</style>
