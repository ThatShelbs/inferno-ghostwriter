import { Bold, Check, Italic, Link2, X } from 'lucide-react'
import { memo, useEffect, useLayoutEffect, useRef, useState, type KeyboardEvent, type MouseEvent, type ReactNode, type RefObject } from 'react'

import { errorText } from '../api/client'
import type { ImageOut } from '../api/types.gen'
import { splitHeader } from '../lib/article'
import { cx } from '../lib/cx'
import { matchHotkey } from '../lib/hotkeys'
import { openText, replaceStretch, rewriteHeader, type OpenText } from '../lib/richText'
import { Article, Markdown, type RenderLink, type TextChunk } from './Article'
import { Button, Input } from './ui'

interface Point {
  x: number
  y: number
}

interface Session {
  chunk: TextChunk
  /** The post as it was when editing started (image jobs may change the saved one meanwhile). */
  base: string
  point: Point | null
}

const CLICKABLE = 'a, button, input, select, textarea, summary, label, [role="button"], figure'

/**
 * The rendered post, editable in place: click any text and type. One stretch (everything between two images) is open at a
 * time; clicking elsewhere, Esc or Ctrl/Cmd+S saves it as one change.
 */
export function EditableArticle({
  markdown,
  images,
  renderImage,
  renderLink,
  disabled,
  onSave,
  onEditing,
}: {
  markdown: string
  images: ImageOut[]
  renderImage: (slot: string, image: ImageOut | undefined) => ReactNode
  renderLink?: RenderLink
  /** Something is changing the post: it can be read, not edited. */
  disabled?: boolean
  onSave: (markdown: string) => Promise<unknown>
  onEditing?: (editing: boolean) => void
}) {
  const [session, setSession] = useState<Session | null>(null)
  // Text was highlighted when the mouse went down: that click only clears the highlight.
  const hadSelection = useRef(false)
  // Another stretch was clicked while this one was still being saved.
  const next = useRef<{ id: string; point: Point } | null>(null)

  const open = (chunk: TextChunk, point: Point | null) => {
    setSession({ chunk, base: markdown, point })
    onEditing?.(true)
  }
  const close = () => {
    setSession(null)
    onEditing?.(false)
  }

  const clicked = (chunk: TextChunk) => (event: MouseEvent) => {
    if (event.button !== 0 || (event.target as Element).closest(CLICKABLE)) return
    if (hadSelection.current || !window.getSelection()?.isCollapsed) return
    const point = { x: event.clientX, y: event.clientY }
    if (session) next.current = { id: chunk.id, point }
    else open(chunk, point)
  }

  return (
    <Article
      markdown={session?.base ?? markdown}
      images={images}
      renderImage={renderImage}
      renderLink={renderLink}
      wrapText={(chunk, content) => {
        if (session?.chunk.id === chunk.id) {
          return <StretchEditor session={session} current={markdown} onSave={onSave} onClose={close} />
        }
        // Clicked while another stretch was being saved: open it now that the post is up to date.
        const queued = !session && !disabled && next.current?.id === chunk.id
        return (
          <Stretch
            disabled={disabled}
            onPress={() => (hadSelection.current = !window.getSelection()?.isCollapsed)}
            onClick={clicked(chunk)}
            onOpen={() => open(chunk, null)}
            openNow={
              queued
                ? () => {
                    const point = next.current?.point ?? null
                    next.current = null
                    open(chunk, point)
                  }
                : undefined
            }
          >
            {content}
          </Stretch>
        )
      }}
    />
  )
}

const FRAME = '-mx-3 rounded-lg px-3'

