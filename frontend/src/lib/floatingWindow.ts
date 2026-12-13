/**
 * An always-on-top little window (Document Picture-in-Picture, Chrome and Edge) that the app can render into, so a
 * helper stays visible over another site's tab. Where the browser has none, callers show the helper inline.
 */

interface DocumentPictureInPicture {
  requestWindow(options?: { width?: number; height?: number }): Promise<Window>
}

function pip(): DocumentPictureInPicture | undefined {
  return (window as unknown as { documentPictureInPicture?: DocumentPictureInPicture }).documentPictureInPicture
}

export const canFloat = () => typeof window !== 'undefined' && pip() !== undefined

/** Copy the app's styles (and its day/night theme class) into the floating window, so the helper looks the same. */
function copyStyles(target: Window) {
  for (const node of document.querySelectorAll('link[rel="stylesheet"], style')) {
    target.document.head.appendChild(node.cloneNode(true))
  }
  target.document.documentElement.className = document.documentElement.className
  for (const [key, value] of Object.entries(document.documentElement.dataset)) {
    if (value !== undefined) target.document.documentElement.dataset[key] = value
  }
  target.document.body.className = 'bg-surface text-fg'
}

/** Open the floating window (must run inside a click). Resolves to null when the browser has none or refuses. */
export async function openFloating(title: string, width = 380, height = 560): Promise<Window | null> {
  const api = pip()
  if (!api) return null
  try {
    const win = await api.requestWindow({ width, height })
    win.document.title = title
    copyStyles(win)
    return win
  } catch {
    return null
  }
}
