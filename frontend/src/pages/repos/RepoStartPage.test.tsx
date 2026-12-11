import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { RepoScanOut } from '../../api/types.gen'
import { coursePartCount, figuresByNotebook, looksLikeRepo, move, startedPath, startRequest } from '../../lib/repos'
import { RepoStartPage } from './RepoStartPage'

const SCAN: RepoScanOut = {
  key: 'gh-abc',
  kind: 'github',
  ref: 'https://github.com/someone/uplift-course',
  label: 'someone/uplift-course',
  title: 'Uplift Course',
  about: 'A hands-on mini course.',
  license: 'MIT',
  languages: ['Jupyter Notebook', 'Python'],
  dependencies: ['pandas'],
  agent_files: [],
  file_count: 9,
  notebooks: [
    {
      path: 'notebooks/01_first_look.ipynb',
      title: 'A first look',
      number: 1,
      figures: ['notebooks/01_first_look.ipynb#cell3-1'],
      datasets: ['datasets/customers.csv'],
    },
    { path: 'notebooks/02_first_model.ipynb', title: 'A first model', number: 2, figures: ['images/02_model_lift.png'], datasets: [] },
    { path: 'notebooks/10_going_further.ipynb', title: 'Going further', number: 10, figures: [], datasets: [] },
  ],
  figures: [
    { id: 'notebooks/01_first_look.ipynb#cell3-1', url: '/api/repos/gh-abc/figure?id=a', notebook: 'notebooks/01_first_look.ipynb', alt: 'Spend by segment' },
    { id: 'images/02_model_lift.png', url: '/api/repos/gh-abc/figure?id=b', notebook: 'notebooks/02_first_model.ipynb', alt: 'Lift curve' },
    { id: 'images/logo.png', url: '/api/repos/gh-abc/figure?id=c', notebook: '', alt: 'Logo' },
  ],
  datasets: [{ id: 'datasets/customers.csv', kind: 'flat_file', name: 'customers.csv', rows: 4, size_bytes: 120 }],
  suggested: 'course_repo',
  reason: 'It has 3 numbered notebooks.',
  facts: { url: 'https://github.com/someone/uplift-course', stars: 42 },
}

const PERSONA = { id: 1, name: 'Shelby', is_active: true, voice_profile_version: 2 }

afterEach(() => vi.restoreAllMocks())

describe('repo helpers', () => {
  it('recognizes a GitHub address or a folder path', () => {
    expect(looksLikeRepo('https://github.com/a/b')).toBe(true)
    expect(looksLikeRepo('github.com/a/b')).toBe(true)
    expect(looksLikeRepo('C:\\Users\\me\\course')).toBe(true)
    expect(looksLikeRepo('/home/me/course')).toBe(true)
    expect(looksLikeRepo('pandas')).toBe(false)
  })

  it('moves a notebook up or down and stops at the ends', () => {
    expect(move(['a', 'b', 'c'], 2, -1)).toEqual(['a', 'c', 'b'])
    expect(move(['a', 'b', 'c'], 0, -1)).toEqual(['a', 'b', 'c'])
  })

  it('groups figures by notebook, with the rest of the repository last', () => {
    expect(figuresByNotebook(SCAN).map(([notebook, figures]) => [notebook, figures.length])).toEqual([
      ['notebooks/01_first_look.ipynb', 1],
      ['notebooks/02_first_model.ipynb', 1],
      ['', 1],
    ])
  })

  it('sends a course its included notebooks in the chosen order', () => {
    const choices = {
      style: 'course_repo' as const,
      order: ['notebooks/02_first_model.ipynb', 'notebooks/01_first_look.ipynb', 'notebooks/10_going_further.ipynb'],
      excluded: ['notebooks/10_going_further.ipynb'],
      part0: true,
      compare: null,
      figuresOff: ['images/logo.png'],
      brief: '  for analysts ',
      partCount: 5,
    }
    expect(coursePartCount(choices)).toBe(3)
    const body = startRequest(SCAN, choices, {}, 1)
    expect(body.notebooks).toEqual(['notebooks/02_first_model.ipynb', 'notebooks/01_first_look.ipynb'])
    expect(body).toMatchObject({ style: 'course_repo', part0: true, part_count: null, brief: 'for analysts', figures_off: ['images/logo.png'] })
    expect(startRequest(SCAN, { ...choices, style: 'intro' }, {}).notebooks).toBeNull()
    expect(startedPath({ series_id: 7, job_id: 'j' })).toBe('/series/7?job=j')
    expect(startedPath({ project_id: 3 })).toBe('/projects/3')
  })
})

describe('RepoStartPage', () => {
  it('scans, shows what it found and plans a course series in notebook order', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input, init) => {
      const url = String(input)
      if (url === '/api/personas') return new Response(JSON.stringify([PERSONA]))
      if (url === '/api/repos/scan') return new Response(JSON.stringify(SCAN))
      if (url === '/api/repos/start' && init?.method === 'POST') return new Response(JSON.stringify({ series_id: 9, job_id: 'job9' }), { status: 201 })
      if (url === '/api/formulas/catalog') return new Response(JSON.stringify({ article_types: [], openers: [], bodies: [], closers: [] }))
      return new Response('[]')
    })
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={['/repos/new']}>
          <Routes>
            <Route path="/repos/new" element={<RepoStartPage />} />
            <Route path="/series/:id" element={<p>Opened series</p>} />
          </Routes>
        </MemoryRouter>
      </QueryClientProvider>,
    )

    await userEvent.type(screen.getByLabelText(/Repository/), SCAN.ref)
    await userEvent.click(screen.getByRole('button', { name: 'Scan' }))
    const notebooks = await screen.findByRole('region', { name: 'Notebooks' })
    expect(within(notebooks).getAllByRole('listitem')).toHaveLength(3)
    expect(screen.getByText(/File: customers.csv/)).toBeInTheDocument()
    // The suggested style is chosen; Part 0 is on, so three notebooks make four parts.
    expect(screen.getByRole('radio', { name: /A series from my course notebooks/ })).toHaveAttribute('aria-checked', 'true')
    await userEvent.click(screen.getByRole('button', { name: 'Move 01_first_look.ipynb down' }))
    await userEvent.click(screen.getByRole('checkbox', { name: 'Include 10_going_further.ipynb' }))
    await userEvent.click(screen.getByRole('button', { name: /Plan the series \(3 parts\)/ }))

    await waitFor(() => expect(screen.getByText('Opened series')).toBeInTheDocument())
    const start = fetchMock.mock.calls.find(([url]) => url === '/api/repos/start')
    expect(JSON.parse(String(start?.[1]?.body))).toMatchObject({
      style: 'course_repo',
      notebooks: ['notebooks/02_first_model.ipynb', 'notebooks/01_first_look.ipynb'],
      part0: true,
    })
  })
})
