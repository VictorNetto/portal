import { expect, test } from '@playwright/test'
import { adminToken, api, createUser, fixingVuln, login, savedVuln } from '../support/api.js'
import { loginUI } from '../support/ui.js'

// The header bell: the user's to-dos. A notice leads to its record and is marked done by itself
// once someone takes the action it asked for.
test('a retest to do: the bell counts it, leads to the vulnerability, and marks it done', async ({ page }) => {
  const admin = await adminToken()
  const author = await createUser(admin, 'write_all')
  const colleague = await createUser(admin, 'write_all')
  const team = await createUser(admin, 'defense')
  const authorTok = await login(author.username, author.password)
  const teamTok = await login(team.username, team.password)

  const v = await fixingVuln(authorTok, { operator_ids: [author.id, colleague.id] })
  await api(`/defense/vulnerabilities/${v.id}/transition`, { token: teamTok, body: { to: 'retesting' } })

  await loginUI(page, colleague.username, colleague.password)
  const badge = page.locator('.bell .badge')
  await expect(badge).toHaveText('1')
  await page.click('.bell')
  const item = page.locator('.bellWrap .item').first()
  await expect(item).toContainText(`Reteste ${v.internal_id}: a correção está pronta`)
  await item.click()
  await expect(page).toHaveURL(new RegExp(`/vulnerabilities/${v.id}$`))
  await expect(badge).toHaveCount(0)

  await api(`/vulnerabilities/${v.id}/transition`, { token: authorTok, body: { to: 'fixed' } })   // someone retests
  await page.click('.bell')
  await expect(page.locator('.bellWrap .empty')).toHaveText('Nada a fazer por enquanto.')
  await expect(page.locator('.bellWrap .item.resolved')).toContainText('Feito')
})

test('nobody gets a to-do for what they just did', async ({ page }) => {
  const author = await createUser(await adminToken(), 'write_all')
  const tok = await login(author.username, author.password)
  const v = await fixingVuln(tok, { operator_ids: [author.id] })
  await api(`/vulnerabilities/${v.id}/transition`, { token: tok, body: { to: 'retesting' } })
  await loginUI(page, author.username, author.password)
  await expect(page.locator('.bell')).toBeVisible()
  await expect(page.locator('.bell .badge')).toHaveCount(0)
})

test("the defense team's to-do opens the vulnerability in its own pages", async ({ page }) => {
  const admin = await adminToken()
  const author = await createUser(admin, 'write_all')
  const team = await createUser(admin, 'defense')
  const tok = await login(author.username, author.password)
  const v = await savedVuln(tok)
  await api(`/vulnerabilities/${v.id}/send`, { token: tok, method: 'POST' })

  await page.goto('/login')
  await page.fill('input[autocomplete=username]', team.username)
  await page.fill('input[type=password]', team.password)
  await page.click('button')
  await page.click('.bell')
  const item = page.locator('.bellWrap .item', { hasText: `Aceite ou assuma o risco de ${v.internal_id}` })
  await item.click()
  await expect(page).toHaveURL(new RegExp(`/defense/vulnerabilities/${v.id}$`))
  await expect(page.locator('h1')).toContainText(v.identifier)
})
