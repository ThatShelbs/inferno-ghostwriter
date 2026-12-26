import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { ImageOut, ImageRoomOut, PitchOut } from '../../api/types.gen'
import { boardSections, formatGroups, kindLabel, rankPitches, scoreLabel, toggleSteer } from '../../lib/imageRoom'
import { ImageCard } from './ImageCard'

const ROOM: ImageRoomOut = {
  room: 'meme',
  format: 'nope_yep',
  format_label: 'Nope / Yep',
  why: 'It reads at a glance.',
  ideas_left: 2,
  fallback_from: '',
  pitches: [
    {
      index: 0,
      format: 'nope_yep',
      format_label: 'Nope / Yep',
      hook: 'Pie charts, rejected',
      concept: '',
      words: ['Pie', 'Bars'],
      anchor: 'compare lengths',
      anchored: true,
      reads_as: 'A smug choice of bars',
      score: 8.5,
      note: '',
      ruled_out: false,
      tried: true,
      current: true,
    },
    {
      index: 1,
      format: 'venn',
      format_label: 'Venn diagram',
      hook: 'The overlap nobody wanted',
      concept: '',
      words: [],
      anchor: '',
      anchored: true,
      reads_as: '',
      score: 6,
      note: '',
      ruled_out: false,
      tried: false,
      current: false,
    },
    {
      index: 2,
      format: 'terminal',
      format_label: 'Terminal session',
      hook: 'Ruled out joke',
      concept: '',
      words: [],
      anchor: '',
      anchored: false,
      reads_as: '',
      score: 9,
      note: '',
      ruled_out: true,
      tried: false,
      current: false,
    },
  ],
  slots: [{ name: 'top', hint: 'The rejected option', text: 'Pie', max_chars: 40, optional: false }],
  sources: [],
}

function meme(extra: Partial<ImageOut> = {}): ImageOut {
  return {
    id: 7,
    slot_id: 'meme',
    position: 3,
    kind: 'meme',
    status: 'ready',
    provider: 'claude-meme',
    url: '/files/meme.png',
    alt: 'A meme',
    caption: '',
    credit: '',
    purpose: 'Closing laugh',
    prompt: '',
    seed: null,
    width: 1080,
    height: 1080,
    error: null,
    history: [],
    builds_on: '',
    remix: null,
    remix_dimensions: ['palette'],
    room: ROOM,
    finalists: [
      { index: 0, url: '/f0.png', label: 'Nope / Yep: pies', score: 8.5, reads_as: 'bars win', current: true },
      { index: 1, url: '/f1.png', label: 'Venn: overlap', score: 6, reads_as: '', current: false },
      { index: 2, url: '/f2.png', label: 'Terminal', score: 5, reads_as: '', current: false },
    ],
    ...extra,
  }
}

function setup(image: ImageOut = meme()) {
  const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) => {
    const body = String(url).includes('/image-formats') ? [{ id: 'venn', label: 'Venn diagram', group: 'Chart jokes', when_to_use: '' }] : image
    return new Response(JSON.stringify(body))
  })
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ImageCard projectId={3} image={image} images={[image]} />
    </QueryClientProvider>,
  )
  const sent = (path: string) => {
    const call = fetchMock.mock.calls.find(([url, init]) => url === path && init?.method === 'POST')
    return call?.[1]?.body ? JSON.parse(String(call[1].body)) : undefined
  }
  return { sent }
}

// Redraws start a job; the card follows it over server-sent events, which jsdom does not have.
vi.stubGlobal(
  'EventSource',
  class {
    addEventListener() {}
    close() {}
  },
)

afterEach(() => vi.restoreAllMocks())

