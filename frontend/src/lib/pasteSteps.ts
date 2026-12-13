/** The paste helper's sequence: picture 1, its caption, picture 2, … (a picture with no caption has one step). */

export interface PasteImage {
  slot_id: string
  number: number
  total: number
  label: string
  caption: string
  marker: string
  png_url: string
}

export interface PasteStep {
  kind: 'image' | 'caption'
  image: PasteImage
}

export function pasteSteps(images: PasteImage[]): PasteStep[] {
  return images.flatMap((image) => {
    const steps: PasteStep[] = [{ kind: 'image', image }]
    if (image.caption.trim()) steps.push({ kind: 'caption', image })
    return steps
  })
}

export const stepKey = (step: PasteStep) => `${step.kind}:${step.image.slot_id}`

/** What the button copies next, e.g. "Copy image 2 of 6" or "Copy caption 2". */
export function stepLabel(step: PasteStep): string {
  return step.kind === 'image' ? `Copy image ${step.image.number} of ${step.image.total}` : `Copy caption ${step.image.number}`
}

/** Where to paste what was just copied, in the platform's editor. */
export function stepHint(step: PasteStep, platform: string): string {
  if (step.kind === 'caption') {
    return platform === 'medium'
      ? `Click “Type caption for image” under image ${step.image.number} and paste.`
      : `Click the caption under image ${step.image.number} and paste.`
  }
  return platform === 'medium'
    ? `In Medium, select the line “${step.image.marker}” (triple-click) and paste.`
    : `Put the cursor where image ${step.image.number} goes and paste.`
}

/** The step after `index`, or -1 at the end. */
export const nextIndex = (steps: PasteStep[], index: number) => (index + 1 < steps.length ? index + 1 : -1)
