import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { ImageOut, RemixDimensionOut } from '../../api/types.gen'
import { buildOnChoices, dependentsOf, remixSummary, remixTwists } from '../../lib/remix'
import { RedrawDialog } from './RedrawDialog'

function image(slot: string, position: number, extra: Partial<ImageOut> = {}): ImageOut {
  return {
    id: position + 1,
    slot_id: slot,
    position,
    kind: 'chart',
    purpose: `Purpose ${slot}`,
    prompt: '',
    alt: '',
    caption: `Caption ${slot}`,
    credit: '',
    provider: 'vega-lite',
    seed: null,
    width: 100,
    height: 100,
    url: null,
    status: 'ready',
    error: null,
    history: [],
    builds_on: '',
    remix: null,
    remix_dimensions: ['palette'],
    ...extra,
  }
}

const DIMENSIONS: RemixDimensionOut[] = [
  {
    id: 'palette',
    label: 'Colors',
    options: [
      { id: 'viridis', label: 'Viridis', swatch: ['#440154', '#21918c', '#fde725'] },
      { id: 'ocean', label: 'Ocean', swatch: [] },
    ],
  },
  {
    id: 'cast',
    label: 'Who is in it',
    options: [
      { id: 'people', label: 'Stylized people', swatch: [] },
      { id: 'dogs', label: 'Dogs', swatch: [] },
    ],
  },
  { id: 'staging', label: 'Staging', options: [{ id: 'wide', label: 'Wide shot', swatch: [] }] },
]

