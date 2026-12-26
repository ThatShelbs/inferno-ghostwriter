import type { Page } from '@playwright/test'
import { mkdirSync } from 'node:fs'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

const SCREENSHOTS = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '../../docs/screenshots')
// UPDATE_SCREENSHOTS=1 refreshes the README and docs screenshots in docs/screenshots.
const capture = process.env.UPDATE_SCREENSHOTS === '1'

/** Save a docs screenshot (only when UPDATE_SCREENSHOTS=1). ``top`` scrolls back up first, since clicks move the page. */
export async function shot(page: Page, name: string, { top, ...options }: { fullPage?: boolean; top?: boolean } = {}) {
  if (!capture) return
  if (top) await page.evaluate(() => window.scrollTo(0, 0))
  const file = path.join(SCREENSHOTS, `${name}.png`)
  mkdirSync(path.dirname(file), { recursive: true })
  await page.screenshot({ path: file, ...options })
}
