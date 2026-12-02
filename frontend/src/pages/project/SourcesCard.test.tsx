import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import type { PostSourceOut } from '../../api/types.gen'
import { SourcesCard } from './SourcesCard'

const base: PostSourceOut = { id: 'a', kind: 'folder', ref: 'C:\\code\\app', text: '', file_id: '', role: 'mine', note: '', label: 'app', status: 'ready' }

describe('SourcesCard', () => {
  it('renders nothing for a post with no sources', () => {
    const { container } = render(<SourcesCard sources={[]} onEdit={() => {}} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('shows the summary, exactly which files were read and what was skipped', async () => {
    const onEdit = vi.fn()
    render(
      <SourcesCard
        sources={[
          {
            ...base,
            summary: 'A small CLI for charts.',
            files_read: ['README.md', 'src/cli.py'],
            skipped: { 'look like secrets': 2, 'dependency or build folder': 5 },
            redacted: 1,
          },
          { ...base, id: 'b', kind: 'web', label: 'example.com', role: 'auto', status: 'error', error: 'Could not read the page.' },
        ]}
        onEdit={onEdit}
      />,
    )

    expect(screen.getByText('A small CLI for charts.')).toBeInTheDocument()
    expect(screen.getByText(/2 files read/)).toHaveTextContent(/skipped: 2 look like secrets, 5 dependency or build folder/)
    expect(screen.getByText(/1 key-like value blanked/)).toBeInTheDocument()
    expect(screen.getByText('src/cli.py')).toBeInTheDocument()
    expect(screen.getByText(/I made this/)).toBeInTheDocument()
    expect(screen.getByRole('alert')).toHaveTextContent('Could not read the page.')

    await userEvent.click(screen.getByRole('button', { name: 'Edit' }))
    expect(onEdit).toHaveBeenCalled()
  })
})
