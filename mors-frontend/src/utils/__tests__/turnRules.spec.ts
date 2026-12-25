import { describe, expect, it } from 'vitest'
import type { ActionPreview } from '@/api/types'
import { confirmationFor, routeProgress, signed, zoneName } from '@/utils/turnRules'

const preview = (over: Partial<ActionPreview> = {}): ActionPreview => ({
  available: true,
  reason: null,
  stamina_delta: -13,
  hp_delta: 0,
  hypoxia_delta: 0,
  altitude_delta: 150,
  fall_chance: null,
  fixed_ropes: false,
  ends_turn: true,
  ...over,
})

describe('confirmationFor', () => {
  it('no frena un avance normal', () => {
    expect(confirmationFor('ADVANCE_NORMAL', preview(), 80, false)).toBeNull()
  })
  it('confirma el avance agresivo con riesgo real de caída', () => {
    const c = confirmationFor('ADVANCE_AGGRESSIVE', preview({ fall_chance: 0.21 }), 80, false)
    expect(c?.danger).toBe(false)
    expect(c?.message).toContain('21%')
  })
  it('no confirma el avance agresivo sobre cuerdas fijas', () => {
    expect(confirmationFor('ADVANCE_AGGRESSIVE', preview({ fall_chance: 0.02, fixed_ropes: true }), 80, false)).toBeNull()
  })
  it('avisa cuando la acción deja sin HP', () => {
    expect(confirmationFor('REST', preview({ hp_delta: -9.7 }), 9, false)?.danger).toBe(true)
    expect(confirmationFor('REST', preview({ hp_delta: -9.7 }), 10, false)).toBeNull()
  })
  it('avisa al acampar sin gas en tormenta', () => {
    expect(confirmationFor('CAMP', preview(), 90, true)?.danger).toBe(true)
  })
  it('sin previews no bloquea el turno', () => {
    expect(confirmationFor('EAT', undefined, 50, false)).toBeNull()
  })
})

describe('presentación', () => {
  it('nombra la zona según la altitud', () => {
    expect([5200, 6000, 7000, 8000].map(zoneName)).toEqual([
      'Aproximación',
      'Zona de transición',
      'Altitud extrema',
      'Zona de la muerte',
    ])
  })
  it('mide el avance entre 0 y 100', () => {
    expect(routeProgress(5000)).toBe(0)
    expect(routeProgress(8611)).toBe(100)
  })
  it('usa signo menos tipográfico', () => {
    expect(signed(-13.2)).toBe('−13')
    expect(signed(150)).toBe('+150')
  })
})