describe('ImageCard', () => {
  it('gives every kind the same tools and no ratings or feed preview', () => {
    for (const image of [meme(), meme({ id: 8, kind: 'diagram', slot_id: 'img1', provider: 'claude-svg', room: { ...ROOM, room: 'body', slots: [] } })]) {
      const { unmount } = render(
        <QueryClientProvider client={new QueryClient()}>
          <ImageCard projectId={3} image={image} images={[image]} />
        </QueryClientProvider>,
      )
      for (const name of ['Ideas', 'Redraw', 'Redraw options', 'Edit', 'More']) {
        expect(screen.getByRole('button', { name })).toBeInTheDocument()
      }
      // The rest wait in More, so the card stays calm.
      expect(screen.queryByRole('button', { name: 'Replace' })).not.toBeInTheDocument()
      fireEvent.click(screen.getByRole('button', { name: 'More' }))
      for (const name of ['Replace', 'Caption', 'Download PNG']) {
        expect(screen.getByRole('menuitem', { name: new RegExp(name) })).toBeInTheDocument()
      }
      // Looking closer is the picture itself, not a menu item.
      expect(screen.queryByRole('menuitem', { name: /View full size/ })).not.toBeInTheDocument()
      if (image.url) expect(screen.getByRole('button', { name: /^View full size/ })).toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'I like this one' })).not.toBeInTheDocument()
      expect(screen.queryByRole('button', { name: 'Feed preview' })).not.toBeInTheDocument()
      unmount()
    }
  })

  it('keeps a good picture calm when its last change failed', () => {
    setup(meme({ status: 'ready', error: 'GPT image generation is unavailable.' }))
    expect(screen.getByText('Your last change could not be made')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^View full size/ })).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it('points an edit that only changes the words to Words', () => {
    setup()
    fireEvent.click(screen.getByRole('button', { name: 'Edit' }))
    const box = screen.getByLabelText('What should change?')
    fireEvent.change(box, { target: { value: 'Make the figures bigger' } })
    expect(screen.queryByRole('button', { name: 'Open Words' })).not.toBeInTheDocument()
    fireEvent.change(box, { target: { value: 'The top panel should say "Pie charts"' } })
    fireEvent.click(screen.getByRole('button', { name: 'Open Words' }))
    expect(screen.getByRole('dialog', { name: 'Edit the words' })).toBeInTheDocument()
  })

  it('shows why the judge picked it and lets the author pick another finalist', async () => {
    const { sent } = setup()
    expect(screen.getByLabelText('Why the judge picked this one')).toHaveTextContent('Why this one: It reads at a glance.')
    // What the judge saw sits with the quiet notes, not under every picture.
    expect(screen.queryByText(/^On show:/)).not.toBeInTheDocument()
    expect(screen.getByLabelText('What the judge saw in it')).toHaveTextContent('Reads as: bars win')
    const strip = screen.getByLabelText('Finalists')
    expect(within(strip).getByRole('button', { name: /Finalist 1/ })).toBeDisabled()
    await userEvent.click(within(strip).getByRole('button', { name: /Finalist 2/ }))
    await waitFor(() => expect(sent('/api/images/7/pick')).toEqual({ index: 1 }))
  })

  it('says when the author’s earlier memes steered the ideas', () => {
    const taste = 'Its ideas favored formats you usually keep (Nope / Yep), from your earlier memes.'
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ImageCard projectId={3} image={meme({ room: { ...ROOM, taste } })} images={[]} />
      </QueryClientProvider>,
    )
    expect(screen.getByLabelText('How your earlier images steered it')).toHaveTextContent(taste)
  })

  it('says when ChatGPT could not paint a picture and offers to paint it now', async () => {
    const { sent } = setup(meme({ room: { ...ROOM, paint_note: 'ChatGPT reached its usage limit' } }))
    expect(screen.getByText('Drawn by code this time')).toBeInTheDocument()
    expect(screen.getByText(/ChatGPT reached its usage limit/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Paint it now' }))
    // The painted idea is the best one the board has not shown yet.
    await waitFor(() => expect(sent('/api/images/7/redraw')).toMatchObject({ rethink: true, medium: 'paint' }))
  })

  it('opens the shared ideas room, ranks pitches and sends a steer with new pitches', async () => {
    const { sent } = setup()
    await userEvent.click(screen.getByRole('button', { name: 'Ideas' }))
    const cards = within(screen.getByLabelText('Pitched ideas')).getAllByRole('listitem')
    expect(cards[0]).toHaveTextContent('Pie charts, rejected')
    expect(cards[0]).toHaveTextContent('Showing now')
    // Ruled-out ideas are folded away until asked for.
    expect(cards).toHaveLength(2)
    await userEvent.click(screen.getByRole('button', { name: 'Show 1 ruled out' }))
    expect(within(screen.getByLabelText('Pitched ideas')).getAllByRole('listitem')[2]).toHaveTextContent('Ruled out')
    expect(cards[0]).toHaveTextContent('Riffs on: “compare lengths”')
    await userEvent.type(screen.getByLabelText(/Anything else/), 'more like the original')
    await userEvent.click(within(screen.getByRole('group', { name: 'Directions' })).getByRole('button', { name: 'Bolder' }))
    expect(screen.getByText(/The room will consider: bolder · your note/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Pitch new ideas' }))
    await waitFor(() => expect(sent('/api/images/7/redraw')).toMatchObject({ rethink: true, pitch: true, note: 'Bolder; more like the original' }))
  })

  it('riffs on ticked ideas in one new round, without drawing anything until asked', async () => {
    const { sent } = setup()
    await userEvent.click(screen.getByRole('button', { name: 'Ideas' }))
    const venn = within(screen.getByLabelText('Pitched ideas')).getAllByRole('listitem')[1]
    await userEvent.click(within(venn).getByRole('button', { name: 'Riff on this' }))
    expect(within(venn).getByRole('button', { name: 'Riff on this' })).toHaveAttribute('aria-pressed', 'true')
    expect(sent('/api/images/7/redraw')).toBeUndefined()
    expect(within(screen.getByRole('group', { name: 'Ideas to riff on' })).getByRole('button', { name: /The overlap nobody wanted/ })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Pitch new ideas' }))
    await waitFor(() => expect(sent('/api/images/7/redraw')).toMatchObject({ pitch: true, note: expect.stringContaining('The overlap nobody wanted') }))
  })

  it('draws a picked idea as it is, and an adjusted one with the changes', async () => {
    const { sent } = setup()
    await userEvent.click(screen.getByRole('button', { name: 'Ideas' }))
    const venn = within(screen.getByLabelText('Pitched ideas')).getAllByRole('listitem')[1]
    await userEvent.click(within(venn).getByRole('button', { name: 'Draw this idea' }))
    await waitFor(() => expect(sent('/api/images/7/redraw')).toMatchObject({ concept: 1, pitch_hook: 'The overlap nobody wanted', concept_edit: null }))
  })

  it('lets the author adjust an idea before it is drawn', async () => {
    const { sent } = setup()
    await userEvent.click(screen.getByRole('button', { name: 'Ideas' }))
    const venn = within(screen.getByLabelText('Pitched ideas')).getAllByRole('listitem')[1]
    await userEvent.click(within(venn).getByRole('button', { name: 'Adjust' }))
    const hook = within(venn).getByLabelText('The idea in a line')
    await userEvent.clear(hook)
    await userEvent.type(hook, 'Overlap, sharper')
    await userEvent.click(within(venn).getByRole('button', { name: 'Draw it with my changes' }))
    await waitFor(() => expect(sent('/api/images/7/redraw')).toMatchObject({ concept: 1, concept_edit: { hook: 'Overlap, sharper' } }))
  })

  it('keeps the ideas board open while a new round is pitched', async () => {
    const { sent } = setup()
    await userEvent.click(screen.getByRole('button', { name: 'Ideas' }))
    const venn = within(screen.getByLabelText('Pitched ideas')).getAllByRole('listitem')[1]
    // Each pick says what it costs before the click.
    expect(venn).toHaveTextContent('Drawn by code as written: no model call.')
    await userEvent.click(screen.getByRole('button', { name: 'Pitch new ideas' }))
    await waitFor(() => expect(sent('/api/images/7/redraw')).toMatchObject({ pitch: true }))
    expect(screen.getByLabelText('Pitched ideas')).toBeInTheDocument()
    expect(screen.getByText(/new ideas appear on this board/)).toBeInTheDocument()
  })

  it('opens More from the keyboard and closes it with Escape, focus back on the button', async () => {
    setup()
    const more = screen.getByRole('button', { name: 'More' })
    more.focus()
    await userEvent.keyboard('{ArrowDown}')
    const menu = screen.getByRole('menu')
    expect(within(menu).getAllByRole('menuitem')[0]).toHaveFocus()
    await userEvent.keyboard('{ArrowDown}')
    expect(within(menu).getAllByRole('menuitem')[1]).toHaveFocus()
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('menu')).not.toBeInTheDocument()
    expect(more).toHaveFocus()
  })

  it('moves and removes an in-body image, never the meme', async () => {
    const diagram = meme({ id: 8, kind: 'diagram', slot_id: 'img2', provider: 'claude-svg', has_svg: true, room: { ...ROOM, room: 'body', slots: [] } })
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response(JSON.stringify({ id: 3, images: [] })))
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ImageCard projectId={3} image={diagram} images={[diagram]} />
      </QueryClientProvider>,
    )
    await userEvent.click(screen.getByRole('button', { name: 'More' }))
    expect(screen.getByRole('menuitem', { name: /Download SVG/ })).toHaveAttribute('href', '/api/images/8/svg')
    expect(screen.queryByRole('menuitem', { name: /Download PowerPoint/ })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('menuitem', { name: /Move up/ }))
    await waitFor(() => expect(fetchMock.mock.calls.some(([url, init]) => url === '/api/images/8/move' && init?.method === 'POST')).toBe(true))
    await userEvent.click(screen.getByRole('button', { name: 'More' }))
    await userEvent.click(screen.getByRole('menuitem', { name: /Remove image/ }))
    await userEvent.click(within(screen.getByRole('dialog', { name: 'Remove this image?' })).getByRole('button', { name: 'Remove image' }))
    await waitFor(() => expect(fetchMock.mock.calls.some(([url, init]) => url === '/api/images/8' && init?.method === 'DELETE')).toBe(true))
  })

  it('offers a slide as PowerPoint and SVG, and only a slide as PowerPoint', async () => {
    const slide = meme({
      id: 9,
      kind: 'diagram',
      slot_id: 'img3',
      provider: 'claude-slide',
      has_svg: true,
      has_pptx: true,
      room: { ...ROOM, room: 'body', slots: [] },
    })
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ImageCard projectId={3} image={slide} images={[slide]} />
      </QueryClientProvider>,
    )
    await userEvent.click(screen.getByRole('button', { name: 'More' }))
    const pptx = screen.getByRole('menuitem', { name: /Download PowerPoint/ })
    expect(pptx).toHaveAttribute('href', '/api/images/9/pptx')
    expect(pptx).toHaveAttribute('download', 'img3.pptx')
    expect(screen.getByRole('menuitem', { name: /Download SVG/ })).toBeInTheDocument()
  })

  it('has no Move or Remove for the closing meme', async () => {
    setup()
    await userEvent.click(screen.getByRole('button', { name: 'More' }))
    expect(screen.queryByRole('menuitem', { name: /Remove image/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('menuitem', { name: /Move up/ })).not.toBeInTheDocument()
  })

  it('marks the version on show and offers Undo after bringing another back', async () => {
    const history = [0, 1].map((index) => ({ index, url: `/h${index}.png`, provider: 'claude-meme', caption: '', created_at: '', current: index === 1 }))
    const { sent } = setup(meme({ history }))
    await userEvent.click(screen.getByRole('button', { name: 'Versions (2)' }))
    const dialog = within(screen.getByRole('dialog', { name: 'Image versions (2)' }))
    expect(dialog.getByRole('button', { name: /Version 2/ })).toBeDisabled()
    expect(dialog.getByText('On show')).toBeInTheDocument()
    await userEvent.click(dialog.getByRole('button', { name: /Version 1/ }))
    await waitFor(() => expect(sent('/api/images/7/revert')).toEqual({ index: 0 }))
  })

  it('shows a refused redraw instead of failing silently', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, init) =>
      String(url).includes('/redraw') && init?.method === 'POST'
        ? new Response(JSON.stringify({ detail: 'ChatGPT is not signed in.' }), { status: 422 })
        : new Response(JSON.stringify(meme())),
    )
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ImageCard projectId={3} image={meme()} images={[meme()]} />
      </QueryClientProvider>,
    )
    await userEvent.click(screen.getByRole('button', { name: 'Redraw' }))
    expect(await screen.findByText(/ChatGPT is not signed in/)).toBeInTheDocument()
  })

  it('opens Source from More, applies a changed label and keeps a refused one in the dialog', async () => {
    const diagram = meme({
      id: 9,
      kind: 'diagram',
      slot_id: 'img2',
      provider: 'claude-diagram',
      url: '/files/img2.png',
      room: { ...ROOM, room: 'body', slots: [] },
      source: { kind: 'diagram', label: 'Diagram', language: 'json', editable: true },
    })
    const spec = { template: 'pipeline', steps: [{ label: 'Ingest' }, { label: 'Score' }] }
    const source = { ...diagram.source, text: JSON.stringify(spec, null, 2), hint: 'The labels code draws it from.', brief: 'A pipeline', recolors: true }
    let refuse = true
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, init) => {
      if (String(url) === '/api/images/9/source' && init?.method === 'PUT') {
        if (refuse) return new Response(JSON.stringify({ detail: 'steps: a pipeline needs at least 2 steps' }), { status: 422 })
        return new Response(JSON.stringify({ ...diagram, url: '/files/img2-v2.png' }))
      }
      return new Response(JSON.stringify(String(url) === '/api/images/9/source' ? source : diagram))
    })
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ImageCard projectId={3} image={diagram} images={[diagram]} />
      </QueryClientProvider>,
    )
    await userEvent.click(screen.getByRole('button', { name: 'More' }))
    await userEvent.click(screen.getByRole('menuitem', { name: /^Source/ }))
    const dialog = within(await screen.findByRole('dialog', { name: 'Source: Diagram' }))
    const label = await dialog.findByLabelText('steps 1 · label')
    await userEvent.clear(label)
    await userEvent.type(label, 'Collect')
    await userEvent.click(dialog.getByRole('button', { name: 'Apply' }))
    // Refused: the reason sits beside what was typed, and what was typed is still there.
    expect(await dialog.findByText('steps: a pipeline needs at least 2 steps')).toBeInTheDocument()
    expect(dialog.getByLabelText('steps 1 · label')).toHaveValue('Collect')
    refuse = false
    await userEvent.click(dialog.getByRole('button', { name: 'Apply' }))
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Source: Diagram' })).not.toBeInTheDocument())
    const puts = fetchMock.mock.calls.filter(([url, init]) => url === '/api/images/9/source' && init?.method === 'PUT')
    const sent = JSON.parse(String(puts[1][1]?.body))
    expect(sent.palette).toBeNull()
    expect(JSON.parse(sent.text).steps[0].label).toBe('Collect')
  })

  it('offers Source only where the picture has one, and a chart its spec to download', async () => {
    const { unmount } = render(
      <QueryClientProvider client={new QueryClient()}>
        <ImageCard projectId={3} image={meme({ source: null })} images={[]} />
      </QueryClientProvider>,
    )
    await userEvent.click(screen.getByRole('button', { name: 'More' }))
    expect(screen.queryByRole('menuitem', { name: /^Source/ })).not.toBeInTheDocument()
    unmount()
    const chart = meme({
      id: 11,
      kind: 'chart',
      slot_id: 'img3',
      provider: 'vega-lite',
      source: { kind: 'vega', label: 'Vega-Lite spec', language: 'json', editable: true },
    })
    render(
      <QueryClientProvider client={new QueryClient()}>
        <ImageCard projectId={3} image={chart} images={[chart]} />
      </QueryClientProvider>,
    )
    await userEvent.click(screen.getByRole('button', { name: 'More' }))
    expect(screen.getByRole('menuitem', { name: /^Source/ })).toBeInTheDocument()
    expect(screen.getByRole('menuitem', { name: /Download chart spec/ })).toHaveAttribute('href', '/api/images/11/source/file')
  })
})