/** A stretch of text that is not being edited: click it, or focus it and press Enter. */
function Stretch({
  children,
  disabled,
  onPress,
  onClick,
  onOpen,
  openNow,
}: {
  children: ReactNode
  disabled?: boolean
  onPress: () => void
  onClick: (event: MouseEvent) => void
  onOpen: () => void
  openNow?: () => void
}) {
  const pending = useRef(openNow)
  useEffect(() => {
    pending.current = openNow
  })
  const queued = !!openNow
  useEffect(() => {
    if (queued) pending.current?.()
  }, [queued])
  if (disabled) return <div className={FRAME}>{children}</div>
  return (
    <div
      className={cx(FRAME, 'cursor-text transition-colors hover:bg-surface-2/40 focus-visible:outline-2 focus-visible:outline-accent')}
      role="group"
      aria-label="Post text. Press Enter to edit."
      tabIndex={0}
      onMouseDown={onPress}
      onClick={onClick}
      onKeyDown={(event) => {
        if (event.key !== 'Enter' || event.target !== event.currentTarget) return
        event.preventDefault()
        onOpen()
      }}
    >
      {children}
    </div>
  )
}

/** What is being edited. Rendered once and never again: from then on the page belongs to the author's typing. */
const Content = memo(function Content({ text, header }: { text: string; header: boolean }) {
  if (!header) return <Markdown tagged>{text}</Markdown>
  const { title, subtitle } = splitHeader(text)
  return (
    <>
      {title && <h1>{title}</h1>}
      {subtitle && <p className="subtitle">{subtitle}</p>}
    </>
  )
})

function openHeader(root: HTMLElement, text: string): OpenText {
  const hasSubtitle = !!root.querySelector('.subtitle')
  return {
    read: () =>
      rewriteHeader(text, {
        title: root.querySelector('h1')?.textContent ?? '',
        subtitle: hasSubtitle ? (root.querySelector('.subtitle')?.textContent ?? '') : null,
      }),
    openSource: () => null,
  }
}

/** Put the caret where the author clicked (or at the start), or open the Markdown of a block that needs it. */
function placeCaret(root: HTMLElement, editor: OpenText, point: Point | null) {
  const target = point && document.elementFromPoint(point.x, point.y)
  if (target && root.contains(target)) {
    const area = editor.openSource(target)
    if (area) return area.focus({ preventScroll: true })
  }
  root.focus({ preventScroll: true })
  let range: Range | null = null
  if (point && 'caretPositionFromPoint' in document) {
    const caret = document.caretPositionFromPoint(point.x, point.y)
    if (caret) {
      range = document.createRange()
      range.setStart(caret.offsetNode, caret.offset)
    }
  } else if (point && 'caretRangeFromPoint' in document) range = (document as Document).caretRangeFromPoint(point.x, point.y)
  if (!range || !root.contains(range.startContainer)) {
    range = document.createRange()
    range.selectNodeContents(root)
  }
  range.collapse(true)
  const selection = window.getSelection()
  selection?.removeAllRanges()
  selection?.addRange(range)
}

