import type { ImageOut, RedrawIn } from '../api/types.gen'

/** Who designs an image's work for one job: 'auto' follows Settings -> Image work. */
export type ImageRoute = NonNullable<RedrawIn['model']>
/** How the picture is made: painted by ChatGPT, drawn by code, or as the model and Settings decide. */
export type ImageMedium = NonNullable<RedrawIn['medium']>

/**
 * One way to make a picture, as the author picks it: who designs it and how it is made, in one choice. Every image
 * dialog offers the same list, so exploring another model is one pick (or "Compare models" for several at once).
 */
export type Maker = 'auto' | 'claude' | 'codex-paint' | 'codex' | 'gemini' | 'gemini-paint'

export interface MakerInfo {
  id: Maker
  label: string
  short: string
  hint: string
  /** The optional models it needs signed in. */
  needs: ('codex' | 'gemini')[]
  /** It paints the picture with GPT image generation (only some kinds can be painted). */
  paints: boolean
  model: ImageRoute
  medium: ImageMedium
}

export const MAKERS: MakerInfo[] = [
  {
    id: 'auto',
    label: 'Auto',
    short: 'Auto',
    hint: 'The app picks, following Settings → Image work.',
    needs: [],
    paints: false,
    model: 'auto',
    medium: 'auto',
  },
  {
    id: 'claude',
    label: 'Claude: precise drawing',
    short: 'Claude',
    hint: 'Claude designs it and the app draws it: sharp text, exact labels, the post’s colors. No people or animals.',
    needs: [],
    paints: false,
    model: 'claude',
    medium: 'draw',
  },
  {
    id: 'codex-paint',
    label: 'ChatGPT: painted picture',
    short: 'ChatGPT painted',
    hint: 'ChatGPT’s image generator makes it: richer and more illustrated, but small details and words can come out wrong.',
    needs: ['codex'],
    paints: true,
    model: 'codex',
    medium: 'paint',
  },
  {
    id: 'codex',
    label: 'ChatGPT: precise drawing',
    short: 'ChatGPT drawn',
    hint: 'ChatGPT designs it and the app draws it: sharp text and exact labels. No people or animals.',
    needs: ['codex'],
    paints: false,
    model: 'codex',
    medium: 'draw',
  },
  {
    id: 'gemini',
    label: 'Gemini: precise drawing',
    short: 'Gemini',
    hint: 'Gemini designs it and the app draws it: sharp text and exact labels. No people or animals.',
    needs: ['gemini'],
    paints: false,
    model: 'gemini',
    medium: 'draw',
  },
  {
    id: 'gemini-paint',
    label: 'Gemini’s idea, ChatGPT paints',
    short: 'Gemini + ChatGPT painted',
    hint: 'New ideas come from Gemini; ChatGPT’s image generator makes the picture.',
    needs: ['gemini', 'codex'],
    paints: true,
    model: 'gemini',
    medium: 'paint',
  },
]

const BY_ID = new Map(MAKERS.map((m) => [m.id, m]))

export function makerInfo(id: Maker): MakerInfo {
  return BY_ID.get(id) ?? MAKERS[0]
}

/** What the server is sent for a choice. */
export function makerRequest(id: Maker): { model: ImageRoute; medium: ImageMedium } {
  const { model, medium } = makerInfo(id)
  return { model, medium }
}

/** What a maker menu needs to know about the image: why ChatGPT may not paint it ('' or missing = it may). */
export type MakerImage = Pick<ImageOut, 'paint_blocked'>

export interface MakerChoice extends MakerInfo {
  /** Why it cannot be picked now, short enough for a menu ('' when it can). */
  unavailable: string
  /** It is ruled out for this image (not just waiting for a sign-in): the full reason. */
  blocked: string
}

/**
 * Every way to make this picture, with the ones that cannot be used now kept in the list and saying why (so the
 * author always sees what else could make it). `online` is `useImageModels()`.
 */
export function makerChoices(online: readonly string[], image?: MakerImage | null): MakerChoice[] {
  return MAKERS.map((m) => {
    const blocked = m.paints ? (image?.paint_blocked ?? '') : ''
    if (blocked) return { ...m, blocked, unavailable: 'not for this image' }
    const missing = m.needs.filter((p) => !online.includes(p))
    const names = missing.map((p) => (p === 'codex' ? 'ChatGPT' : 'Gemini')).join(' and ')
    return { ...m, blocked: '', unavailable: missing.length ? `Sign in to ${names} in Settings` : '' }
  })
}

/** The choices that can be used now. */
export function readyMakers(online: readonly string[], image?: MakerImage | null): MakerChoice[] {
  return makerChoices(online, image).filter((m) => !m.unavailable)
}