describe('RedrawDialog', () => {
  it('offers only what this image can vary and sends the pins, leaving the rest to chance', async () => {
    const onRemix = vi.fn()
    const hero = image('hero', 0, { kind: 'hero', remix_dimensions: ['palette', 'cast'] })
    render(<RedrawDialog open onClose={() => {}} image={hero} dimensions={DIMENSIONS} onRedraw={onRemix} />)

    // Steer, who makes it and the critique are up front; everything rarer waits under More options.
    expect(screen.queryByLabelText('Colors')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /^More options/ }))
    expect(screen.getByLabelText('Colors')).toBeInTheDocument()
    expect(screen.queryByLabelText('Staging')).not.toBeInTheDocument()
    await userEvent.selectOptions(screen.getByLabelText('Who is in it'), 'dogs')
    await userEvent.click(screen.getByRole('button', { name: 'Redraw' }))
    expect(onRemix).toHaveBeenCalledWith({ cast: 'dogs' }, true, '', 'auto', undefined)

    await userEvent.selectOptions(screen.getByLabelText('Colors'), 'viridis')
    await userEvent.click(screen.getByRole('switch', { name: 'Critique first' }))
    await userEvent.click(screen.getByRole('button', { name: 'Redraw' }))
    expect(onRemix).toHaveBeenLastCalledWith({ cast: 'dogs', palette: 'viridis' }, false, '', 'auto', undefined)
    // No optional model is signed in, so there is no model choice.
    expect(screen.queryByLabelText('Model')).not.toBeInTheDocument()
  })

  it('fills the note from quick steers and toggles them off again', async () => {
    const onRemix = vi.fn()
    render(<RedrawDialog open onClose={() => {}} image={image('img2', 1)} dimensions={DIMENSIONS} onRedraw={onRemix} />)
    await userEvent.click(screen.getByRole('button', { name: 'Simpler' }))
    await userEvent.click(screen.getByRole('button', { name: 'Fewer words' }))
    expect(screen.getByRole('button', { name: 'Simpler' })).toHaveAttribute('aria-pressed', 'true')
    await userEvent.click(screen.getByRole('button', { name: 'Redraw' }))
    expect(onRemix).toHaveBeenCalledWith({}, true, 'Simpler; Fewer words', 'auto', undefined)
    await userEvent.click(screen.getByRole('button', { name: 'Simpler' }))
    await userEvent.click(screen.getByRole('button', { name: 'Redraw' }))
    expect(onRemix).toHaveBeenLastCalledWith({}, true, 'Fewer words', 'auto', undefined)
  })

  it('lists every model, enables the signed-in ones and sends who designs and how it is made', async () => {
    const onRemix = vi.fn()
    render(
      <RedrawDialog open onClose={() => {}} image={image('img2', 1, { kind: 'illustration' })} dimensions={DIMENSIONS} onRedraw={onRemix} online={['codex']} />,
    )
    // Gemini is listed (so the author knows it exists) but cannot be picked until it is signed in.
    expect(screen.getByRole('option', { name: /Gemini: precise drawing \(Sign in to Gemini/ })).toBeDisabled()
    await userEvent.selectOptions(screen.getByLabelText('Who makes it'), 'codex-paint')
    await userEvent.click(screen.getByRole('button', { name: 'Redraw' }))
    expect(onRemix).toHaveBeenCalledWith({}, true, '', 'codex-paint', undefined)
  })

  it('offers painting for a diagram, and greys it out with the reason where numbers must stay exact', async () => {
    const onRemix = vi.fn()
    const diagram = image('img2', 1, { kind: 'diagram', paint_blocked: '' })
    const { unmount } = render(<RedrawDialog open onClose={() => {}} image={diagram} dimensions={DIMENSIONS} onRedraw={onRemix} online={['codex']} />)
    await userEvent.selectOptions(screen.getByLabelText('Who makes it'), 'codex-paint')
    await userEvent.click(screen.getByRole('button', { name: 'Redraw' }))
    expect(onRemix).toHaveBeenCalledWith({}, true, '', 'codex-paint', undefined)
    unmount()

    const why = 'Charts are drawn by code so every value stays exact.'
    const chart = image('img3', 2, { kind: 'chart', paint_blocked: why })
    render(<RedrawDialog open onClose={() => {}} image={chart} dimensions={DIMENSIONS} onRedraw={onRemix} online={['codex']} />)
    expect(screen.getByRole('option', { name: 'ChatGPT: painted picture (not for this image)' })).toBeDisabled()
    expect(screen.getByRole('option', { name: 'ChatGPT: precise drawing' })).toBeEnabled()
    expect(screen.getByText(new RegExp(why))).toBeInTheDocument()
  })

  it('compares models: the same idea once per ticked model', async () => {
    const onRemix = vi.fn()
    render(
      <RedrawDialog open onClose={() => {}} image={image('img2', 1, { kind: 'illustration' })} dimensions={DIMENSIONS} onRedraw={onRemix} online={['codex']} />,
    )
    await userEvent.click(screen.getByRole('button', { name: /^More options/ }))
    await userEvent.click(screen.getByRole('switch', { name: 'Compare models' }))
    const models = screen.getByRole('group', { name: 'Models to compare' })
    await userEvent.click(within(models).getByRole('button', { name: 'Claude: precise drawing' }))
    await userEvent.click(within(models).getByRole('button', { name: 'ChatGPT: painted picture' }))
    await userEvent.click(screen.getByRole('button', { name: 'Draw with 2 models' }))
    expect(onRemix).toHaveBeenCalledWith({}, false, '', 'auto', undefined, ['claude', 'codex-paint'])
  })

  it('offers a shape only where the image can take one, and sends it only when changed', async () => {
    const onRemix = vi.fn()
    const chart = image('img3', 2, { kind: 'chart', aspects: ['16:9', '3:2', '1:1', '4:5'], aspect: '' })
    const { unmount } = render(<RedrawDialog open onClose={() => {}} image={chart} dimensions={DIMENSIONS} onRedraw={onRemix} />)
    expect(screen.getByText(/Keep the idea, steer the redraw/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /^More options/ }))
    await userEvent.selectOptions(screen.getByLabelText('Shape'), '1:1')
    // A closed section still says what is set in it.
    await userEvent.click(screen.getByRole('button', { name: /^More options/ }))
    expect(screen.getByRole('button', { name: /^More options/ })).toHaveTextContent('shape 1:1')
    await userEvent.click(screen.getByRole('button', { name: 'Redraw' }))
    expect(onRemix).toHaveBeenLastCalledWith({}, true, '', 'auto', '1:1')
    unmount()
    render(<RedrawDialog open onClose={() => {}} image={image('hero', 0, { kind: 'hero', aspects: [] })} dimensions={DIMENSIONS} onRedraw={onRemix} />)
    expect(screen.queryByLabelText('Shape')).not.toBeInTheDocument()
  })

  it('turns Freeform on or off and sets the image’s own colors, sending them only when changed', async () => {
    const onRemix = vi.fn()
    const { unmount } = render(<RedrawDialog open onClose={() => {}} image={image('img2', 1)} dimensions={DIMENSIONS} onRedraw={onRemix} />)
    await userEvent.click(screen.getByRole('button', { name: /^More options/ }))
    const freeform = screen.getByRole('switch', { name: 'Freeform' })
    expect(freeform).toHaveAttribute('aria-checked', 'false')
    await userEvent.click(freeform)
    await userEvent.click(screen.getByRole('button', { name: 'Redraw' }))
    expect(onRemix).toHaveBeenLastCalledWith({}, true, '', 'auto', undefined, undefined, { freeform: true })

    const colors = screen.getByLabelText('Colors for this image (optional)')
    await userEvent.type(colors, '#0b3954 #087e8b')
    // Two colors are not a palette: say so and do not redraw.
    expect(screen.getByText(/Use 3 to 8 colors/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Redraw' })).toBeDisabled()
    await userEvent.type(colors, ' #bfd7ea')
    await userEvent.click(screen.getByRole('button', { name: 'Redraw' }))
    expect(onRemix).toHaveBeenLastCalledWith({}, true, '', 'auto', undefined, undefined, { freeform: true, palette: ['#0b3954', '#087e8b', '#bfd7ea'] })
    unmount()

    // An image that already has both: leaving them alone sends nothing; clearing them sends the change.
    const own = image('img2', 1, { freeform: true, palette: ['#0b3954', '#087e8b', '#bfd7ea'] })
    render(<RedrawDialog open onClose={() => {}} image={own} dimensions={DIMENSIONS} onRedraw={onRemix} />)
    // Opens by itself: an image with Freeform or its own colors never hides them.
    expect(screen.getByRole('button', { name: /^More options/ })).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('switch', { name: 'Freeform' })).toHaveAttribute('aria-checked', 'true')
    await userEvent.click(screen.getByRole('button', { name: 'Redraw' }))
    expect(onRemix).toHaveBeenLastCalledWith({}, true, '', 'auto', undefined)
    await userEvent.click(screen.getByRole('switch', { name: 'Freeform' }))
    await userEvent.clear(screen.getByLabelText('Colors for this image (optional)'))
    await userEvent.click(screen.getByRole('button', { name: 'Redraw' }))
    expect(onRemix).toHaveBeenLastCalledWith({}, true, '', 'auto', undefined, undefined, { freeform: false, palette: [] })
  })

  it('lets a long steer through (2000 characters)', () => {
    render(<RedrawDialog open onClose={() => {}} image={image('img2', 1)} dimensions={DIMENSIONS} onRedraw={() => {}} />)
    expect(screen.getByLabelText(/Steer it/)).toHaveAttribute('maxlength', '2000')
  })
})