function StretchEditor({
  session,
  current,
  onSave,
  onClose,
}: {
  session: Session
  /** The saved post as it is now. */
  current: string
  onSave: (markdown: string) => Promise<unknown>
  onClose: () => void
}) {
  const { chunk, base, point } = session
  const header = chunk.id === 'header'
  const root = useRef<HTMLDivElement>(null)
  const bar = useRef<HTMLDivElement>(null)
  const editor = useRef<OpenText | null>(null)
  const done = useRef(false)
  const [saving, setSaving] = useState(false)
  const [problem, setProblem] = useState('')

  /** The whole post with this stretch as it reads now; null when nothing changed, undefined when it cannot be placed. */
  const result = (): string | null | undefined => {
    const text = editor.current?.read() ?? chunk.text
    if (text === chunk.text) return null
    return replaceStretch(current, base, chunk, text) ?? undefined
  }

  const finish = () => {
    if (done.current) return
    const markdown = result()
    if (markdown === undefined) {
      setProblem('This passage was changed by something else while you were typing. Copy your words, choose Discard, and paste them back in.')
      return
    }
    done.current = true
    if (markdown === null) return onClose()
    setSaving(true)
    onSave(markdown).then(onClose, (error: unknown) => {
      done.current = false
      setSaving(false)
      setProblem(errorText(error))
    })
  }
  const discard = () => {
    done.current = true
    onClose()
  }

  // The listeners below are set once; they always see the latest of these.
  const latest = useRef({ finish, result, onSave })
  useEffect(() => {
    latest.current = { finish, result, onSave }
  })

  useLayoutEffect(() => {
    const el = root.current!
    editor.current = header ? openHeader(el, chunk.text) : openText(el, chunk.text)
    document.execCommand?.('defaultParagraphSeparator', false, 'p')
    document.execCommand?.('styleWithCSS', false, 'false')
    placeCaret(el, editor.current, point)
    return () => {
      // Left the page mid-edit (Back, a link): the words are saved, not lost.
      if (done.current) return
      const markdown = latest.current.result()
      if (markdown) void latest.current.onSave(markdown).catch(() => undefined)
    }
    // A session never changes: another click makes another one.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  useEffect(() => {
    const onDown = (event: PointerEvent) => {
      const target = event.target as Node
      if (!root.current?.contains(target) && !bar.current?.contains(target)) latest.current.finish()
    }
    const onLeave = (event: BeforeUnloadEvent) => {
      if (latest.current.result() !== null) event.preventDefault()
    }
    document.addEventListener('pointerdown', onDown, true)
    window.addEventListener('beforeunload', onLeave)
    return () => {
      document.removeEventListener('pointerdown', onDown, true)
      window.removeEventListener('beforeunload', onLeave)
    }
  }, [])

  const keys = (event: KeyboardEvent) => {
    const inSource = event.target instanceof HTMLTextAreaElement
    if (event.key === 'Escape' || matchHotkey(event, 'mod+s')) {
      event.preventDefault()
      event.stopPropagation()
      finish()
    } else if (inSource && event.key === 'Tab' && !event.shiftKey) {
      event.preventDefault()
      document.execCommand('insertText', false, '    ')
    } else if (inSource) return
    else if (matchHotkey(event, 'mod+k')) {
      event.preventDefault()
      event.stopPropagation()
      if (!header) bar.current?.querySelector<HTMLButtonElement>('[data-link]')?.click()
    } else if (matchHotkey(event, 'mod+u') || (header && (event.key === 'Enter' || matchHotkey(event, 'mod+b') || matchHotkey(event, 'mod+i')))) {
      event.preventDefault() // no such thing in Markdown, or in a title
    }
  }

  return (
    <>
      <div
        ref={root}
        className={cx(FRAME, 'editing ring-2 ring-accent outline-none')}
        contentEditable={!saving}
        suppressContentEditableWarning
        role="textbox"
        aria-multiline={!header}
        aria-label={header ? 'Title and subtitle' : 'Post text'}
        spellCheck
        onKeyDown={keys}
        onClick={(event) => editor.current?.openSource(event.target as Element)?.focus()}
        onPaste={(event) => {
          if (event.target instanceof HTMLTextAreaElement) return
          event.preventDefault()
          const text = event.clipboardData.getData('text/plain').replace(/\r\n?/g, '\n').trimEnd()
          document.execCommand('insertText', false, header ? text.replace(/\s+/g, ' ') : text.replace(/\n{2,}/g, '\n'))
        }}
        onDrop={(event) => event.preventDefault()}
      >
        <Content text={chunk.text} header={header} />
      </div>
      <EditBar bar={bar} root={root} header={header} saving={saving} problem={problem} onDone={finish} onDiscard={discard} />
    </>
  )
}

