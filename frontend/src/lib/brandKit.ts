import type { BrandKit } from '../api/types.gen'

export const MAX_BRAND_COLORS = 8

export const emptyBrandKit: Required<BrandKit> = { style: '', palette: [], font: '', motif: '', ramp: '', surface: '' }

export type Ramp = NonNullable<BrandKit['ramp']>
export type Surface = NonNullable<BrandKit['surface']>

/** The house colour ramps a post (or a series) can pin; '' = take turns as usual. */
export const RAMPS: [Ramp, string][] = [
  ['', 'Take turns (varied)'],
  ['inferno', 'Inferno (warm)'],
  ['viridis', 'Viridis (cool)'],
  ['magma', 'Magma (pink to cream)'],
]

/** Backgrounds the opening image and meme are drawn on; '' = alternate light and dark. */
export const SURFACES: [Surface, string][] = [
  ['', 'Alternate light and dark'],
  ['white', 'White'],
  ['paper', 'Paper'],
  ['light_gray', 'Light gray'],
  ['slate', 'Slate'],
  ['charcoal', 'Charcoal'],
  ['near_black', 'Near black'],
  ['ink_black', 'Ink black'],
]

export function brandKitOf(kit: BrandKit | null | undefined): Required<BrandKit> {
  return { ...emptyBrandKit, ...kit, palette: [...(kit?.palette ?? [])] }
}

export function isEmptyBrandKit(kit: BrandKit): boolean {
  return !kit.style?.trim() && !kit.font?.trim() && !kit.motif?.trim() && !kit.palette?.length && !kit.ramp && !kit.surface
}
