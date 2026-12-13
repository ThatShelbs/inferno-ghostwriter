import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'

import type { ProjectOut, SyncPreviewOut } from '../../api/types.gen'
import { pasteSummary, previewSummary, textToHtml } from '../../lib/published'
import { PublishedSyncDialog } from './PublishedSyncDialog'

const PROJECT = { id: 3, stage: 'ready', published_url: '' } as unknown as ProjectOut

const PREVIEW: SyncPreviewOut = {
  token: 'tok-12345678',
  source: 'paste',
  url: '',
  title: 'New title',
  old_title: 'Old title',
  subtitle: 'Sub',
  old_subtitle: 'Sub',
  title_changed: true,
  subtitle_changed: false,
  changes: [{ before: 'Old words.', after: 'New words.' }],
  images: [
    { action: 'kept', slot_id: 'hero', label: 'Opening image', current_url: '/a.png', published_url: null, caption: null, old_caption: '', note: '' },
    { action: 'replace', slot_id: 'img1', label: 'Chart', current_url: '/b.png', published_url: '/c.png', caption: 'Better', old_caption: 'Old', note: '' },
  ],
  words_before: 100,
  words_after: 102,
  changed_share: 0.04,
  warnings: [],
  unchanged: false,
  stage: 'ready',
}

class FakeEventSource {
  addEventListener() {}
  close() {}
}

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('published helpers', () => {
  it('counts a paste and words a preview', () => {
    expect(pasteSummary('<p>Two words</p><img src="x"><p>three more words</p>')).toEqual({ words: 5, images: 1 })
    expect(textToHtml('One\n\nTwo <b>')).toBe('<p>One</p>\n<p>Two &lt;b&gt;</p>')
    expect(previewSummary(PREVIEW)).toBe('Changed on the platform: the title, 1 paragraph (about 4% of the words changed), 1 image and 1 caption.')
    expect(previewSummary({ ...PREVIEW, unchanged: true })).toContain('Nothing to bring back')
  })
})

describe('PublishedSyncDialog', () => {
  it('previews a paste, then applies it', async () => {
    vi.stubGlobal('EventSource', FakeEventSource)
    const fetchMock = vi.spyOn(globalThis, 'fetch').mockImplementation(async (input) => {
      const url = String(input)
      if (url.endsWith('/published/preview')) return new Response(JSON.stringify(PREVIEW))
      if (url.endsWith('/published/apply')) return new Response(JSON.stringify({ id: 'job1', kind: 'sync_published', status: 'queued' }), { status: 202 })
      return new Response(JSON.stringify({ id: 'job1', status: 'running', progress: 0.5, message: 'Working' }))
    })
    render(
      <QueryClientProvider client={new QueryClient()}>
        <PublishedSyncDialog project={PROJECT} open onClose={() => {}} />
      </QueryClientProvider>,
    )
    const box = screen.getByRole('textbox', { name: 'Paste the published story here' })
    fireEvent.paste(box, {
      clipboardData: { getData: (type: string) => (type === 'text/html' ? '<h1>New title</h1><p>Some words here</p><img src="x">' : '') },
    })
    expect(box).toHaveTextContent('Pasted 5 words and 1 image.')
    await userEvent.click(screen.getByRole('button', { name: 'Preview changes' }))
    expect(await screen.findByText(/Changed on the platform/)).toBeInTheDocument()
    expect(screen.getByText('New picture')).toBeInTheDocument()
    expect(screen.getByText('New words.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Sync the post' }))
    await waitFor(() => {
      const apply = fetchMock.mock.calls.find(([url]) => String(url).endsWith('/published/apply'))
      expect(apply && JSON.parse(String(apply[1]?.body))).toEqual({ token: 'tok-12345678', learn: true, mark_published: true })
    })
    const preview = fetchMock.mock.calls.find(([url]) => String(url).endsWith('/published/preview'))
    expect(JSON.parse(String(preview?.[1]?.body)).html).toContain('<h1>New title</h1>')
  })
})