function EditBar({
  bar,
  root,
  header,
  saving,
  problem,
  onDone,
  onDiscard,
}: {
  bar: RefObject<HTMLDivElement | null>
  root: RefObject<HTMLDivElement | null>
  header: boolean
  saving: boolean
  problem: string
  onDone: () => void
  onDiscard: () => void
}) {
  const [linking, setLinking] = useState<{ range: Range; href: string } | null>(null)
  const [hint, setHint] = useState('')
  const startLink = () => {
    const selection = window.getSelection()
    if (!selection?.rangeCount || !root.current?.contains(selection.anchorNode)) return
    const range = selection.getRangeAt(0).cloneRange()
    const anchor = (range.startContainer.nodeType === 1 ? (range.startContainer as Element) : range.startContainer.parentElement)?.closest('a')
    if (anchor) range.selectNodeContents(anchor)
    if (range.collapsed) return setHint('Highlight the words to link first.')
    setHint('')
    setLinking({ range, href: anchor?.getAttribute('href') ?? '' })
  }
  const applyLink = () => {
    if (!linking) return
    root.current?.focus({ preventScroll: true })
    const selection = window.getSelection()
    selection?.removeAllRanges()
    selection?.addRange(linking.range)
    const href = linking.href.trim()
    if (href) document.execCommand('createLink', false, /^[a-z][a-z0-9+.-]*:|^[/#]/i.test(href) ? href : `https://${href}`)
    else document.execCommand('unlink')
    selection?.collapseToEnd()
    setLinking(null)
  }
  const mark = (command: 'bold' | 'italic') => {
    // A heading is bold already: taking that away has no Markdown.
    const at = window.getSelection()?.anchorNode
    const el = at?.nodeType === 1 ? (at as Element) : at?.parentElement
    if (command === 'bold' && el?.closest('h1, h2, h3, h4, h5, h6')) return setHint('Headings are already bold.')
    setHint('')
    document.execCommand(command)
  }
  const note = problem || hint

  return (
    <div
      ref={bar}
      role="toolbar"
      aria-label="Text editing"
      className="fixed bottom-16 left-1/2 z-30 w-max max-w-[calc(100vw-2rem)] -translate-x-1/2 rounded-xl border border-line bg-surface p-1.5 font-sans shadow-lg lg:bottom-6"
      // Keep the caret and the highlight in the text while a button is pressed.
      onMouseDown={(event) => {
        if (!(event.target instanceof HTMLInputElement)) event.preventDefault()
      }}
    >
      {note && (
        <p role={problem ? 'alert' : 'status'} className={cx('max-w-md px-2 py-1 text-sm', problem ? 'text-danger' : 'text-muted')}>
          {note}
        </p>
      )}
      {linking ? (
        <form
          className="flex items-center gap-1"
          onSubmit={(event) => {
            event.preventDefault()
            applyLink()
          }}
        >
          <Input
            autoFocus
            value={linking.href}
            onChange={(event) => setLinking({ ...linking, href: event.target.value })}
            onKeyDown={(event) => event.key === 'Escape' && setLinking(null)}
            placeholder="https://… (empty removes the link)"
            aria-label="Link address"
            className="w-72 text-sm"
          />
          <Button size="sm" type="submit">
            Apply
          </Button>
        </form>
      ) : (
        <div className="flex items-center gap-1">
          {!header && (
            <>
              <Button size="sm" variant="ghost" icon={<Bold className="size-4" />} aria-label="Bold" title="Bold (Ctrl/Cmd + B)" onClick={() => mark('bold')} />
              <Button
                size="sm"
                variant="ghost"
                icon={<Italic className="size-4" />}
                aria-label="Italic"
                title="Italic (Ctrl/Cmd + I)"
                onClick={() => mark('italic')}
              />
              <Button
                size="sm"
                variant="ghost"
                icon={<Link2 className="size-4" />}
                aria-label="Link"
                title="Link (Ctrl/Cmd + K)"
                data-link
                onClick={startLink}
              />
              <span className="mx-1 h-5 w-px bg-line" aria-hidden />
            </>
          )}
          <Button size="sm" variant="ghost" icon={<X className="size-4" />} onClick={onDiscard} disabled={saving} title="Drop what you changed in this passage">
            Discard
          </Button>
          <Button size="sm" icon={<Check className="size-4" />} onClick={onDone} loading={saving} title="Save (Esc, Ctrl/Cmd + S, or click anywhere else)">
            Done
          </Button>
        </div>
      )}
    </div>
  )
}