describe('hands-on data viz card', () => {
  const handsOn = (extra: Partial<ImageOut> = {}) =>
    meme({
      id: 9,
      kind: 'hands_on_viz',
      slot_id: 'img2',
      provider: 'hands-on-code',
      room: null,
      finalists: [],
      remix_dimensions: [],
      hands_on: { library: 'matplotlib', lines: 12, chars: 345, stale: false },
      ...extra,
    })
  const renderCard = (image: ImageOut) =>
    render(
      <MemoryRouter>
        <QueryClientProvider client={new QueryClient()}>
          <ImageCard projectId={3} image={image} images={[image]} />
        </QueryClientProvider>
      </MemoryRouter>,
    )

  it('offers only code tools and reports the size of the code', () => {
    renderCard(handsOn())
    expect(screen.getByLabelText('The code behind this picture')).toHaveTextContent('12 lines of Matplotlib, 345 characters')
    expect(screen.getByRole('button', { name: 'Edit code' })).toBeInTheDocument()
    for (const name of ['Ideas', 'Redraw', 'Redraw options', 'Rerun code', 'Words']) {
      expect(screen.queryByRole('button', { name })).not.toBeInTheDocument()
    }
    fireEvent.click(screen.getByRole('button', { name: 'More' }))
    for (const name of ['Rerun code', 'Replace', 'Caption']) {
      expect(screen.getByRole('menuitem', { name: new RegExp(name) })).toBeInTheDocument()
    }
    // A hands-on chart stays under its code: it is not moved on its own; Words is for pictures with text.
    for (const name of ['Words', 'Move up']) {
      expect(screen.queryByRole('menuitem', { name: new RegExp(name) })).not.toBeInTheDocument()
    }
    expect(screen.queryByText(/code above changed/)).not.toBeInTheDocument()
  })

  it('warns when the code changed and reruns it', async () => {
    const image = handsOn({ hands_on: { library: 'matplotlib', lines: 12, chars: 345, stale: true } })
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementation(async () => new Response(JSON.stringify({ id: 'job1', kind: 'redraw_image', status: 'running' })))
    renderCard(image)
    expect(screen.getByText('The code above changed since this picture was made')).toBeInTheDocument()
    await userEvent.click(
      within(screen.getByText('The code above changed since this picture was made').closest('div')!.parentElement!).getByRole('button', { name: 'Rerun code' }),
    )
    await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => url === '/api/images/9/redraw')).toBe(true))
  })

  it('labels real data and switches the chart to illustrative data', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementation(async () => new Response(JSON.stringify({ id: 'job2', kind: 'chart_data', status: 'running' })))
    renderCard(handsOn({ data_origin: 'real', kind_label: 'Real-data chart' }))
    expect(screen.getByText('Real-data chart')).toBeInTheDocument()
    expect(screen.getByText('Real data')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'More' }))
    await userEvent.click(screen.getByRole('menuitem', { name: /Use illustrative data/ }))
    await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => url === '/api/projects/3/chart-data')).toBe(true))
    const call = fetchMock.mock.calls.find(([url]) => url === '/api/projects/3/chart-data')
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ image_ids: [9], mode: 'illustrative' })
  })

  it('labels an illustrative chart and offers a real dataset', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockImplementation(async () => new Response(JSON.stringify({ id: 'job3', kind: 'chart_data', status: 'running' })))
    renderCard(handsOn({ kind: 'chart', provider: 'vega-lite', hands_on: null, data_origin: 'illustrative', kind_label: 'Illustrative chart' }))
    expect(screen.getByText('Illustrative chart')).toBeInTheDocument()
    expect(screen.getByText('Illustrative')).toBeInTheDocument()
    expect(screen.getByLabelText("Where this chart's numbers come from")).toHaveTextContent('made-up values')
    await userEvent.click(screen.getByRole('button', { name: 'More' }))
    await userEvent.click(screen.getByRole('menuitem', { name: /Use real data/ }))
    await waitFor(() => expect(fetchMock.mock.calls.some(([url]) => url === '/api/projects/3/chart-data')).toBe(true))
  })

  it('gives the post’s numbers their own badge', () => {
    renderCard(handsOn({ kind: 'chart', provider: 'vega-lite', hands_on: null, data_origin: 'post_numbers', kind_label: 'Chart' }))
    expect(screen.getByText('Post’s numbers')).toBeInTheDocument()
  })

  it('disables real data, pointing to Settings, while running code is off', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) =>
      String(url) === '/api/settings' ? new Response(JSON.stringify({ allow_code_execution: false })) : new Response('{}'),
    )
    renderCard(handsOn({ kind: 'chart', provider: 'vega-lite', hands_on: null, data_origin: 'illustrative', kind_label: 'Illustrative chart' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'More' })).toBeEnabled())
    await userEvent.click(screen.getByRole('button', { name: 'More' }))
    await waitFor(() => expect(screen.getByRole('menuitem', { name: /Use real data/ })).toHaveAttribute('aria-disabled', 'true'))
    expect(screen.getByText(/Needs “Run example code” in Settings/)).toBeInTheDocument()
  })

  it('follows the text job after Replace and says when the text was updated', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async (url) =>
      String(url) === '/api/images/9/upload' ? new Response(JSON.stringify({ ...handsOn(), provider: 'upload', text_job_id: 'job9' })) : new Response('{}'),
    )
    // The job finishes at once with one text edit.
    vi.stubGlobal(
      'EventSource',
      class {
        addEventListener(type: string, listener: (event: { lastEventId: string; data: string }) => void) {
          if (type === 'status')
            setTimeout(() =>
              listener({ lastEventId: '1', data: JSON.stringify({ status: 'succeeded', result: { text_edits: 1, text_summary: 'Named the new picture.' } }) }),
            )
        }
        close() {}
      },
    )
    renderCard(handsOn())
    await userEvent.upload(screen.getByLabelText('Upload replacement image'), new File(['x'], 'mine.png', { type: 'image/png' }))
    expect(await screen.findByText('Text updated to match')).toBeInTheDocument()
    expect(screen.getByText(/Named the new picture/)).toBeInTheDocument()
    vi.stubGlobal(
      'EventSource',
      class {
        addEventListener() {}
        close() {}
      },
    )
  })

  it('points to Settings when running code is off', () => {
    renderCard(handsOn({ status: 'error', url: null, error: 'Running example code is off. Turn on “Run example code” in Settings to draw this chart.' }))
    expect(screen.getByRole('link', { name: 'Open Settings' })).toHaveAttribute('href', '/settings')
  })
})

