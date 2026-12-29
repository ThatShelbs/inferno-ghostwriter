import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { EditableArticle } from './EditableArticle'

const POST = '# Title\n\n*Sub.*\n\nFirst *stretch*.\n\n{{image:img1}}\n\nSecond stretch.\n'

// jsdom has no layout: say that a click hit nothing in particular, so the caret goes to the start.
beforeEach(() => {
  document.elementFromPoint = () => null
  window.getSelection()?.removeAllRanges()
})

function setup(onSave = vi.fn().mockResolvedValue(undefined), disabled = false) {
  const props = { images: [], renderImage: () => <button>image</button>, onSave, disabled }
  const view = render(<EditableArticle markdown={POST} {...props} />)
  return { onSave, change: (markdown: string) => view.rerender(<EditableArticle markdown={markdown} {...props} />) }
}

const type = (from: string, to: string) => {
  const editor = screen.getByRole('textbox')
  const walker = document.createTreeWalker(editor, NodeFilter.SHOW_TEXT)
  while (walker.nextNode()) if (walker.currentNode.nodeValue?.includes(from)) walker.currentNode.nodeValue = walker.currentNode.nodeValue.replace(from, to)
}

describe('EditableArticle', () => {
  it('opens the clicked text and saves it when the author clicks elsewhere', async () => {
    const { onSave } = setup()
    fireEvent.click(screen.getByText(/First/))
    expect(screen.getByRole('textbox', { name: 'Post text' })).toHaveTextContent('First stretch.')
    type('First', 'Opening')
    fireEvent.pointerDown(document.body)
    await waitFor(() => expect(screen.queryByRole('textbox')).toBeNull())
    expect(onSave).toHaveBeenCalledExactlyOnceWith(POST.replace('First', 'Opening'))
  })

  it('saves nothing when nothing changed, or on Discard', () => {
    const { onSave } = setup()
    fireEvent.click(screen.getByText('Second stretch.'))
    fireEvent.keyDown(screen.getByRole('textbox'), { key: 'Escape' })
    expect(screen.queryByRole('textbox')).toBeNull()

    fireEvent.click(screen.getByText('Second stretch.'))
    type('Second', 'Other')
    fireEvent.click(screen.getByRole('button', { name: 'Discard' }))
    expect(screen.getByText('Second stretch.')).toBeInTheDocument()
    expect(onSave).not.toHaveBeenCalled()
  })

  it('edits the title, and opens from the keyboard', async () => {
    const { onSave } = setup()
    fireEvent.keyDown(screen.getAllByRole('group', { name: /Press Enter to edit/ })[0], { key: 'Enter' })
    type('Title', 'New title')
    fireEvent.keyDown(screen.getByRole('textbox', { name: 'Title and subtitle' }), { key: 's', ctrlKey: true })
    await waitFor(() => expect(onSave).toHaveBeenCalledWith(POST.replace('# Title', '# New title')))
  })

  it('stays open with the words in it when saving fails', async () => {
    setup(vi.fn().mockRejectedValue(new Error('The post is being changed.')))
    fireEvent.click(screen.getByText('Second stretch.'))
    type('Second', 'Other')
    fireEvent.click(screen.getByRole('button', { name: 'Done' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The post is being changed.')
    expect(screen.getByRole('textbox')).toHaveTextContent('Other stretch.')
  })

  it('keeps a change made elsewhere meanwhile, and says so when it hit the same text', async () => {
    const { onSave, change } = setup()
    fireEvent.click(screen.getByText('Second stretch.'))
    type('Second', 'Other')
    act(() => change(POST.replace('First', 'Changed')))
    fireEvent.click(screen.getByRole('button', { name: 'Done' }))
    await waitFor(() => expect(onSave).toHaveBeenCalledWith(POST.replace('First', 'Changed').replace('Second', 'Other')))
  })

  it('refuses to overwrite the same text', () => {
    const { onSave, change } = setup()
    fireEvent.click(screen.getByText('Second stretch.'))
    type('Second', 'Other')
    act(() => change(POST.replace('Second', 'Synced')))
    fireEvent.click(screen.getByRole('button', { name: 'Done' }))
    expect(screen.getByRole('alert')).toHaveTextContent('changed by something else')
    expect(onSave).not.toHaveBeenCalled()
  })

  it('can only be read while something changes the post', () => {
    setup(undefined, true)
    fireEvent.click(screen.getByText('Second stretch.'))
    expect(screen.queryByRole('textbox')).toBeNull()
  })
})
