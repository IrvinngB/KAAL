import type { RoleCatalogEntry } from '@/api/types'

type Difficulty = RoleCatalogEntry['difficulty']

export const DIFFICULTY: Record<Difficulty, { label: string; color: string; order: number }> = {
  Easy: { label: 'Fácil', color: 'text-success', order: 0 },
  Normal: { label: 'Normal', color: 'text-glacier', order: 1 },
  Medium: { label: 'Exigente', color: 'text-warning', order: 2 },
  Hard: { label: 'Difícil', color: 'text-danger-soft', order: 3 },
}

export const byDifficulty = (a: RoleCatalogEntry, b: RoleCatalogEntry) =>
  DIFFICULTY[a.difficulty].order - DIFFICULTY[b.difficulty].order
