import { describe, expect, it } from 'vitest'

import type { SeriesPartOut } from '../api/types.gen'
import { costNote, kindLabel, moved, partLabel, toList, unwritten } from './series'

const part = (position: number, state: SeriesPartOut['state']) => ({ project_id: position, position, state, plan: {} }) as SeriesPartOut

describe('series helpers', () => {
  it('moves a part up and down and stops at the ends', () => {
    expect(moved([1, 2, 3], 2, -1)).toEqual([2, 1, 3])
    expect(moved([1, 2, 3], 2, 1)).toEqual([1, 3, 2])
    expect(moved([1, 2, 3], 1, -1)).toEqual([1, 2, 3])
    expect(moved([1, 2, 3], 9, 1)).toEqual([1, 2, 3])
  })

  it('reads a text box as a clean list', () => {
    expect(toList('- Sorting\n\n* Color  \n• Scale\n')).toEqual(['Sorting', 'Color', 'Scale'])
  })

  it('labels parts with their level', () => {
    expect(partLabel({ position: 2, plan: { level: '102' } })).toBe('Part 2 · 102')
    expect(partLabel({ position: 3, plan: {} })).toBe('Part 3')
  })

  it('writes only parts that are planned or failed', () => {
    const parts = [part(1, 'written'), part(2, 'planned'), part(3, 'writing'), part(4, 'error')]
    expect(unwritten(parts).map((p) => p.position)).toEqual([2, 4])
  })

  it('says what writing several parts costs, and names the kind', () => {
    expect(costNote(1)).toMatch(/one full post/)
    expect(costNote(5)).toMatch(/5 full posts/)
    expect(kindLabel('chapters')).toBe('Chapters')
    expect(kindLabel('nope')).toBe('Series')
  })
})
