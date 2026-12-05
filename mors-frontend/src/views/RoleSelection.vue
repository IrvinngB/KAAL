<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useGameStore } from '@/stores/gameStore'
import { useGameLoop } from '@/composables/useGameLoop'
import { getRoles } from '@/api/game'
import type { RoleCatalogEntry } from '@/api/types'

const router = useRouter()
const game = useGameStore()
const { startFresh } = useGameLoop()

interface RoleCard {
  id: string
  name: string
  difficulty: string
  max_hp: number
  max_stamina: number
  max_willpower: number
  stamina_cost_multiplier: number
  equipment: string[]
  ability: string
  description: string
}

// Los roles salen del backend (balance.toml): máximos, equipo y habilidad reales.
const roles = ref<RoleCard[]>([])
const loadError = ref<string | null>(null)

function toCard(r: RoleCatalogEntry): RoleCard {
  const e = r.equipment
  return {
    id: r.id,
    name: r.display_name,
    difficulty: r.difficulty,
    max_hp: r.max_hp,
    max_stamina: r.max_stamina,
    max_willpower: r.max_willpower,
    stamina_cost_multiplier: r.stamina_cost_multiplier,
    equipment: [
      `${e.rope_sections} Cuerda${e.rope_sections === 1 ? '' : 's'}`,
      `${e.oxygen_tanks} Tanque${e.oxygen_tanks === 1 ? '' : 's'} O₂`,
      `${e.food_rations} Raciones`,
      `${e.gas_canisters} Gas`,
    ],
    ability: r.ability,
    description: r.description,
  }
}

onMounted(async () => {
  try {
    roles.value = (await getRoles()).map(toCard)
  } catch (e) {
    loadError.value = e instanceof Error ? e.message : 'No se pudieron cargar los roles'
  }
})

const difficultyColor: Record<string, string> = {
  Easy: 'bg-success/20 text-success border-success/30',
  Normal: 'bg-glacier/20 text-glacier border-glacier/30',
  Medium: 'bg-warning/20 text-warning border-warning/30',
  Hard: 'bg-danger/20 text-danger border-danger/30',
}

async function onSelectRole(roleId: string) {
  await startFresh(roleId)
  if (game.sessionId) router.push('/game')
}

function onBack() {
  router.push('/')
}

function maxClass(value: number): string {
  if (value > 100) return 'text-success'
  if (value < 100) return 'text-danger'
  return 'text-snow'
}

function formatCostMult(mult: number): string {
  if (mult < 1.0) return `−${((1 - mult) * 100).toFixed(0)}%`
  if (mult > 1.0) return `+${((mult - 1) * 100).toFixed(0)}%`
  return 'normal'
}
</script>

<template>
  <div class="relative min-h-screen bg-[#03030a] flex flex-col items-center overflow-hidden px-4 py-8">
    <!-- Background gradient -->
    <div class="absolute inset-0 bg-gradient-to-b from-[#020205] via-[#08081a] to-peak/20" />
    <div class="absolute inset-0 bg-[radial-gradient(ellipse_at_center,transparent_30%,rgba(0,0,0,0.8)_100%)] pointer-events-none z-20" />

    <!-- Content -->
    <div class="relative z-30 w-full max-w-6xl animate-fade-in">
      <!-- Header -->
      <div class="text-center mb-8">
        <h1 class="text-4xl md:text-5xl font-black tracking-[0.15em] text-snow mb-2">
          Elige tu Rol
        </h1>
        <p class="text-ice/50 text-sm tracking-wider">
          Cada rol modifica tus stats iniciales, equipo y habilidades especiales
        </p>
      </div>

      <p v-if="loadError" class="text-center text-danger text-sm mb-4">{{ loadError }}</p>

      <!-- Role Cards Grid -->
      <div class="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5 gap-4 mb-8">
        <div
          v-for="role in roles"
          :key="role.id"
          class="glass-strong rounded-xl p-4 border border-white/10 flex flex-col gap-2.5 backdrop-blur-xl hover:border-white/20 transition-colors duration-200"
        >
          <!-- Name + Difficulty -->
          <div class="flex items-center justify-between">
            <h2 class="text-base font-bold text-snow tracking-wide">{{ role.name }}</h2>
            <span
              class="text-[10px] px-1.5 py-0.5 rounded-full border font-semibold uppercase tracking-wider"
              :class="difficultyColor[role.difficulty]"
            >
              {{ role.difficulty }}
            </span>
          </div>

          <!-- Description -->
          <p class="text-ice/60 text-[11px] leading-relaxed">{{ role.description }}</p>

          <!-- Máximos: el bonus del rol sube (o baja) el tope de cada stat -->
          <div class="flex flex-col gap-1.5">
            <div v-for="stat in [
                { label: 'HP máx', value: role.max_hp },
                { label: 'Stamina máx', value: role.max_stamina },
                { label: 'Voluntad máx', value: role.max_willpower },
              ]"
              :key="stat.label"
              class="flex items-center justify-between text-xs"
            >
              <span class="text-ice/40 uppercase tracking-wider text-[10px]">{{ stat.label }}</span>
              <span class="font-bold text-sm font-mono" :class="maxClass(stat.value)">{{ stat.value }}</span>
            </div>
          </div>

          <!-- Stamina Cost -->
          <div class="flex items-center justify-between text-xs">
            <span class="text-ice/40 uppercase tracking-wider text-[10px]">Costo stamina</span>
            <span
              class="font-bold text-sm"
              :class="role.stamina_cost_multiplier < 1.0 ? 'text-success' : role.stamina_cost_multiplier > 1.0 ? 'text-danger' : 'text-ice/50'"
            >
              {{ formatCostMult(role.stamina_cost_multiplier) }}
            </span>
          </div>

          <!-- Equipment -->
          <div v-if="role.equipment.length > 0" class="flex flex-wrap gap-1">
            <span
              v-for="item in role.equipment"
              :key="item"
              class="text-[10px] bg-ice/10 text-ice/70 px-1.5 py-0.5 rounded"
            >
              {{ item }}
            </span>
          </div>

          <!-- Ability -->
          <div class="text-[11px] text-ice/80 border-t border-white/5 pt-2">
            <span class="text-ice/40 uppercase tracking-wider text-[9px]">Habilidad:</span>
            <span class="block mt-0.5 leading-snug">{{ role.ability }}</span>
          </div>

          <!-- Select Button -->
          <button
            class="btn-primary w-full text-xs tracking-widest uppercase font-semibold py-2.5 mt-1"
            @click="onSelectRole(role.id)"
          >
            Seleccionar
          </button>
        </div>
      </div>

      <!-- Back Button -->
      <div class="text-center">
        <button
          class="text-ice/50 hover:text-snow transition-colors duration-200 text-sm tracking-wider"
          @click="onBack"
        >
          ← Volver al Menú
        </button>
      </div>
    </div>
  </div>
</template>
