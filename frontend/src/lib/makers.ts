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
    hint: 'Settings → Image work decide who designs it and how often ChatGPT paints.',
    needs: [],
    paints: false,
    model: 'auto',
    medium: 'auto',
  },
  {
    id: 'claude',
    label: 'Claude designs, code draws',
    short: 'Claude',
    hint: 'Claude pitches and designs; code draws it crisp, in the post’s colors.',
    needs: [],
    paints: false,
    model: 'claude',
    medium: 'draw',
  },
  {
    id: 'codex-paint',
    label: 'ChatGPT paints it',
    short: 'ChatGPT painted',
    hint: 'ChatGPT pitches and paints the picture itself with GPT image generation.',
    needs: ['codex'],
    paints: true,
    model: 'codex',
    medium: 'paint',
  },
  {
    id: 'codex',
    label: 'ChatGPT designs, code draws',
    short: 'ChatGPT drawn',
    hint: 'ChatGPT pitches and designs; code draws it.',
    needs: ['codex'],
    paints: false,
    model: 'codex',
    medium: 'draw',
  },
  {
    id: 'gemini',
    label: 'Gemini designs, code draws',
    short: 'Gemini',
    hint: 'Gemini pitches and designs; code draws it.',
    needs: ['gemini'],
    paints: false,
    model: 'gemini',
    medium: 'draw',
  },
  {
    id: 'gemini-paint',
    label: 'Gemini pitches, ChatGPT paints',
    short: 'Gemini + ChatGPT painted',
    hint: 'Gemini pitches the idea; ChatGPT paints it.',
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

/** Kinds GPT can paint; charts, diagrams, screenshots and real-data charts are always drawn by code. */
export function paintable(image: Pick<ImageOut, 'kind'> | null | undefined): boolean {
  return !image || ['hero', 'meme', 'illustration', 'icon'].includes(image.kind)
}

export interface MakerChoice extends MakerInfo {
  /** Why it cannot be picked now ('' when it can). */
  unavailable: string
}

/**
 * Every way to make this picture, with the ones that cannot be used now kept in the list and saying why (so the
 * author always sees what else could make it). `online` is `useImageModels()`.
 */
export function makerChoices(online: readonly string[], image?: Pick<ImageOut, 'kind'> | null): MakerChoice[] {
  const canPaint = paintable(image)
  return MAKERS.filter((m) => canPaint || !m.paints).map((m) => {
    const missing = m.needs.filter((p) => !online.includes(p))
    const names = missing.map((p) => (p === 'codex' ? 'ChatGPT' : 'Gemini')).join(' and ')
    return { ...m, unavailable: missing.length ? `Sign in to ${names} in Settings` : '' }
  })
}

/** The choices that can be used now. */
export function readyMakers(online: readonly string[], image?: Pick<ImageOut, 'kind'> | null): MakerChoice[] {
  return makerChoices(online, image).filter((m) => !m.unavailable)
}
