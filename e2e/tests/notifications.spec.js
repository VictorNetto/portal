import { expect, test } from '@playwright/test'
import { adminToken, api, createUser, login, recordRvs, savedVuln } from '../support/api.js'
import { loginUI } from '../support/ui.js'

// The header bell: an unread count, the list, and each notice leading to its record.
test('the bell announces a status change and leads to the vulnerability', async ({ page }) => {
  const admin = await adminToken()
  const author = await createUser(admin, 'write_all')
  const colleague = await createUser(admin, 'write_all')
  const authorTok = await login(author.username, author.password)

  const v = await savedVuln(authorTok, { operator_ids: [author.id, colleague.id] })
  await api(`/vulnerabilities/${v.id}/send`, { token: authorTok, method: 'POST' })
  await recordRvs(v.id, `RVS-e2e-${v.id.slice(0, 8)}`)          // sent, accepted, RVS: three notices for the colleague

  await loginUI(page, colleague.username, colleague.password)
  const badge = page.locator('.bell .badge')
  await expect(badge).toHaveText('3')
  await page.click('.bell')
  const items = page.locator('.bellWrap .item')
  await expect(items).toHaveCount(3)
  await expect(items.first()).toContainText(`${v.internal_id} está em correção, com o RVS RVS-e2e-`)
  await expect(items.nth(2)).toContainText(`${author.username} enviou ${v.internal_id}`)
  await expect(page.locator('.bellWrap .item.unread')).toHaveCount(3)

  await items.first().click()
  await expect(page).toHaveURL(new RegExp(`/vulnerabilities/${v.id}$`))
  await expect(badge).toHaveText('2')

  await page.click('.bell')
  await page.click('.bellWrap .link:has-text("Marcar todas como lidas")')
  await expect(badge).toHaveCount(0)
  await expect(page.locator('.bellWrap .item.unread')).toHaveCount(0)
})

test('the author is not told about what they did themselves', async ({ page }) => {
  const author = await createUser(await adminToken(), 'write_all')
  const tok = await login(author.username, author.password)
  const v = await savedVuln(tok)
  await api(`/vulnerabilities/${v.id}/send`, { token: tok, method: 'POST' })
  await loginUI(page, author.username, author.password)
  await expect(page.locator('.bell')).toBeVisible()
  await expect(page.locator('.bell .badge')).toHaveCount(0)
})

test("the defense team's notice opens the vulnerability in its own pages", async ({ page }) => {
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
  const item = page.locator('.bellWrap .item', { hasText: `Nova vulnerabilidade recebida: ${v.internal_id}` })
  await item.click()
  await expect(page).toHaveURL(new RegExp(`/defense/vulnerabilities/${v.id}$`))
  await expect(page.locator('h1')).toContainText(v.identifier)
})
