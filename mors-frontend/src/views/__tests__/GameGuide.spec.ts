import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import GameGuide from '@/views/GameGuide.vue'
import * as gameApi from '@/api/game'
import type { GameRules } from '@/api/types'

const push = vi.fn()
vi.mock('vue-router', () => ({ useRouter: () => ({ push }) }))
vi.mock('@/api/game', () => ({ getRules: vi.fn() }))

const RULES: GameRules = {
  altitude: { start: 5200, high: 7000, death_zone: 8000, summit: 8611 },
  night: { starts: 12, day_length: 24, stamina_multiplier: 1.3 },
  advance_gain: 151,
  aggressive: { gain: 283, stamina_multiplier: 1.8, damage_min: 20, damage_max: 35 },
  fixed_ropes: { advances: 3, risk_multiplier: 0.1, stamina_multiplier: 0.6 },
  descend_loss: 200,
  camp: { clear: 40, default: 30, bad_weather: 15, without_food_multiplier: 0.5, lethal_hp: -25 },
  eat: { low: 20, high: 15, death_zone: 10 },
  rest_stamina: 10,
  oxygen: { tank_refill: 30, drain_per_turn: 5, hypoxia_multiplier: 0.5 },
  hypoxia: { high: 4.7, death_zone: 9.7 },
  exhaustion_hp: 5,
  hypothermia: { threshold: 35, hp_per_degree: 2 },
  low_willpower: 30,
  death_zone_willpower: 15,
  weather: { CLEAR: 1, CLOUDY: 1.2, WIND: 1.5, STORM: 2, WHITEOUT: 3 },
  forecast_turns: 3,
}

describe('GameGuide.vue', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(gameApi.getRules).mockResolvedValue(RULES)
  })

  it('muestra los números que manda el backend', async () => {
    const w = mount(GameGuide)
    await flushPromises()
    expect(w.text()).toContain('+151 m')
    expect(w.text()).toContain('+283 m')
    expect(w.text()).toContain('4.7 HP')
    expect(w.text()).toContain('baja 90%')
  })

  it('tiene un botón por capítulo', async () => {
    const w = mount(GameGuide)
    await flushPromises()
    expect(w.findAll('nav button')).toHaveLength(w.findAll('section.chapter').length)
  })

  it('avisa y permite reintentar si falla la carga', async () => {
    vi.mocked(gameApi.getRules).mockRejectedValueOnce(new Error('sin conexión'))
    const w = mount(GameGuide)
    await flushPromises()
    expect(w.get('[role=alert]').text()).toContain('sin conexión')
    await w.get('[role=alert] button').trigger('click')
    await flushPromises()
    expect(w.find('[role=alert]').exists()).toBe(false)
  })
})
