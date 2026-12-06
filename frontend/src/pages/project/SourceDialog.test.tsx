import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { ImageOut, ImageSourceOut } from '../../api/types.gen'
import { chartForm, leaves, parsePalette, setAt, setChartCell, setChartField } from '../../lib/source'
import { SourceDialog } from './SourceDialog'

const DIAGRAM = {
  template: 'pipeline',
  title: 'How a request flows',
  steps: [
    { label: 'Ingest', note: 'Read the rows' },
    { label: 'Score', note: '' },
  ],
}

const CHART = {
  title: { text: 'Latency by cache', subtitle: 'Illustrative data' },
  data: {
    values: [
      { cache: 'cold', ms: 420 },
      { cache: 'warm', ms: 95 },
    ],
  },
  mark: 'bar',
  encoding: { x: { field: 'cache', type: 'nominal' }, y: { field: 'ms', type: 'quantitative', title: 'Milliseconds' } },
}

function image(extra: Partial<ImageOut> = {}): ImageOut {
  return {
    id: 4,
    slot_id: 'img2',
    position: 1,
    kind: 'diagram',
    purpose: 'How the request flows',
    prompt: 'A pipeline of the request',
    alt: '',
    caption: '',
    credit: '',
    provider: 'claude-diagram',
    seed: null,
    width: 1600,
    height: 900,
    url: '/files/img2.png',
    status: 'ready',
    error: null,
    history: [],
    builds_on: '',
    remix: null,
    ...extra,
  }
}

function source(extra: Partial<ImageSourceOut> = {}): ImageSourceOut {
  return {
    kind: 'diagram',
    label: 'Diagram',
    language: 'json',
    editable: true,
    text: JSON.stringify(DIAGRAM, null, 2),
    hint: 'The labels and values code draws this diagram from.',
    brief: 'A pipeline of the request',
    score: 7.5,
    reads_as: 'A request moving through two steps',
    pending_fix: 'Make the second step stand out',
    recolors: true,
    ...extra,
  }
}

function open(props: Partial<Parameters<typeof SourceDialog>[0]> = {}) {
  const onApply = vi.fn()
  const onBrief = vi.fn()
  render(<SourceDialog image={image()} source={source()} saving={false} onApply={onApply} onBrief={onBrief} onClose={() => {}} {...props} />)
  return { onApply, onBrief }
}

