import { expect, test, type Page } from '@playwright/test'
import path from 'node:path'
import { fileURLToPath } from 'node:url'

import { postImages } from './post'
import { shot } from './screenshots'

const here = path.dirname(fileURLToPath(import.meta.url))
const SAMPLE = path.resolve(here, 'fixtures/sample-post.md')

/** The editor's side rail groups its cards in collapsible sections; open every one so the tour can reach them. */
async function openRailGroups(page: Page) {
  const closed = page.locator('aside section > button[aria-expanded="false"]')
  while ((await closed.count()) > 0) await closed.first().click()
}

test('first run: persona, writing sample, voice profile, post, editor, export, themes', async ({ page }) => {
  // The whole first run, A/B test included, takes a few minutes in demo mode.
  test.setTimeout(300_000)
  await page.addInitScript(() => localStorage.setItem('inferno-ghostwriter-theme', 'light'))
  await page.goto('/')

  // First run lands on the setup guide.
  await expect(page.getByRole('heading', { name: /Welcome to Inferno Ghostwriter/ })).toBeVisible()
  await expect(page.getByText(/Claude is simulated/)).toBeVisible()
  await shot(page, 'getting-started/04-welcome')

  // Persona
  await page.getByRole('button', { name: /^3 Persona$/ }).click()
  await page.getByLabel('Persona name').fill('E2E Writer')
  await shot(page, 'getting-started/06-persona')
  await page.getByRole('button', { name: 'Create and continue' }).click()

  // Writing sample
  await expect(page.getByRole('heading', { name: 'Where does your voice come from?' })).toBeVisible()
  await page.getByLabel('Choose sample files').setInputFiles(SAMPLE)
  await expect(page.getByText('Added 1 sample.')).toBeVisible()
  await shot(page, 'getting-started/07-add-writing')
  await page.getByRole('button', { name: 'Continue' }).click()

  // Voice profile (streams, then shows the measured baseline)
  await page.getByRole('button', { name: 'Generate my voice profile' }).click()
  await expect(page.getByText('Version 1')).toBeVisible({ timeout: 60_000 })
  await expect(page.getByText('Words per sentence')).toBeVisible()
  await shot(page, 'voice-profile')
  await shot(page, 'getting-started/08-voice-profile')

  // New post from a single sentence
  await page.getByRole('button', { name: 'Write my first post' }).click()
  await page
    .getByLabel(/What should this post be about/)
    .fill('Why shipping a model is a promise, and the habits that keep it: evals, drift checks and a rollback plan')
  // Formula: the type is read from the brief, and a shuffle draws parts that suit it
  await page.getByLabel(/What should this post be about/).fill('How to replace a pie chart')
  await expect(page.getByRole('option', { name: 'Automatic: How-to' })).toBeAttached()
  await page.getByRole('button', { name: 'Shuffle the formula' }).click()
  await expect(page.getByLabel('Body', { exact: true })).not.toHaveValue('auto')
  await page.getByRole('button', { name: 'Shuffle the closer' }).click()
  await expect(page.getByLabel('Closer', { exact: true })).not.toHaveValue('auto')
  await page
    .getByLabel(/What should this post be about/)
    .fill('Why shipping a model is a promise, and the habits that keep it: evals, drift checks and a rollback plan')
  // Then an article type chosen by hand, its classic parts, and a different opener
  await page.getByLabel('Article type').selectOption({ label: 'Opinion / thought leadership' })
  await page.getByRole('button', { name: /Use the classic opinion formula/ }).click()
  await expect(page.getByLabel('Opener', { exact: true })).toHaveValue('contrarian')
  await page.getByLabel('Opener', { exact: true }).selectOption({ label: 'Joke: the confession' })
  await shot(page, 'formula')
  // Opening image: Auto names the styles that suit the post; pick one for this post
  await expect(page.getByText(/Pitches ideas across .*Versus split/)).toBeVisible()
  await page.locator('#opening-style').selectOption({ label: 'Versus split · suits this post' })
  await expect(page.getByText('Two columns: before and after, myth and reality, the old way and the new.')).toBeVisible()
  // Sources: something to write about (here pasted text; a repo, folder, page or screenshot work the same way)
  await page.getByRole('button', { name: 'Paste text' }).click()
  await page.getByLabel('Text to use as a source').fill('A tweet worth answering: "Nobody reads dashboards, they read the Slack summary."')
  await page.getByRole('button', { name: 'Add this text' }).click()
  await page.getByLabel(/relates to the post/).selectOption({ label: 'I am reacting to it' })
  await expect(page.getByText('Pasted text').first()).toBeVisible()
  await shot(page, 'getting-started/09-customize')
  await page.getByRole('button', { name: /Write my post/ }).click()
  await expect(page.getByText('Writing your post')).toBeVisible()

  // Editor with inline, credited images
  await expect(page.getByRole('heading', { name: 'Title', exact: true })).toBeVisible({ timeout: 90_000 })
  await openRailGroups(page)
  // The post remembers what it was written from
  await expect(page.getByRole('heading', { name: 'What this post is about' })).toBeVisible()
  await expect(page.getByText(/Pasted text · I am reacting to it/)).toBeVisible()
  await expect(page.getByRole('button', { name: /New options/ })).toBeVisible()
  await expect(postImages(page)).toHaveCount(4)
  await expect(page.getByText(/Author: E2E Writer; Made with Claude Opus 5\.6/).first()).toBeVisible()
  await shot(page, 'editor-day', { top: true })
  await shot(page, 'getting-started/10-editor', { top: true })

  // The opening image: its ideas room (ranked pitches, a steer, another format), the finalist strip, and retypeable words
  const opening = page.locator('figure').filter({ hasText: 'Opening image · Versus split' })
  await expect(opening).toBeVisible()
  for (const action of ['Ideas', 'Redraw', 'Redraw options', 'Edit', 'More']) {
    await expect(opening.getByRole('button', { name: action, exact: true })).toBeVisible()
  }
  // The rest of the tools wait in More (the opening image is never moved or removed)
  await opening.getByRole('button', { name: 'More', exact: true }).click()
  for (const action of ['Words', 'Replace', 'Caption', 'Download PNG']) {
    await expect(opening.getByRole('menuitem', { name: new RegExp(`^${action}`) })).toBeVisible()
  }
  await expect(opening.getByRole('menuitem', { name: /^Remove image/ })).toHaveCount(0)
  await page.keyboard.press('Escape')
  await expect(opening.getByRole('menu')).toHaveCount(0)
  await opening.getByRole('button', { name: 'Ideas' }).click()
  const ideas = page.getByRole('dialog', { name: 'Opening image ideas' })
  const pitches = ideas.getByRole('list', { name: 'Pitched ideas' }).getByRole('listitem')
  await expect(pitches).toHaveCount(4)
  await expect(ideas.getByText('Showing now').last()).toBeVisible()
  await expect(ideas.getByRole('button', { name: 'Draw this idea' }).first()).toBeVisible()
  await expect(ideas.getByLabel('Anything else? (optional)')).toBeVisible()
  await expect(ideas.getByRole('button', { name: 'Pitch new ideas' })).toBeVisible()
  await expect(ideas.getByRole('group', { name: 'Formats to consider' })).toBeVisible()
  await ideas.getByRole('button', { name: 'Close', exact: true }).click()
  await expect(ideas).toHaveCount(0)

  // The finalist strip: the judge's top candidates; picking another shows it at once
  const finalists = opening.getByLabel('Finalists')
  await expect(finalists.getByRole('button', { name: /^Finalist \d+: / })).toHaveCount(3)
  const other = finalists.getByRole('button', { name: /^Finalist \d+: /, pressed: false }).last()
  const otherName = (await other.getAttribute('aria-label')) ?? ''
  await other.click()
  const picked = finalists.getByRole('button', { name: otherName, exact: true })
  await expect(picked).toHaveAttribute('aria-pressed', 'true', { timeout: 30_000 })
  await expect(picked).toBeDisabled()
  await expect(finalists.getByRole('button', { name: /^Finalist \d+: /, pressed: true })).toHaveCount(1)

  await opening.getByRole('button', { name: 'More', exact: true }).click()
  await opening.getByRole('menuitem', { name: /^Words/ }).click()
  const words = page.getByRole('dialog', { name: 'Edit the words' })
  await words.getByRole('textbox').first().fill('Stop slicing your data')
  await words.getByRole('button', { name: 'Save words' }).click()
  await expect(words).toHaveCount(0, { timeout: 30_000 })
  // New words change what the picture says, so the text around it is matched in a job; wait for it before editing more text
  await expect(opening.getByRole('status')).toHaveCount(0, { timeout: 30_000 })
  await expect(opening.getByRole('button', { name: 'Redraw', exact: true })).toBeEnabled()

  // Source: what made the diagram, as a form and as JSON. A changed label is drawn again at once and kept as a version
  const diagram = page.locator('figure').filter({ has: page.getByLabel('Actions for Diagram') })
  const versions = diagram.getByRole('button', { name: /^Versions \(\d+\)$/ })
  const versionsBefore = Number(((await versions.textContent()) ?? '').replace(/\D/g, ''))
  await diagram.getByRole('button', { name: 'More', exact: true }).click()
  await diagram.getByRole('menuitem', { name: /^Source/ }).click()
  const sourceDialog = page.getByRole('dialog', { name: 'Source: Diagram' })
  await expect(sourceDialog.getByRole('button', { name: 'Apply' })).toBeDisabled()
  await sourceDialog.getByLabel('steps 1 · label').fill('Evaluate')
  await sourceDialog.getByRole('tab', { name: 'Source' }).click()
  await expect(sourceDialog.getByLabel('Diagram', { exact: true })).toHaveValue(/"label": "Evaluate"/)
  await sourceDialog.getByRole('button', { name: 'Apply' }).click()
  await expect(sourceDialog).toHaveCount(0, { timeout: 30_000 })
  await expect(diagram.getByRole('button', { name: `Versions (${versionsBefore + 1})` })).toBeVisible()
  await expect(diagram.getByText('New version on show.')).toBeVisible()
  // The new label is in the source the next time it is opened
  await diagram.getByRole('button', { name: 'More', exact: true }).click()
  await diagram.getByRole('menuitem', { name: /^Source/ }).click()
  await expect(sourceDialog.getByLabel('steps 1 · label')).toHaveValue('Evaluate')
  await page.keyboard.press('Escape')
  await expect(sourceDialog).toHaveCount(0)
  // If the label is named in the text, the text is matched in a job; wait for it before editing more text
  await expect(diagram.getByRole('status')).toHaveCount(0, { timeout: 30_000 })
  // Redraw options offers Freeform (house style rules off for this image) and the image's own colors, under More options
  await diagram.getByRole('button', { name: 'Redraw options' }).click()
  const redrawOptions = page.getByRole('dialog', { name: 'Redraw options' })
  await redrawOptions.getByRole('button', { name: /^More options/ }).click()
  await expect(redrawOptions.getByRole('switch', { name: 'Freeform' })).toHaveAttribute('aria-checked', 'false')
  await expect(redrawOptions.getByLabel('Colors for this image (optional)')).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(redrawOptions).toHaveCount(0)

  // References: every planned source, quote and resource is worked into the post, each one redrawable. How many follows
  // the post's length and its closing list (rolled from the text), so the test asks for all of them, not for a number
  await expect(page.getByRole('heading', { name: 'References' })).toBeVisible()
  const allPlaced = page.getByText(/^(\d+) of \1 in the post$/)
  await expect(allPlaced).toBeVisible()
  const placed = Number.parseInt((await allPlaced.textContent()) ?? '', 10)
  expect(placed).toBeGreaterThanOrEqual(5)
  await expect(page.getByRole('button', { name: /Show actions/ })).toHaveCount(placed)
  const source = page.getByRole('listitem', { name: /^Source: / }).first()
  const before = (await source.getByRole('link').textContent()) ?? ''
  await source.getByRole('button', { name: 'Redraw' }).click()
  await expect(source.getByRole('link')).not.toHaveText(before, { timeout: 60_000 })
  await expect(page.getByText(`${placed} of ${placed} in the post`)).toBeVisible()

  // Pick another title
  await page.getByRole('button', { name: 'Your Model Is a Promise, Not a Prototype', exact: true }).click()
  await expect(page.getByRole('heading', { level: 1, name: 'Your Model Is a Promise, Not a Prototype' }).first()).toBeVisible()

  // Tweak with feedback keeps the post and its images, then undo it
  await page.getByLabel(/Tweak with feedback/).fill('Add a joke to the opening')
  await page.getByRole('button', { name: 'Apply feedback' }).click()
  await expect(page.getByText('Feedback applied')).toBeVisible({ timeout: 60_000 })
  await expect(page.getByText(/nobody stopped them/)).toBeVisible()
  await expect(postImages(page)).toHaveCount(4)
  await page.getByRole('button', { name: 'Undo last change' }).click()
  await expect(page.getByText(/nobody stopped them/)).toHaveCount(0)

  // Highlight a sentence in the preview, compact it in place, then undo
  const sentence = 'A model in a notebook is a hypothesis.'
  const highlight = () =>
    page.evaluate((needle) => {
      const walker = document.createTreeWalker(document.querySelector('.article')!, NodeFilter.SHOW_TEXT)
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        const at = node.textContent?.indexOf(needle) ?? -1
        if (at < 0) continue
        const range = document.createRange()
        range.setStart(node, at)
        range.setEnd(node, at + needle.length)
        const selection = window.getSelection()!
        selection.removeAllRanges()
        selection.addRange(range)
        return
      }
      throw new Error('sentence not found')
    }, sentence)
  await highlight()
  await expect(page.getByRole('toolbar', { name: 'Section actions' })).toBeVisible()
  await page.getByRole('button', { name: 'Compact' }).click()
  await expect(page.getByText(/Ship it like you expect it to misbehave./)).toBeVisible({ timeout: 60_000 })
  await expect(page.getByText(sentence)).toHaveCount(0)
  await expect(postImages(page)).toHaveCount(4)
  await page.getByRole('button', { name: 'Undo last change' }).click()
  await expect(page.getByText(sentence)).toBeVisible()

  // Click into the text and type: no Markdown mode needed. Undo and redo step through it; a click elsewhere saves
  await page.getByText(sentence).click({ position: { x: 4, y: 12 } })
  const editor = page.getByRole('textbox', { name: 'Post text' })
  await expect(editor).toBeFocused()
  await page.keyboard.press('Home')
  await page.keyboard.type('Typed right here. ')
  await page.getByRole('heading', { name: 'History' }).click()
  await expect(editor).toHaveCount(0)
  await expect(page.getByText(`Typed right here. ${sentence}`)).toBeVisible()
  const undo = page.getByRole('group', { name: 'Undo and redo' }).getByRole('button', { name: 'Undo' })
  const redo = page.getByRole('group', { name: 'Undo and redo' }).getByRole('button', { name: 'Redo' })
  await undo.click()
  await expect(page.getByText('Typed right here.')).toHaveCount(0)
  await redo.click()
  await expect(page.getByText('Typed right here.')).toBeVisible()
  await undo.click()
  await expect(page.getByText('Typed right here.')).toHaveCount(0)

  // Stop a regeneration: the post is back as it was, and so are its images
  page.once('dialog', (dialog) => void dialog.accept()) // Regenerate?
  await page.getByRole('button', { name: 'Regenerate post' }).click()
  await expect(page.getByRole('heading', { name: 'Writing your post' })).toBeVisible()
  page.once('dialog', (dialog) => void dialog.accept()) // Stop writing?
  await page.getByRole('button', { name: 'Stop', exact: true }).click()
  await expect(page.getByText('Your post is whole and ready to edit.')).toBeVisible({ timeout: 60_000 })
  await expect(page.getByText(sentence)).toBeVisible()
  await expect(postImages(page)).toHaveCount(4)

  // Highlight the same sentence and add an image there: it lands after the paragraph, then one undo takes it out
  await highlight()
  await page.getByRole('button', { name: 'Add image' }).click()
  await expect(page.getByText('Image added')).toBeVisible({ timeout: 60_000 })
  await expect(postImages(page)).toHaveCount(5)
  await expect(page.getByText(/The diagram below shows it\./)).toBeVisible()
  await page.getByRole('button', { name: 'Undo last change' }).click()
  await expect(postImages(page)).toHaveCount(4)
  await expect(page.getByText(/The diagram below shows it\./)).toHaveCount(0)

  // Remaking the closing meme in another format fixes the text that described the old one; undo puts it back
  const closing = page.locator('figure').filter({ hasText: 'Closing meme' })
  // Earlier changes (the opening image's new words) may already have matched a line of text
  const synced = page.getByText(/The picture changed, so this line did too\./)
  const syncedBefore = await synced.count()
  await closing.getByRole('button', { name: 'Ideas' }).click()
  const memeIdeas = page.getByRole('dialog', { name: 'Meme ideas' })
  await expect(memeIdeas.getByRole('list', { name: 'Pitched ideas' }).getByRole('listitem')).toHaveCount(6)
  // Formats are things the room considers: tick one that is not the current format, then pitch a round in it.
  const formatChips = memeIdeas.getByRole('group', { name: 'Formats to consider' })
  await formatChips.getByRole('button', { name: 'Venn diagram', exact: true }).first().click()
  await memeIdeas.getByRole('button', { name: 'Pitch new ideas' }).click()
  // The board stays open while the new format is drawn, then the author closes it.
  await expect(closing.getByText('Text updated to match')).toBeVisible({ timeout: 60_000 })
  await expect(memeIdeas).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(memeIdeas).toHaveCount(0)
  await expect(synced).toHaveCount(syncedBefore + 1)
  await page.getByRole('button', { name: 'Undo last change' }).click()
  await expect(synced).toHaveCount(syncedBefore)

  // Brief & settings: the original brief, the planned outline, every dial
  await page.getByRole('button', { name: 'Edit brief & settings' }).click()
  const settings = page.getByRole('dialog', { name: 'Brief & settings' })
  await expect(settings.getByLabel(/Brief or outline/)).toHaveValue(
    'Why shipping a model is a promise, and the habits that keep it: evals, drift checks and a rollback plan',
  )
  await settings.getByRole('button', { name: /Outline Claude planned/ }).click()
  await settings.getByRole('button', { name: 'Use as my outline' }).click()
  await expect(settings.getByLabel(/Brief or outline/)).toHaveValue(/- The Launch Is the Easy Part/)
  await expect(settings.getByLabel('Publishing on')).toBeVisible()
  await expect(settings.getByLabel(/Audience/)).toBeVisible()
  await expect(settings.getByLabel('Opener', { exact: true })).toHaveValue('joke_confession')
  await shot(page, 'post-settings')
  await settings.getByRole('button', { name: 'Close', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Try another formula' })).toBeVisible()
  await expect(page.getByText('Opinion / thought leadership · Joke: the confession · Build the argument · One-line kicker')).toBeVisible()

  // Export dialog offers the article as one file, and platform bundles
  await page.getByRole('button', { name: 'Export' }).click()
  await shot(page, 'getting-started/11-export')
  for (const [name, ext] of [
    [/^PDF/, 'pdf'],
    [/^Word/, 'docx'],
    [/^HTML/, 'html'],
  ] as const) {
    const [file] = await Promise.all([page.waitForEvent('download'), page.getByRole('link', { name }).click()])
    expect(file.suggestedFilename()).toBe(`your-model-is-a-promise-not-a-prototype.${ext}`)
  }
  await page.getByRole('radio', { name: 'Gumroad' }).click()
  const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: /Download bundle/ }).click()])
  expect(download.suggestedFilename()).toBe('your-model-is-a-promise-not-a-prototype-gumroad.zip')
  await page.getByRole('radio', { name: 'LinkedIn' }).click()
  await page.getByRole('button', { name: 'Write with Claude' }).click()
  await expect(page.getByLabel('LinkedIn feed post')).toHaveValue(/I shipped a 94% accurate model on a Friday/)
  // Hands-on kit: build it, download it; demo mode has no GitHub CLI, so the dialog says how to get one
  await page.getByRole('radio', { name: /GitHub kit/ }).click()
  await page.getByRole('button', { name: 'Build kit' }).click()
  const kitZip = page.getByRole('button', { name: 'Download kit (.zip)' })
  await expect(kitZip).toBeVisible({ timeout: 30_000 })
  const [kit] = await Promise.all([page.waitForEvent('download'), kitZip.click()])
  expect(kit.suggestedFilename()).toBe('your-model-is-a-promise-not-a-prototype-kit.zip')
  await expect(page.getByText('Install the GitHub CLI', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Close' }).click()

  // AI-detection report
  await expect(page.getByRole('heading', { name: 'Reads as human' })).toBeVisible()
  await page.getByRole('button', { name: /Full report/ }).click()
  await expect(page.getByText('Scan signals (calibrated to your own posts)')).toBeVisible()
  // Humanize all: one job, one undoable change, and a list of what it did
  await page
    .getByRole('dialog')
    .getByRole('button', { name: /^Humanize all/ })
    .click()
  await expect(page.getByText(/^Humanized \d+ passages?: \d+ → \d+ out of 100|^Kept your post as it is|^Nothing to humanize/)).toBeVisible({ timeout: 60_000 })

  // Publish: the post is compared with what was generated; a hit's secret sauce goes into the playbook
  const teach = page
    .locator('div')
    .filter({ has: page.getByRole('heading', { name: 'Teach the persona' }) })
    .last()
  await expect(teach.getByText(/You changed \d+% of the generated text/)).toBeVisible()
  await teach.getByRole('button', { name: 'Compare' }).click()
  await expect(page.getByRole('dialog', { name: 'Generated vs. your version' }).locator('del').first()).toBeVisible()
  await page.getByRole('button', { name: 'Close' }).click()
  await page.getByRole('button', { name: 'Published', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Too early' })).toHaveAttribute('aria-pressed', 'true')
  await expect(teach.getByText('From your edits')).toBeVisible()
  await expect(teach.getByText(/Nothing to change|To review/)).toBeVisible({ timeout: 30_000 })
  await page.getByRole('button', { name: 'Medium hit' }).click()
  const sauce = teach.getByRole('listitem').filter({ hasText: 'Secret sauce' })
  await sauce.getByRole('button', { name: 'Review 2 suggestions' }).click({ timeout: 30_000 })
  const review = page.getByRole('dialog', { name: /^Secret sauce: / })
  await expect(review.getByText('Pick a side in the title and defend it in the first paragraph.')).toBeVisible()
  await review.getByRole('button', { name: 'Apply 2' }).click()
  await expect(sauce.getByText('Applied')).toBeVisible({ timeout: 30_000 })
  await sauce.getByRole('link', { name: /persona.s evolution/ }).click()
  await expect(page.getByRole('tab', { name: /Evolution/ })).toHaveAttribute('aria-selected', 'true')
  const playbook = page.getByRole('listitem').filter({ has: page.getByRole('button', { name: 'Forget this playbook entry' }) })
  await expect(playbook.filter({ hasText: 'Pick a side in the title and defend it in the first paragraph.' })).toBeVisible()
  await expect(playbook).toHaveCount(2)
  await page.goBack()
  await expect(page.getByRole('button', { name: 'Medium hit' })).toHaveAttribute('aria-pressed', 'true')

  // Persona switcher in the sidebar
  await page.getByRole('button', { name: /Writing as/ }).click()
  await expect(page.getByRole('dialog', { name: 'Switch persona' })).toBeVisible()
  await page.keyboard.press('Escape')

  // Night mode
  await page.getByRole('button', { name: /Theme: Day mode/ }).click()
  await expect(page.locator('html')).toHaveAttribute('data-theme', 'dark')
  await shot(page, 'editor-night', { top: true })

  // Posts list shows the thumbnail
  await page.getByRole('link', { name: 'Posts' }).click()
  await expect(page.getByRole('link', { name: 'Your Model Is a Promise, Not a Prototype' })).toBeVisible()
  await expect(page.getByText('Medium hit')).toBeVisible()
  await page.getByRole('button', { name: /^Draft/ }).click()
  await expect(page.getByRole('link', { name: 'Your Model Is a Promise, Not a Prototype' })).toHaveCount(0)
  await page.getByRole('button', { name: /^Published/ }).click()
  await expect(page.getByRole('link', { name: 'Your Model Is a Promise, Not a Prototype' })).toBeVisible()

  // A/B Test Mode: two blind versions, a pick with parts of the other one, then adopt what won
  await page.goto('/projects/new')
  await page.getByLabel(/What should this post be about/).fill('Why dashboards nobody opens keep getting built')
  await page.getByRole('radio', { name: /A\/B test/ }).click()
  await page.getByRole('button', { name: 'Write two versions' }).click()
  await expect(page.getByRole('heading', { name: 'Which post do you like better?' })).toBeVisible({ timeout: 120_000 })
  await expect(page.getByLabel('Post 1').locator('img').first()).toBeVisible()
  await shot(page, 'ab-compare')
  await page.getByRole('button', { name: 'Pick Post 2' }).click()
  await page.getByRole('checkbox', { name: /Opener/ }).check()
  await page.getByRole('checkbox', { name: /Image style/ }).check()
  await page.getByRole('button', { name: 'Keep Post 2 with the blend' }).click()
  await expect(page.getByRole('heading', { name: /^A\/B test: Post 2 was/ })).toBeVisible({ timeout: 120_000 })
  await page.getByRole('button', { name: 'Review the changes' }).click()
  const adopt = page.getByRole('dialog', { name: 'Adopt what won the A/B test' })
  await expect(adopt.getByText('In the post you kept').first()).toBeVisible()
  await adopt.getByRole('button', { name: /^Adopt \d+ change/ }).click()
  await expect(adopt).toBeHidden({ timeout: 60_000 })
  await expect(page.getByRole('heading', { name: /^A\/B test:/ })).toHaveCount(0)
  await expect(postImages(page).first()).toBeVisible()
})