describe('remix helpers', () => {
  it('says what the last redraw fixed and tried', () => {
    const remix = {
      weakness: 'Cluttered.',
      improvements: ['Cut the legend.'],
      fresh_angle: '',
      tweaks: [
        { dimension: 'palette', id: 'viridis', label: 'Viridis' },
        { dimension: 'cast', id: 'dogs', label: 'Dogs' },
      ],
      brainstormed: true,
    }
    expect(remixTwists(remix)).toBe('colors: Viridis, cast: Dogs')
    expect(remixSummary(remix)).toBe('fixed "Cut the legend"; tried colors: Viridis, cast: Dogs')
    expect(remixSummary(null)).toBe('')
  })

  it('lets an image build only on earlier drawn images, and follows the chain of dependents', () => {
    const images = [
      image('hero', 0, { kind: 'hero' }),
      image('img2', 1),
      image('img3', 2, { builds_on: 'img2' }),
      image('img4', 3, { builds_on: 'img3' }),
      image('img5', 4, { provider: 'upload' }),
      image('meme', 5, { kind: 'meme' }),
    ]
    expect(buildOnChoices(images[3], images).map((i) => i.slot_id)).toEqual(['img2', 'img3'])
    // The author's own picture can be built on too.
    expect(buildOnChoices(image('img6', 6), images).map((i) => i.slot_id)).toContain('img5')
    expect(buildOnChoices(images[1], images)).toEqual([])
    expect(buildOnChoices(images[5], images)).toEqual([])
    expect(dependentsOf(images[1], images)).toEqual(['img3', 'img4'])
    expect(dependentsOf(images[3], images)).toEqual([])
  })
})
