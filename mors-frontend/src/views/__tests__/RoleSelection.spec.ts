import { describe, it, expect, vi, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import RoleSelection from '@/views/RoleSelection.vue'
import * as gameApi from '@/api/game'
import type { RoleCatalogEntry } from '@/api/types'

vi.mock('vue-router', () => ({
  useRouter: () => ({ push: vi.fn() }),
}))

// gameStore importa el router de la app; no hace falta uno real en estos tests
vi.mock('@/router', () => ({ default: { push: vi.fn() } }))

vi.mock('@/api/game', () => ({
  newGame: vi.fn(),
  getRoles: vi.fn(),
  SessionExpiredError: class extends Error {},
}))

vi.mock('@/composables/useGameLoop', () => ({
  useGameLoop: () => ({
    startFresh: vi.fn(async (role?: string) => {
      const gameStore = useGameStore()
      await gameStore.startGame(role)
    }),
    startOrResume: vi.fn(),
    executeAction: vi.fn(),
    confirmAction: vi.fn(),
  }),
}))

import { useGameStore } from '@/stores/gameStore'

function role(
  id: string,
  display_name: string,
  difficulty: RoleCatalogEntry['difficulty'],
  max: [number, number, number],
  ability: string,
): RoleCatalogEntry {
  return {
    id,
    display_name,
    difficulty,
    description: `Descripción de ${display_name}`,
    max_hp: max[0],
    max_stamina: max[1],
    max_willpower: max[2],
    stamina_cost_multiplier: 1.0,
    equipment: { food_rations: 10, gas_canisters: 5, oxygen_tanks: 1, rope_sections: 3 },
    ability,
  }
}

const CATALOG: RoleCatalogEntry[] = [
  role('sherpa', 'Sherpa', 'Easy', [105, 115, 95], 'Pie firme: riesgo de caída ×0.7'),
  role('clasico', 'Alpinista Clásico', 'Hard', [105, 105, 105], 'Sin habilidad especial'),
  role('investigador', 'Investigador', 'Medium', [95, 95, 115], 'Meteorólogo: pronóstico de 5 turnos'),
  role('tecnico', 'Escalador Técnico', 'Normal', [100, 100, 100], 'Técnica vertical'),
  role('medico', 'Médico de Expedición', 'Medium', [95, 90, 115], 'Botiquín'),
]

async function mountView() {
  const wrapper = mount(RoleSelection, { global: { stubs: ['router-link'] } })
  await flushPromises()
  return wrapper
}

describe('RoleSelection.vue', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    vi.clearAllMocks()
    vi.mocked(gameApi.getRoles).mockResolvedValue(CATALOG)
  })

  it('renders the page title', async () => {
    const wrapper = await mountView()
    expect(wrapper.text()).toContain('¿Quién sube?')
  })

  it('lists the roles from the backend, easiest first and in Spanish', async () => {
    const wrapper = await mountView()
    expect(gameApi.getRoles).toHaveBeenCalledOnce()
    const options = wrapper.findAll('[role=radio]').map((o) => o.text())
    expect(options).toHaveLength(CATALOG.length)
    expect(options[0]).toContain('Sherpa')
    expect(options[0]).toContain('Fácil')
    expect(options.at(-1)).toContain('Alpinista Clásico')
    expect(options.at(-1)).toContain('Difícil')
    expect(wrapper.text()).not.toMatch(/Easy|Medium|Hard/)
  })

  it('shows maxima and ability of the chosen role', async () => {
    const wrapper = await mountView()
    expect(wrapper.text()).toContain('115') // Sherpa: 100 + 15
    expect(wrapper.text()).toContain('riesgo de caída ×0.7')
    await wrapper.findAll('[role=radio]').find((o) => o.text().includes('Médico'))!.trigger('click')
    expect(wrapper.text()).toContain('90') // Médico: 100 − 10
    expect(wrapper.text()).toContain('Botiquín')
    expect(wrapper.get('#btn-start').text()).toBe('Subir como Médico de Expedición')
  })

  it('renders "Volver" button', async () => {
    const wrapper = await mountView()
    expect(wrapper.text()).toContain('Volver')
  })

  it('shows an error when the roles cannot be loaded', async () => {
    vi.mocked(gameApi.getRoles).mockRejectedValue(new Error('sin conexión'))
    const wrapper = await mountView()
    expect(wrapper.text()).toContain('sin conexión')
  })

  it('calls newGame with the selected role', async () => {
    const mockNewGame = vi.mocked(gameApi.newGame)
    mockNewGame.mockResolvedValue({
      session_id: 'test-123',
      state: { session_id: 'test-123', role: 'sherpa' } as never,
      narrative: 'Welcome',
      role_display_name: 'Sherpa',
      role_difficulty: 'Easy',
      previews: {},
    })

    const wrapper = await mountView()
    await wrapper.get('#btn-start').trigger('click')
    await flushPromises()

    expect(mockNewGame).toHaveBeenCalledWith('sherpa')
  })
})
