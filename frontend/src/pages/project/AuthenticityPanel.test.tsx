import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { describe, expect, it, vi } from 'vitest'

import type { ProjectOut } from '../../api/types.gen'
import { AuthenticityPanel } from './AuthenticityPanel'
import { HumanizeResult } from './HumanizeResult'

const flag = (quote: string) => ({ quote, reason: 'Even rhythm', suggestion: '', source: 'scan' })
const PROJECT = {
  id: 3,
  markdown: '# T\n\nUse **pandas** daily. A second line.',
  authenticity: {
    score: 61,
    band: 'mostly_human',
    label: 'Mostly human',
    scan_score: 61,
    judge_score: null,
    verdict: '',
    human_signals: [],
    ai_signals: [],
    signals: [],
    flagged: [flag('Use pandas daily.'), flag('A line that is gone.')],
    judge_error: null,
    checked_at: '2026-01-01T00:00:00Z',
  },
} as unknown as ProjectOut

function setup(props: Partial<Parameters<typeof AuthenticityPanel>[0]> = {}) {
  const job = { id: 'j1', kind: 'humanize_post', status: 'running' }
  const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response(JSON.stringify(job)))
  const onStarted = vi.fn()
  render(
    <MemoryRouter>
      <QueryClientProvider client={new QueryClient()}>
        <AuthenticityPanel project={PROJECT} onStarted={onStarted} {...props} />
      </QueryClientProvider>
    </MemoryRouter>,
  )
  return { fetchMock, onStarted }
}

describe('AuthenticityPanel', () => {
  it('humanizes every flagged passage with one button', async () => {
    const { fetchMock, onStarted } = setup()
    await userEvent.click(screen.getByRole('button', { name: 'Humanize all (1)' }))
    await waitFor(() => expect(onStarted).toHaveBeenCalledWith(expect.objectContaining({ id: 'j1' })))
    expect(fetchMock.mock.calls.some(([url, init]) => url === '/api/projects/3/humanize' && init?.method === 'POST')).toBe(true)
  })

  it('waits while the text is busy or has unsaved edits', () => {
    setup({ dirty: true })
    expect(screen.getByRole('button', { name: 'Humanize all (1)' })).toBeDisabled()
  })

  it('offers Humanize for a sentence whose markup the check took out', async () => {
    setup()
    await userEvent.click(screen.getByRole('button', { name: /Full report/ }))
    expect(screen.getByRole('button', { name: 'Humanize' })).toBeEnabled()
    expect(screen.getByRole('button', { name: 'Already changed' })).toBeDisabled()
  })
})

describe('HumanizeResult', () => {
  it('shows the scores, the rewrites and what was left alone', () => {
    render(
      <HumanizeResult
        result={{ score_before: 61, score_after: 84, changes: [{ before: 'Old.', after: 'New.' }], left: [{ quote: 'Kept.', reason: 'it added a link' }] }}
      />,
    )
    expect(screen.getByText('Humanized 1 passage: 61 → 84 out of 100')).toBeInTheDocument()
    expect(screen.getByText('New.', { exact: false })).toBeInTheDocument()
    expect(screen.getByText('Last try: it added a link.')).toBeInTheDocument()
  })

  it('says so when nothing beat the original', () => {
    render(<HumanizeResult result={{ score_before: 90, score_after: 90, changes: [], left: [{ quote: 'Kept.', reason: 'x' }] }} />)
    expect(screen.getByText('Kept your post as it is (90 out of 100)')).toBeInTheDocument()
  })
})
