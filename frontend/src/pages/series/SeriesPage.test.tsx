import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { SeriesOut, SeriesPartOut } from '../../api/types.gen'
import { SeriesPage } from './SeriesPage'

const part = (position: number, state: SeriesPartOut['state'], extra: Partial<SeriesPartOut> = {}): SeriesPartOut => ({
  project_id: 10 + position,
  position,
  title: `Charts ${position}`,
  prompt: '',
  state,
  stage: 'draft',
  outcome: null,
  error: null,
  thumbnail_url: null,
  plan: { title: `Charts ${position}`, level: `10${position}`, brief: `Brief ${position}`, covers: [`Topic ${position}`], avoids: [] },
  updated_at: '2026-12-01T00:00:00Z',
  ...extra,
})

const SERIES: SeriesOut = {
  id: 4,
  persona_id: 1,
  persona_name: 'Shelby',
  title: 'Charts from zero',
  description: 'From one bar chart to dashboards.',
  kind: 'progression',
  brief: 'A series on charts',
  part_count: 3,
  dials: {},
  look: { enabled: true, ramp: 'viridis', surface: 'white' },
  template: { enabled: false, sections: [] },
  bible: { journey: 'From one chart to many.', running_jokes: [{ joke: 'The legend nobody reads', introduce_in: 1, callbacks_in: [3] }] },
  build_mode: 'linear',
  status: 'idle',
  job_id: null,
  error: null,
  stop_requested: false,
  parts: [part(1, 'written', { covered: 'Why sorted bars win.' }), part(2, 'planned'), part(3, 'planned')],
  created_at: '2026-12-01T00:00:00Z',
  updated_at: '2026-12-01T00:00:00Z',
}

/** jsdom has no EventSource; a started job never reports back, which is all these tests need. */
class FakeEventSource {
  addEventListener() {}
  close() {}
}
beforeEach(() => vi.stubGlobal('EventSource', FakeEventSource))

function setup(series: SeriesOut = SERIES) {
  const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, init) => {
    if (String(url).endsWith('/write')) return new Response(JSON.stringify({ id: 'job-1', kind: 'series_write', status: 'queued' }), { status: 202 })
    if (init?.method && init.method !== 'GET') return new Response(JSON.stringify(series))
    return new Response(JSON.stringify(series))
  })
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={['/series/4']}>
        <Routes>
          <Route path="/series/:id" element={<SeriesPage />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  const sent = (suffix: string, method: string) => {
    const call = fetchMock.mock.calls.find(([url, init]) => String(url).endsWith(suffix) && init?.method === method)
    return call?.[1]?.body ? JSON.parse(String(call[1].body)) : call ? {} : undefined
  }
  return { sent }
}

describe('SeriesPage', () => {
  it('lists the parts in order with what each covers, and the bible', async () => {
    setup()
    expect(await screen.findByRole('heading', { name: 'Charts from zero' })).toBeInTheDocument()
    expect(screen.getByText('1 of 3 parts written')).toBeInTheDocument()
    const parts = [...screen.getByRole('list', { name: 'Parts' }).children]
    expect(parts[0]).toHaveTextContent('Part 1 · 101')
    expect(parts[0]).toHaveTextContent('Why sorted bars win.')
    expect(parts[1]).toHaveTextContent('Topic 2')
    expect(screen.getByText(/The legend nobody reads/)).toBeInTheDocument()
  })

  it('writes the unwritten parts in the mode the author picks', async () => {
    const { sent } = setup()
    await userEvent.click(await screen.findByRole('radio', { name: /Several at once/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Write all 2 unwritten parts' }))
    await waitFor(() => expect(sent('/api/series/4/write', 'POST')).toEqual({ mode: 'parallel' }))
  })

  it('moves a part down', async () => {
    const { sent } = setup()
    await userEvent.click(await screen.findByRole('button', { name: 'Move Charts 1 down' }))
    await waitFor(() => expect(sent('/api/series/4/order', 'PUT')).toEqual({ project_ids: [12, 11, 13] }))
  })

  it('offers to resume after a pause', async () => {
    setup({ ...SERIES, error: 'Part 2 could not be written: limit' })
    expect(await screen.findByRole('button', { name: 'Resume: write the 2 remaining' })).toBeInTheDocument()
    expect(screen.getByText(/Part 2 could not be written/)).toBeInTheDocument()
  })
})
