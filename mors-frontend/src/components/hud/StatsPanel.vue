<script setup lang="ts">
import { computed, toRef } from 'vue'
import StatBar from '@/components/shared/StatBar.vue'
import DeltaIndicator from '@/components/shared/DeltaIndicator.vue'
import { useGameStore } from '@/stores/gameStore'
import { useAnimatedStats } from '@/composables/useAnimatedStats'

const game = useGameStore()

const playerRef = computed(() => game.state?.player ?? null)

const animatedValues = useAnimatedStats(playerRef, ['hp', 'stamina', 'body_temp', 'willpower'])

const hpVal     = computed(() => animatedValues.value.hp     ?? game.state?.player.hp     ?? 100)
const staminaVal = computed(() => animatedValues.value.stamina ?? game.state?.player.stamina ?? 100)
const tempVal   = computed(() => animatedValues.value.body_temp ?? game.state?.player.body_temp ?? 37)
const wpVal     = computed(() => animatedValues.value.willpower ?? game.state?.player.willpower ?? 100)

// Máximos reales del jugador (el rol puede subirlos o bajarlos)
const maxHp       = computed(() => game.state?.player.max_hp ?? 100)
const maxStamina  = computed(() => game.state?.player.max_stamina ?? 100)
const maxWillpower = computed(() => game.state?.player.max_willpower ?? 100)

const hypoxiaSevere = computed(() => (game.hypoxiaTurnsLeft ?? 99) <= 6)
const oxygenFlowing = computed(() => {
  const c = game.state?.consumables
  return !!c && c.oxygen_valve_open && c.oxygen_pct > 0
})
const aggressiveFall = computed(() => game.previews.ADVANCE_AGGRESSIVE?.fall_chance ?? null)
</script>

<template>
  <div class="flex flex-col gap-4">
    <h2 class="text-xs uppercase tracking-[0.2em] text-ice/60 font-medium">Vitales</h2>

    <div class="space-y-3">
      <!-- HP -->
      <div class="relative">
        <StatBar
          label="HP"
          :value="hpVal"
          :max="maxHp"
          color="bg-danger"
          glow-class="stat-bar-glow-danger"
        />
        <div class="absolute right-0 top-0 -mt-4">
          <DeltaIndicator :delta="game.deltas?.hp_delta ?? 0" delta-type="hp" :decimals="1" />
        </div>
      </div>

      <!-- Stamina -->
      <div class="relative">
        <StatBar
          label="Stamina"
          :value="staminaVal"
          :max="maxStamina"
          color="bg-warning"
          glow-class="stat-bar-glow-warning"
        />
        <div class="absolute right-0 top-0 -mt-4">
          <DeltaIndicator :delta="game.deltas?.stamina_delta ?? 0" delta-type="stamina" :decimals="1" />
        </div>
      </div>

      <!-- Temperature -->
      <div class="relative">
        <StatBar
          label="Temp"
          :value="tempVal"
          :min="30"
          :max="42"
          :optimal="37"
          color="bg-frost"
          unit="°C"
          glow-class="stat-bar-glow-glacier"
        />
        <div class="absolute right-0 top-0 -mt-4">
          <DeltaIndicator :delta="game.deltas?.temp_delta ?? 0" delta-type="temp" :decimals="2" unit="°C" />
        </div>
      </div>

      <!-- Willpower -->
      <div class="relative">
        <StatBar
          label="Voluntad"
          :value="wpVal"
          :max="maxWillpower"
          color="bg-ice"
        />
        <div class="absolute right-0 top-0 -mt-4">
          <DeltaIndicator :delta="game.deltas?.willpower_delta ?? 0" delta-type="willpower" :decimals="1" />
        </div>
      </div>

      <!-- Hipoxia: la altura cobra HP cada turno. Esperar arriba mata. -->
      <div
        v-if="game.hypoxiaRate > 0"
        class="flex flex-col gap-1 px-3 py-2 rounded-xl border text-xs mt-1"
        :class="hypoxiaSevere ? 'border-danger/40 bg-danger/10 text-danger animate-pulse' : 'border-warning/30 bg-warning/5 text-warning'"
        title="Sobre 7000 m pierdes HP cada turno. El oxígeno la reduce a la mitad. El HP no se regenera: no te quedes quieto."
      >
        <div class="flex items-center justify-between font-medium">
          <span>Hipoxia{{ oxygenFlowing ? ' (con O₂)' : '' }}</span>
          <span class="font-mono font-bold">−{{ game.hypoxiaRate.toFixed(1) }} HP/turno</span>
        </div>
        <span v-if="game.hypoxiaTurnsLeft !== null" class="text-[10px] opacity-80">
          Al ritmo actual: ~{{ game.hypoxiaTurnsLeft }} turnos de vida
        </span>
      </div>

      <!-- Cuerdas fijas: el avance agresivo es casi seguro mientras duran -->
      <div
        v-if="game.fixedRopeTurns > 0"
        class="flex items-center justify-between px-3 py-2 rounded-xl border border-success/30 bg-success/5 text-xs text-success mt-1"
      >
        <span class="font-medium">Cuerdas fijas</span>
        <span class="font-mono font-bold">{{ game.fixedRopeTurns }} turno{{ game.fixedRopeTurns === 1 ? '' : 's' }}</span>
      </div>

      <!-- Fatiga: cada avance agresivo seguido sube el riesgo de caída -->
      <div
        v-if="game.state?.player.consecutive_aggressive_actions && aggressiveFall !== null"
        class="flex items-center justify-between px-3 py-2 rounded-xl border border-danger/20 bg-danger/5 text-xs text-danger mt-1"
      >
        <span class="font-medium">Fatiga acumulada</span>
        <span class="font-mono font-bold">Caída {{ (aggressiveFall * 100).toFixed(0) }}%</span>
      </div>
    </div>
  </div>
</template>