describe('SourceDialog', () => {
  it('shows a diagram as a form and applies a changed label as the whole source', async () => {
    const { onApply } = open()
    expect(screen.getByRole('dialog', { name: 'Source: Diagram' })).toBeInTheDocument()
    // Nothing changed yet, so there is nothing to apply.
    expect(screen.getByRole('button', { name: 'Apply' })).toBeDisabled()
    const label = screen.getByLabelText('steps 1 · label')
    await userEvent.clear(label)
    await userEvent.type(label, 'Collect')
    await userEvent.click(screen.getByRole('button', { name: 'Apply' }))
    expect(onApply).toHaveBeenCalledTimes(1)
    const change = onApply.mock.calls[0][0]
    expect(JSON.parse(change.text)).toEqual({ ...DIAGRAM, steps: [{ label: 'Collect', note: 'Read the rows' }, DIAGRAM.steps[1]] })
    expect(change.palette).toBeNull()
    // The template is structure, not a word in the picture: it is changed in the Source tab only.
    expect(screen.queryByLabelText('template')).not.toBeInTheDocument()
  })

  it('shows the same JSON in the Source tab, refuses to apply broken JSON and resets', async () => {
    const { onApply } = open()
    await userEvent.click(screen.getByRole('tab', { name: 'Source' }))
    const editor = screen.getByLabelText('Diagram')
    expect(editor).toHaveValue(JSON.stringify(DIAGRAM, null, 2))
    fireEvent.change(editor, { target: { value: '{"template": ' } })
    expect(screen.getByText(/Not valid JSON yet/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Apply' })).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Reset' }))
    expect(editor).toHaveValue(JSON.stringify(DIAGRAM, null, 2))
    expect(onApply).not.toHaveBeenCalled()
  })

  it('shows what the server refused beside the editor, until the author changes what was refused', async () => {
    const props = { image: image(), source: source(), saving: false, onApply: () => {}, onBrief: () => {}, onClose: () => {} }
    const { rerender } = render(<SourceDialog {...props} />)
    await userEvent.type(screen.getByLabelText('steps 2 · note'), 'Rank them')
    await userEvent.click(screen.getByRole('button', { name: 'Apply' }))
    rerender(<SourceDialog {...props} error="steps: at least 3 items are needed" />)
    expect(screen.getByText('steps: at least 3 items are needed')).toBeInTheDocument()
    // A refusal is about what was sent: once that changes it no longer applies.
    await userEvent.type(screen.getByLabelText('steps 2 · note'), ' twice')
    expect(screen.queryByText('steps: at least 3 items are needed')).not.toBeInTheDocument()
  })

  it('shows the judge’s score and the fix the next redraw applies, and saves the brief on its own', async () => {
    const { onBrief, onApply } = open()
    const judge = screen.getByLabelText('What the judge said')
    expect(judge).toHaveTextContent('Judge: 7.5/10')
    expect(judge).toHaveTextContent('Make the second step stand out')
    expect(screen.getByRole('button', { name: 'Save brief' })).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Brief'), ' with the cache step')
    await userEvent.click(screen.getByRole('button', { name: 'Save brief' }))
    expect(onBrief).toHaveBeenCalledWith('A pipeline of the request with the cache step')
    expect(onApply).not.toHaveBeenCalled()
  })

  it('edits a chart’s titles and data in the form, keeping numbers as numbers', async () => {
    const { onApply } = open({
      image: image({ kind: 'chart', provider: 'vega-lite' }),
      source: source({ kind: 'vega', label: 'Vega-Lite spec', text: JSON.stringify(CHART, null, 2) }),
    })
    expect(screen.getByLabelText('Title')).toHaveValue('Latency by cache')
    expect(screen.getByLabelText('Y-axis title')).toHaveValue('Milliseconds')
    const table = screen.getByRole('table')
    const cell = within(table).getByLabelText('ms, row 2')
    await userEvent.clear(cell)
    await userEvent.type(cell, '60')
    await userEvent.clear(screen.getByLabelText('Title'))
    await userEvent.type(screen.getByLabelText('Title'), 'Warm is faster')
    await userEvent.click(screen.getByRole('button', { name: 'Apply' }))
    const spec = JSON.parse(onApply.mock.calls[0][0].text)
    expect(spec.title).toEqual({ text: 'Warm is faster', subtitle: 'Illustrative data' })
    expect(spec.data.values[1]).toEqual({ cache: 'warm', ms: 60 })
    expect(spec.mark).toBe('bar')
  })

  it('applies this image’s own colors alone, and says when they are not usable', async () => {
    const { onApply } = open()
    const colors = screen.getByLabelText('Colors for this image (optional)')
    await userEvent.type(colors, '#0b3954 #zzz')
    expect(screen.getByText(/is not a hex color/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Apply' })).toBeDisabled()
    await userEvent.clear(colors)
    await userEvent.type(colors, '#0b3954, #087e8b #BFD7EA')
    await userEvent.click(screen.getByRole('button', { name: 'Apply' }))
    expect(onApply).toHaveBeenCalledWith({ text: null, palette: ['#0b3954', '#087e8b', '#bfd7ea'] })
  })

  it('offers a painting’s prompt as plain text and paints from it', async () => {
    const { onApply } = open({
      image: image({ kind: 'illustration', provider: 'gpt-image' }),
      source: source({ kind: 'paint_prompt', label: 'Painting prompt', language: 'text', text: 'A lighthouse made of dashboards', recolors: false }),
    })
    // A prompt has no form view.
    expect(screen.queryByRole('tab', { name: 'Form' })).not.toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Prompt'), ', at dusk')
    await userEvent.click(screen.getByRole('button', { name: 'Paint from this prompt' }))
    expect(onApply).toHaveBeenCalledWith({ text: 'A lighthouse made of dashboards, at dusk', palette: null })
  })

  it('waits for the source and says when it cannot be read', () => {
    const { unmount } = render(<SourceDialog image={image()} saving={false} onApply={() => {}} onBrief={() => {}} onClose={() => {}} />)
    expect(screen.getByText('Loading the source…')).toBeInTheDocument()
    unmount()
    open({ source: undefined, loadError: 'This image has no source to edit.' })
    expect(screen.getByText('This image has no source to edit.')).toBeInTheDocument()
  })
})

describe('source helpers', () => {
  it('reads a palette the way authors type one', () => {
    expect(parsePalette('')).toEqual({ colors: [], error: null })
    expect(parsePalette('#FFF, #000;#f98e09')).toEqual({ colors: ['#ffffff', '#000000', '#f98e09'], error: null })
    expect(parsePalette('#fff #000').error).toMatch(/3 to 8/)
    expect(parsePalette('red #000 #fff').error).toMatch(/“red” is not a hex color/)
  })

  it('lists a diagram’s words and numbers in reading order and changes one without touching the rest', () => {
    const fields = leaves(DIAGRAM)
    expect(fields.map((f) => f.label)).toEqual(['title', 'steps 1 · label', 'steps 1 · note', 'steps 2 · label', 'steps 2 · note'])
    const next = setAt(DIAGRAM, ['steps', 1, 'label'], 'Rank')
    expect(next.steps[1].label).toBe('Rank')
    expect(next.steps[0]).toBe(DIAGRAM.steps[0])
    expect(DIAGRAM.steps[1].label).toBe('Score')
  })

  it('reads and writes a chart’s titles and cells', () => {
    const form = chartForm(CHART)
    expect(form).toMatchObject({ title: 'Latency by cache', subtitle: 'Illustrative data', x: 'cache', y: 'Milliseconds', columns: ['cache', 'ms'] })
    expect(setChartField({ title: 'Plain' }, 'title', 'New')).toEqual({ title: 'New' })
    expect(setChartField(CHART, 'x', 'Cache state').encoding).toMatchObject({ x: { field: 'cache', title: 'Cache state' } })
    const typed = setChartCell(CHART, 0, 'ms', '380.5') as typeof CHART
    expect(typed.data.values[0].ms).toBe(380.5)
    // Text typed into a number cell stays text, so the server can say what is wrong with it.
    expect((setChartCell(CHART, 0, 'ms', 'fast') as { data: { values: { ms: unknown }[] } }).data.values[0].ms).toBe('fast')
    expect((setChartCell(CHART, 0, 'cache', '12') as typeof CHART).data.values[0].cache).toBe('12')
  })
})
