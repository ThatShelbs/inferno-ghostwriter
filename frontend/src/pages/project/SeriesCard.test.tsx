import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import type { ProjectOut } from '../../api/types.gen'
import { SeriesCard } from './SeriesCard'

const POST = { id: 3, title: 'Bar charts', markdown: '# Bar charts\n\nText.', series: null } as unknown as ProjectOut
const PART = {
  ...POST,
  series: { id: 4, title: 'Charts from zero', kind: 'progression', position: 2, count: 3, prev_id: 2, next_id: 5 },
} as ProjectOut

/** jsdom has no EventSource; the planning job never reports back, which is all these tests need. */
class FakeEventSource {
  addEventListener() {}
  close() {}
}
beforeEach(() => vi.stubGlobal('EventSource', FakeEventSource))

function setup(project: ProjectOut) {
  const fetchMock = vi
    .spyOn(globalThis, 'fetch')
    .mockImplementation(async () => new Response(JSON.stringify({ series_id: 4, project_id: 9, job_id: 'job-9' }), { status: 202 }))
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <SeriesCard project={project} busy={false} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return { fetchMock }
}

describe('SeriesCard', () => {
  it('starts a series from a post of its own', async () => {
    const { fetchMock } = setup(POST)
    await userEvent.click(screen.getByRole('button', { name: 'Start a series from this post' }))
    await userEvent.type(screen.getByLabelText(/Steer it/), 'Go deeper on color')
    await userEvent.click(screen.getByRole('button', { name: 'Plan the next part' }))
    await waitFor(() => {
      const call = fetchMock.mock.calls.find(([url]) => url === '/api/projects/3/next')
      expect(JSON.parse(String(call?.[1]?.body))).toEqual({ note: 'Go deeper on color' })
    })
  })

  it('shows where a part sits and links its neighbours', () => {
    setup(PART)
    expect(screen.getByText('Progression · Part 2 of 3')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Charts from zero' })).toHaveAttribute('href', '/series/4')
    expect(screen.getByRole('button', { name: 'Part 1' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Part 3' })).toBeInTheDocument()
    // Not the last part: the next post is already there.
    expect(screen.queryByRole('button', { name: /Write the next post/ })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Remove from series' })).toBeInTheDocument()
  })
})
