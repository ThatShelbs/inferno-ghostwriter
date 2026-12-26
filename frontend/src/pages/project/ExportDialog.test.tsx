import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { ExportDialog } from './ExportDialog'

afterEach(() => vi.restoreAllMocks())

describe('ExportDialog', () => {
  it('offers the article as PDF, Word and HTML whatever the platform', async () => {
    vi.spyOn(globalThis, 'fetch').mockImplementation(async () => new Response('{}', { status: 404 }))
    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <ExportDialog projectId={7} open onClose={() => {}} />
      </QueryClientProvider>,
    )
    const hrefs = () => [/^PDF/, /^Word/, /^HTML/].map((name) => screen.getByRole('link', { name }).getAttribute('href'))
    const expected = ['pdf', 'docx', 'html'].map((fmt) => `/api/projects/7/download/${fmt}`)
    expect(hrefs()).toEqual(expected)

    // The copy-and-paste options stay as they were.
    expect(screen.getByRole('button', { name: 'Copy article' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('radio', { name: 'Gumroad' }))
    expect(screen.queryByRole('button', { name: 'Copy article' })).toBeNull()
    expect(hrefs()).toEqual(expected)
  })
})
