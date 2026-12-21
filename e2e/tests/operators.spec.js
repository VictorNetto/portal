import { expect, test } from '@playwright/test'
import { adminToken, cleanup, createUser, newVuln, tag } from '../support/api.js'
import { loginUI } from '../support/ui.js'

let admin
let writer
let other
const vulns = []

test.beforeAll(async () => {
  admin = await adminToken()
  writer = await createUser(admin, 'write_all')
  other = await createUser(admin, 'write_all')
})
test.afterAll(async () => cleanup(admin, { vulns }))

test.describe('operator picker', () => {
  test('starts with the logged user; "+" adds others; clicking a selected one removes it', async ({ page }) => {
    await loginUI(page, writer.username, writer.password)
    await page.goto('/vulnerabilities/new')
    const chips = page.locator('.opchips .opchip:not(.plus)')
    await expect(chips).toHaveText([writer.username])
    await expect(chips.first()).toHaveClass(/on/)

    await page.click('.opchip.plus')
    await page.fill('.opsearch', other.username)
    await page.click(`.opitem:has-text("${other.username}")`)
    await expect(chips).toHaveCount(2)                           // order follows the user list
    await expect(page.locator(`.opchip:has-text("${other.username}")`)).toHaveClass(/on/)

    await page.locator(`.opchip:has-text("${other.username}")`).click()                                   // unselect another user: disappears
    await expect(chips).toHaveText([writer.username])
    await chips.first().click()                                  // unselect myself: stays, unselected
    await expect(chips.first()).not.toHaveClass(/on/)
    await expect(chips).toHaveText([writer.username])
  })

  test('a saved vulnerability lists only its operators', async ({ page }) => {
    const v = await newVuln(admin, { identifier: `e2e-op-${tag()}`, operator_ids: [other.id] })
    vulns.push(v.id)
    await loginUI(page, writer.username, writer.password)
    await page.goto(`/vulnerabilities/${v.id}`)
    const chips = page.locator('.opchips .opchip:not(.plus)')
    await expect(chips).toHaveCount(2)                           // me (unselected, always visible) + the operator
    await expect(page.locator(`.opchip:has-text("${other.username}")`)).toHaveClass(/on/)
    await expect(page.locator(`.opchip:has-text("${writer.username}")`)).not.toHaveClass(/on/)
  })
})

test.describe('read-only role', () => {
  test('edition buttons are not offered at all', async ({ page }) => {
    const reader = await createUser(admin, 'read_all')
    const v = await newVuln(admin, { identifier: `e2e-ro-${tag()}` })
    vulns.push(v.id)
    await loginUI(page, reader.username, reader.password)
    await expect(page.locator('.btn.primary:has-text("Registrar"), .btn.primary:has-text("Criar")')).toHaveCount(0)
    await expect(page.locator('.sidebar [aria-label^="Criar"], .sidebar [aria-label^="Registrar"]')).toHaveCount(0)
    await expect(page.locator('.sidebar .navItem[aria-label="Operações"]')).toHaveCount(1)
    await expect(page.locator('h1')).toHaveCount(0)                    // the Hub opens straight on the lists
    await page.goto(`/vulnerabilities/${v.id}`)
    await expect(page.locator('.infoGrid .roVal').first()).toHaveText(v.identifier)   // shown as text...
    await expect(page.locator('.pageActions .btn.primary, .pageActions .btn.danger')).toHaveCount(0)
    await expect(page.locator('.infoGrid input, .mdEditor')).toHaveCount(0)              // ...with no editing controls
    await expect(page.locator('body')).not.toContainText('nenhum campo')   // no explanation text either
    await page.goto('/reports/new')
    await expect(page).toHaveURL(/\/hub/)                            // no creation screen for a reader
  })
})
