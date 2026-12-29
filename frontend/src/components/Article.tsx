import { Fragment, type ReactNode } from 'react'
import ReactMarkdown, { type Components } from 'react-markdown'
import remarkGfm from 'remark-gfm'

import type { ImageOut } from '../api/types.gen'
import { fullCaption, splitArticle, splitHeader } from '../lib/article'
import { tagBlocks } from '../lib/richText'

export function Figure({ image }: { image: ImageOut }) {
  if (!image.url) return null
  return (
    <figure className="my-8">
      <img src={image.url} alt={image.alt} className="w-full rounded-xl border border-line" loading="lazy" />
      {fullCaption(image) && <figcaption className="mt-2 text-center font-sans text-sm text-muted">{fullCaption(image)}</figcaption>}
    </figure>
  )
}

/** Render a link yourself (e.g. to add a reference's actions next to it); return undefined for a plain link. */
export type RenderLink = (href: string | undefined, children: ReactNode) => ReactNode | undefined

const TAGGED = [tagBlocks]

/** `tagged` marks each block with the slice of Markdown it came from, for editing in place (see `lib/richText`). */
export function Markdown({ children, renderLink, tagged }: { children: string; renderLink?: RenderLink; tagged?: boolean }) {
  const components: Components | undefined = renderLink
    ? {
        a: ({ href, children: label, node: _node, ...rest }) =>
          renderLink(href, label) ?? (
            <a href={href} {...rest}>
              {label}
            </a>
          ),
      }
    : undefined
  return (
    <ReactMarkdown remarkPlugins={[remarkGfm]} rehypePlugins={tagged ? TAGGED : undefined} components={components}>
      {children}
    </ReactMarkdown>
  )
}

/** One stretch of the post's text: the title block, or everything between two images. */
export interface TextChunk {
  id: string
  start: number
  end: number
  text: string
}

export function Article({
  markdown,
  images = [],
  renderImage,
  renderLink,
  wrapText,
}: {
  markdown: string
  images?: ImageOut[]
  renderImage?: (slot: string, image: ImageOut | undefined) => ReactNode
  renderLink?: RenderLink
  /** Put something around each stretch of text (the editor makes them clickable). */
  wrapText?: (chunk: TextChunk, content: ReactNode) => ReactNode
}) {
  const { title, subtitle, body } = splitHeader(markdown)
  const bySlot = new Map(images.map((img) => [img.slot_id, img]))
  const offset = markdown.length - body.length
  const wrap = (chunk: TextChunk, content: ReactNode) => (wrapText ? wrapText(chunk, content) : content)
  const header = (title || subtitle) && (
    <>
      {title && <h1>{title}</h1>}
      {subtitle && <p className="subtitle">{subtitle}</p>}
    </>
  )
  return (
    <article className="article">
      {header && <Fragment key="header">{wrap({ id: 'header', start: 0, end: offset, text: markdown.slice(0, offset) }, header)}</Fragment>}
      {splitArticle(body).map((part, index) =>
        part.type === 'text' ? (
          <Fragment key={index}>
            {wrap(
              { id: String(index), start: offset + part.start, end: offset + part.end, text: part.text },
              <Markdown renderLink={renderLink}>{part.text}</Markdown>,
            )}
          </Fragment>
        ) : (
          <div key={`${part.slot}-${index}`}>
            {renderImage ? renderImage(part.slot, bySlot.get(part.slot)) : bySlot.get(part.slot) && <Figure image={bySlot.get(part.slot)!} />}
          </div>
        ),
      )}
    </article>
  )
}