describe('image room helpers', () => {
  it('ranks by score with ruled-out ideas last and formats scores', () => {
    expect(rankPitches(ROOM.pitches ?? []).map((p) => p.index)).toEqual([0, 1, 2])
    expect(scoreLabel(8.5)).toBe('8.5/10')
    expect(scoreLabel(7)).toBe('7/10')
  })
})

describe('ideas board helpers', () => {
  const pitch = (index: number, extra: Partial<PitchOut> = {}): PitchOut => ({
    index,
    format: 'venn',
    format_label: 'Venn',
    hook: `Idea ${index}`,
    concept: '',
    ...extra,
  })

  it('lays the board out: on show, not drawn yet (newest round first), drawn before, ruled out', () => {
    const board = boardSections([
      pitch(0, { current: true, tried: true }),
      pitch(1, { tried: true, score: 9 }),
      pitch(2, { score: 8 }),
      pitch(3, { batch: 1, score: 5 }),
      pitch(4, { ruled_out: true }),
    ])
    expect(board.current?.index).toBe(0)
    expect(board.fresh.map((p) => p.index)).toEqual([3, 2])
    expect(board.tried.map((p) => p.index)).toEqual([1])
    expect(board.ruledOut.map((p) => p.index)).toEqual([4])
  })

  it('suggests formats first and toggles quick steers', () => {
    const formats = [
      { id: 'venn', label: 'Venn', group: 'Charts', when_to_use: '' },
      { id: 'drake', label: 'Nope / Yep', group: 'Classics', when_to_use: '' },
    ]
    expect(formatGroups(formats, ['drake']).map((g) => [g.group, g.formats.map((f) => f.id)])).toEqual([
      ['Suggested', ['drake']],
      ['Charts', ['venn']],
    ])
    expect(toggleSteer('', 'Simpler')).toBe('Simpler')
    expect(toggleSteer('Simpler; about deploys', 'simpler')).toBe('about deploys')
    expect(kindLabel({ kind: 'icon', kind_label: '' })).toBe('Icon')
    expect(kindLabel({ kind: 'icon', kind_label: 'Icons row' })).toBe('Icons row')
  })
})
