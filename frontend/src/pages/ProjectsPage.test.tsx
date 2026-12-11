import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { describe, expect, it, vi } from 'vitest'

import type { ProjectSummary } from '../api/types.gen'
import { ProjectsPage } from './ProjectsPage'

const post = (id: number, extra: Partial<ProjectSummary> = {}): ProjectSummary => ({
  id,
  persona_id: 1,
  persona_name: 'Shelby',
  title: `Post ${id}`,
  prompt: '',
  status: 'ready',
  stage: 'draft',
  outcome: null,
  thumbnail_url: null,
  created_at: '2026-12-01T00:00:00Z',
  updated_at: '2026-12-01T00:00:00Z',
  ...extra,
})

const POSTS = [
  post(1),
  post(2),
  post(3, { series: { id: 8, title: 'Charts from zero', kind: 'progression', position: 2, count: 5, prev_id: null, next_id: null } }),
]

function setup() {
  const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (url, init) => {
    const path = String(url)
    if (path === '/api/series' && init?.method === 'POST') return new Response(JSON.stringify({ series: { id: 9, parts: [] } }), { status: 201 })
    if (path === '/api/projects') return new Response(JSON.stringify(POSTS))
    if (path.startsWith('/api/personas')) return new Response(JSON.stringify([]))
    if (path === '/api/series/kinds') return new Response(JSON.stringify({ detail: 'Not found' }), { status: 404 })
    return new Response(JSON.stringify({}))
  })
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <MemoryRouter initialEntries={['/?select=1']}>
        <Routes>
          <Route path="/" element={<ProjectsPage />} />
          <Route path="/series/:id" element={<p>Series page</p>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return { fetchMock }
}

describe('ProjectsPage series', () => {
  it('badges a post in a series and groups picked posts in the order picked', async () => {
    const { fetchMock } = setup()
    expect(await screen.findByText('Series · 2/5')).toBeInTheDocument()
    expect(screen.getByRole('checkbox', { name: 'Select Post 3' })).toBeDisabled()
    const group = screen.getByRole('button', { name: 'Group posts into a series' })
    expect(group).toBeDisabled()
    await userEvent.click(screen.getByRole('checkbox', { name: 'Select Post 2' }))
    await userEvent.click(screen.getByRole('checkbox', { name: 'Select Post 1' }))
    await userEvent.click(screen.getByRole('button', { name: 'Group 2 posts into a series' }))
    const dialog = screen.getByRole('dialog')
    await userEvent.type(within(dialog).getByLabelText(/Series title/), 'Charts')
    await userEvent.click(within(dialog).getByText('Chapters'))
    await userEvent.click(within(dialog).getByRole('button', { name: 'Group into a series' }))
    await waitFor(() => {
      const call = fetchMock.mock.calls.find(([url, init]) => url === '/api/series' && init?.method === 'POST')
      expect(JSON.parse(String(call?.[1]?.body))).toEqual({ project_ids: [2, 1], title: 'Charts', kind: 'chapters', plan: false })
    })
    expect(await screen.findByText('Series page')).toBeInTheDocument()
  })
})
