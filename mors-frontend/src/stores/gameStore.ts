import { defineStore } from 'pinia'
import { ref, computed } from 'vue'
import type { ActionPreviews, GameState, TurnDeltas, ActionType, WeatherState } from '@/api/types'
import { newGame, postTurn, getState, deleteSession, SessionExpiredError } from '@/api/game'
import { useUiStore } from '@/stores/uiStore'
import router from '@/router'

export const useGameStore = defineStore('game', () => {
  const state = ref<GameState | null>(null)
  const deltas = ref<TurnDeltas | null>(null)
  const lastNarrative = ref<string>('')
  const epitaph = ref<string | null>(null)
  const lastEvent = ref<{ event_type: string; narrative: string } | null>(null)
  const warnings = ref<string[]>([])
  const isLoading = ref(false)
  const error = ref<string | null>(null)
  const isTerminal = ref(false)
  const currentRole = ref<string>('')
  const roleDisplayName = ref<string>('')
  /** Costos y riesgos de cada acción calculados por el motor (no recalcular en el frontend) */
  const previews = ref<ActionPreviews>({})

  const sessionId = computed(() => state.value?.session_id ?? null)
  const status = computed(() => state.value?.status ?? null)
  const turn = computed(() => state.value?.turn ?? 0)
  const altitude = computed(() => state.value?.player?.altitude ?? 5200)
  const maxAltitude = computed(() => state.value?.player?.max_altitude_reached ?? 5200)
  const isNight = computed(() => turn.value % 24 >= 12)
  const inDeathZone = computed(() => altitude.value >= 8000)
  const willpowerState = computed(() => {
    const wp = state.value?.player?.willpower ?? 100
    if (wp < 15) return 'DESPAIR'
    if (wp < 30) return 'DOUBT'
    return 'NORMAL'
  })

  const consumables = computed(() => state.value?.consumables)
  const weather = computed<WeatherState | undefined>(() => state.value?.weather)
  const role = computed(() => state.value?.role)
  const freeHealUsed = computed(() => state.value?.free_heal_used ?? false)

  const canEat = computed(() => (consumables.value?.food_rations ?? 0) > 0)
  const canUseOxygen = computed(() => (consumables.value?.oxygen_tanks ?? 0) > 0)
  const canSecureRoute = computed(() => (consumables.value?.rope_sections ?? 0) > 0)
  const canFreeHeal = computed(() => role.value === 'medico' && !freeHealUsed.value)
  const canAdvance = computed(() => {
    if (weather.value !== 'WHITEOUT') return true
    return (consumables.value?.rope_sections ?? 0) > 0
  })

  /** HP por turno que cuesta la altura ahora mismo (0 bajo 7000 m) */
  const hypoxiaRate = computed(() => state.value?.hypoxia_per_turn ?? 0)
  /** Turnos que quedan al ritmo actual de hipoxia (null si no hay hipoxia) */
  const hypoxiaTurnsLeft = computed(() => {
    const rate = hypoxiaRate.value
    if (rate <= 0 || !state.value) return null
    return Math.ceil(state.value.player.hp / rate)
  })
  /** Turnos de avance agresivo protegidos por cuerdas fijas */
  const fixedRopeTurns = computed(() => state.value?.route_secured ?? 0)

  const isCampLethal = computed(() => {
    const w = weather.value
    const gas = consumables.value?.gas_canisters ?? 0
    return (w === 'STORM' || w === 'WHITEOUT') && gas === 0
  })

  async function startGame(role?: string) {
    isLoading.value = true
    error.value = null
    try {
      const res = await newGame(role)
      state.value = res.state
      lastNarrative.value = res.narrative
      currentRole.value = res.state.role ?? ''
      roleDisplayName.value = res.role_display_name ?? ''
      previews.value = res.previews ?? {}
      deltas.value = null
      lastEvent.value = null
      isTerminal.value = false
    } catch (e) {
      error.value = e instanceof Error ? e.message : 'Failed to start game'
    } finally {
      isLoading.value = false
    }
  }

  async function resumeGame(id: string) {
    isLoading.value = true
    error.value = null
    try {
      const res = await getState(id)
      state.value = res.state
      previews.value = res.previews ?? {}
      currentRole.value = res.state.role ?? ''
      const roleNames: Record<string, string> = {
        sherpa: 'Sherpa',
        clasico: 'Alpinista Clásico',
        investigador: 'Investigador',
        tecnico: 'Escalador Técnico',
        medico: 'Médico de Expedición',
      }
      roleDisplayName.value = roleNames[res.state.role] ?? ''
      const log = res.state.narrative_log
      lastNarrative.value = log[log.length - 1] ?? ''
      deltas.value = null
      lastEvent.value = null
      isTerminal.value = res.state.status !== 'ALIVE'
    } catch (e) {
      if (e instanceof SessionExpiredError) {
        localStorage.removeItem('mors_session_id')
        router.push('/')
        return
      }
      error.value = e instanceof Error ? e.message : 'Failed to resume game'
    } finally {
      isLoading.value = false
    }
  }

  async function takeTurn(action: ActionType) {
    if (!state.value || isLoading.value) return
    isLoading.value = true
    error.value = null
    warnings.value = []
    try {
      const response = await postTurn({ session_id: state.value.session_id, action })
      if (!response.ok) {
        const ui = useUiStore()
        ui.showActionError(response.error)
        return
      }
      const res = response.data
      state.value = res.new_state
      deltas.value = res.deltas
      previews.value = res.previews ?? {}
      lastNarrative.value = res.narrative
      lastEvent.value = res.event
      epitaph.value = res.epitaph ?? null
      warnings.value = res.warnings ?? []
      isTerminal.value = res.is_terminal

      if (res.event) {
        const ui = useUiStore()
        ui.triggerEventBanner(res.event.narrative, res.event.event_type)
      }

      if (res.warnings && res.warnings.length > 0) {
        const ui = useUiStore()
        for (const w of res.warnings) {
          ui.showWarningBanner(w, 6000)
        }
      }
    } catch (e) {
      if (e instanceof SessionExpiredError) {
        localStorage.removeItem('mors_session_id')
        router.push('/')
        return
      }
      error.value = e instanceof Error ? e.message : 'Turn failed'
    } finally {
      isLoading.value = false
    }
  }

  async function endGame() {
    if (state.value) {
      await deleteSession(state.value.session_id).catch(() => {})
    }
    state.value = null
    deltas.value = null
    previews.value = {}
    lastNarrative.value = ''
    epitaph.value = null
    lastEvent.value = null
    isTerminal.value = false
    error.value = null
  }

  return {
    state,
    deltas,
    previews,
    lastNarrative,
    epitaph,
    lastEvent,
    warnings,
    isLoading,
    error,
    isTerminal,
    currentRole,
    roleDisplayName,
    sessionId,
    status,
    turn,
    altitude,
    maxAltitude,
    isNight,
    inDeathZone,
    willpowerState,
    canEat,
    canUseOxygen,
    canSecureRoute,
    canFreeHeal,
    canAdvance,
    isCampLethal,
    hypoxiaRate,
    hypoxiaTurnsLeft,
    fixedRopeTurns,
    startGame,
    resumeGame,
    takeTurn,
    endGame,
  }
})