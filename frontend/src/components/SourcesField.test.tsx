import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useEffect, useState } from 'react'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { SourcePreviewOut } from '../api/types.gen'
import { toSourceIn, type SourceDraft } from '../lib/sources'
import { SourcesField } from './SourcesField'

const PREVIEW: SourcePreviewOut = {
  kind: 'folder',
  label: 'my-project',
  title: '',
  files_read: ['README.md', 'src/app.py'],
  skipped: { 'look like secrets': 1 },
  redacted: 0,
  characters: 900,
  truncated: false,
}

let latest: SourceDraft[] = []

function Harness({ initial = [] }: { initial?: SourceDraft[] }) {
  const [sources, setSources] = useState<SourceDraft[]>(initial)
  useEffect(() => {
    latest = sources
  }, [sources])
  return (
    <form onSubmit={(e) => e.preventDefault()}>
      <SourcesField sources={sources} setSources={setSources} />
    </form>
  )
}

const renderField = (initial?: SourceDraft[]) =>
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { mutations: { retry: false } } })}>
      <MemoryRouter>
        <Harness initial={initial} />
      </MemoryRouter>
    </QueryClientProvider>,
  )

afterEach(() => vi.restoreAllMocks())

describe('SourcesField', () => {
  it('checks a folder path as soon as it is added and shows what will be read', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify(PREVIEW)))
    renderField()

    await userEvent.type(screen.getByLabelText('Add a source'), '"C:\\code\\my-project"{Enter}')

    expect(await screen.findByText(/2 files will be read/)).toBeInTheDocument()
    expect(screen.getByText(/skipped: 1 look like secrets/)).toBeInTheDocument()
    expect(screen.getByText('Folder or file')).toBeInTheDocument()
    const call = fetchMock.mock.calls.find(([url]) => url === '/api/sources/preview')
    expect(JSON.parse(String(call?.[1]?.body))).toMatchObject({ kind: 'folder', ref: 'C:\\code\\my-project' })
    expect(latest.map((s) => s.check)).toEqual(['ok'])
  })

  it('does not submit the surrounding form when Enter adds a source', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValue(new Response(JSON.stringify({ ...PREVIEW, kind: 'web', files_read: [], characters: 1200 })))
    const submitted = vi.fn()
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter>
          <form onSubmit={submitted}>
            <Harness />
          </form>
        </MemoryRouter>
      </QueryClientProvider>,
    )
    await userEvent.type(screen.getByLabelText('Add a source'), 'https://example.com/post{Enter}')
    await screen.findByText(/1,200 characters/)
    expect(submitted).not.toHaveBeenCalled()
  })

  it('marks a source that cannot be read and offers to check again', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce(new Response(JSON.stringify({ detail: 'That repository is not public or was not found.' }), { status: 422 }))
      .mockResolvedValueOnce(new Response(JSON.stringify({ ...PREVIEW, kind: 'github', label: 'o/r' })))
    renderField()

    await userEvent.type(screen.getByLabelText('Add a source'), 'https://github.com/o/r{Enter}')
    expect(await screen.findByRole('alert')).toHaveTextContent(/not public or was not found/)
    expect(latest[0].check).toBe('error')

    await userEvent.click(screen.getByRole('button', { name: 'Check again' }))
    await waitFor(() => expect(latest[0].check).toBe('ok'))
    expect(fetchMock).toHaveBeenCalledTimes(2)
  })

  it('adds pasted text without calling the server, with a role and a note', async () => {
    const fetchMock = vi.spyOn(globalThis, 'fetch')
    renderField()

    await userEvent.click(screen.getByRole('button', { name: 'Paste text' }))
    await userEvent.type(screen.getByLabelText('Text to use as a source'), 'A viral tweet about pandas')
    await userEvent.click(screen.getByRole('button', { name: 'Add this text' }))
    await userEvent.selectOptions(screen.getByLabelText(/relates to the post/), 'react')
    await userEvent.type(screen.getByLabelText(/Note about/), 'Lead with the claim')

    expect(fetchMock).not.toHaveBeenCalled()
    expect(latest.map(toSourceIn)).toEqual([
      { kind: 'text', ref: '', text: 'A viral tweet about pandas', file_id: '', role: 'react', note: 'Lead with the claim' },
    ])
  })

  it('explains what to paste when the line is not an address or a path, and can remove a source', async () => {
    renderField()
    await userEvent.type(screen.getByLabelText('Add a source'), 'just some words{Enter}')
    expect(screen.getByText(/Paste a GitHub or web address/)).toBeInTheDocument()
    expect(latest).toHaveLength(0)

    await userEvent.click(screen.getByRole('button', { name: 'Paste text' }))
    await userEvent.type(screen.getByLabelText('Text to use as a source'), 'Some notes')
    await userEvent.click(screen.getByRole('button', { name: 'Add this text' }))
    expect(latest).toHaveLength(1)
    await userEvent.click(screen.getByRole('button', { name: /^Remove/ }))
    expect(latest).toHaveLength(0)
  })

  it('stops offering more once the limit is reached', () => {
    const six = Array.from({ length: 6 }, (_, i) => ({ key: `k${i}`, kind: 'text' as const, text: `note ${i}`, label: `note ${i}`, role: 'auto' as const }))
    renderField(six)
    expect(screen.queryByLabelText('Add a source')).not.toBeInTheDocument()
    expect(screen.getByText(/up to 6 sources/)).toBeInTheDocument()
  })
})
