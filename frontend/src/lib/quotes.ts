/** Text without inline Markdown (bold, code ticks, link targets) and with single spaces. */
function plain(text: string): string {
  return text
    .replace(/(?<!!)\[([^\]\n]*)\]\([^)\n]*\)/g, '$1')
    .replace(/[*_`]/g, '')
    .replace(/\s+/g, ' ')
    .trim()
}

/** Whether a passage a check quoted is still in the post. Checks read prose without its markup, so compare it that way. */
export function quoteInPost(markdown: string, quote: string): boolean {
  if (markdown.includes(quote)) return true
  const wanted = plain(quote)
  return !!wanted && plain(markdown).includes(wanted)
}
