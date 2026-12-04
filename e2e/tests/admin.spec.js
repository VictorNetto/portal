import { expect, test } from '@playwright/test'
import { adminToken, api, createUser, login, newVuln, tag } from '../support/api.js'
import { autoDialogs, loginUI, navTo } from '../support/ui.js'

let admin

test.beforeAll(async () => { admin = await adminToken() })

const nav = (page, label) => page.locator(`.sidebar .navItem[aria-label="${label}"]`)

test.describe('administration', () => {
  test('users: create one (forced password change), change role, reset, deactivate', async ({ page }) => {
    autoDialogs(page, { promptValue: 'Reset-By-Admin-1' })
    await loginUI(page, 'admin', 'admin')
    await navTo(page, 'Usuários')
    await expect(page.locator('table').first()).toBeVisible()

    const username = `e2e-new-${tag()}`
    await page.click('.pageTop .btn.primary')                                 // Novo usuário
    await page.locator('.formRow input').first().fill(username)
    await page.locator('.formRow input[type=password]').fill('Temp-Pass-1234')
    await page.locator('.formRow select').selectOption('write_all')
    await page.click('.formActions .btn.primary')

    // the new user is opened in the detail panel
    const detail = page.locator('.detail')
    await expect(detail.locator('.dName')).toHaveText(username)
    await expect(detail.locator('.flag')).toBeVisible()                        // "troca obrigatória"
    await expect(page.locator(`tbody tr:has-text("${username}") .flag`)).toBeVisible()

    await detail.locator('select.roleSel').selectOption('read_restricted')
    await expect(detail.locator('select.roleSel')).toHaveValue('read_restricted')
    await expect(page.locator(`tbody tr:has-text("${username}")`)).toContainText('Leitor restrito')

    await detail.locator('.btn:has-text("Redefinir senha")').click()
    await expect(detail.locator('.flag')).toBeVisible()
    await detail.locator('.btn:has-text("Desativar")').click()
    await expect(detail.locator('.dHead .pill')).toHaveText('Inativo')
    await expect(page.locator(`tbody tr:has-text("${username}") .pill`)).toHaveText('Inativo')
    expect((await api('/auth/login', { body: { username, password: 'Reset-By-Admin-1' } })).status).toBe(401)
  })

  test('users: search and filters narrow the list; the selection lives in the URL', async ({ page }) => {
    const a = await createUser(admin, 'read_restricted')
    const b = await createUser(admin, 'write_restricted')
    await loginUI(page, 'admin', 'admin')
    await navTo(page, 'Usuários')

    await page.fill('.search', 'e2e-readrestricted')
    await expect(page.locator(`tbody tr:has-text("${a.username}")`)).toHaveCount(1)
    await expect(page.locator(`tbody tr:has-text("${b.username}")`)).toHaveCount(0)
    await page.fill('.search', 'e2e-')
    await page.locator('.toolbar select').first().selectOption('write_restricted')
    await expect(page.locator(`tbody tr:has-text("${b.username}")`)).toHaveCount(1)
    await expect(page.locator(`tbody tr:has-text("${a.username}")`)).toHaveCount(0)

    await page.click(`tbody tr:has-text("${b.username}")`)
    await expect(page).toHaveURL(new RegExp(`user=${b.id}`))
    await page.reload()
    await expect(page.locator('.detail .dName')).toHaveText(b.username)
  })

  test('users: the admin sees which records a restricted user can reach, and why', async ({ page }) => {
    const reader = await createUser(admin, 'read_restricted')
    const shared = await newVuln(admin, { identifier: `e2e-acc-${tag()}-shared`, viewer_ids: [reader.id] })
    const operated = await newVuln(admin, { identifier: `e2e-acc-${tag()}-operated`, operator_ids: [reader.id] })
    const hidden = await newVuln(admin, { identifier: `e2e-acc-${tag()}-hidden` })
    await loginUI(page, 'admin', 'admin')
    await page.goto(`/users?user=${reader.id}`)

    const rows = page.locator('.accessList tbody tr')
    await expect(rows).toHaveCount(2)
    await expect(page.locator(`.accessList tr:has-text("${shared.identifier}")`)).toContainText('Compartilhado')
    await expect(page.locator(`.accessList tr:has-text("${operated.identifier}")`)).toContainText('Operador')
    await expect(page.locator('.accessList')).not.toContainText(hidden.identifier)
    await expect(page.locator('.accessBox .tab').nth(1)).toContainText('(0)')

    // a role that reads everything has no list
    const writer = await createUser(admin, 'write_all')
    await page.goto(`/users?user=${writer.id}`)
    await expect(page.locator('.accessBox')).toContainText('todos os registros')
    for (const v of [shared, operated, hidden]) await api(`/vulnerabilities/${v.id}`, { token: admin, method: 'DELETE' })
  })

  test('Administração is a group of the one rail: users, logs and API keys', async ({ page }) => {
    await loginUI(page, 'admin', 'admin')
    const group = page.locator('.sidebar .navGroup:has(.navItem[aria-label="Administração"])')
    const subs = () => group.locator('.navSub').evaluateAll((els) => els.map((e) => e.getAttribute('aria-label')))
    expect(await subs()).toEqual(['Usuários', 'Logs de Auditoria', 'Chaves de API', 'Integração Blue Team'])
    await navTo(page, 'Usuários')
    await expect(page).toHaveURL(/\/users/)
    await expect(nav(page, 'Administração')).toHaveClass(/active/)
    await expect(nav(page, 'Operações')).toHaveCount(1)                     // the rest of the rail stays
    await navTo(page, 'Chaves de API')
    await expect(page).toHaveURL(/\/api-keys$/)
    await expect(group.locator('.navSub[aria-label="Chaves de API"]')).toHaveClass(/active/)
  })

  test('an auditor reaches the audit logs directly and has no Administração', async ({ page }) => {
    const auditor = await createUser(await adminToken(), 'auditor')
    await loginUI(page, auditor.username, auditor.password)
    await expect(nav(page, 'Logs de Auditoria')).toHaveCount(1)
    await expect(nav(page, 'Administração')).toHaveCount(0)
  })

  test('an admin cannot deactivate themselves: the button is not offered', async ({ page }) => {
    await loginUI(page, 'admin', 'admin')
    await navTo(page, 'Usuários')
    await page.click('tbody tr:has(td.uname:text-is("admin"))')
    await expect(page.locator('.detail .dName')).toBeVisible()          // shown by its name (ADM in the sample data)
    await expect(page.locator('.detail .btn:has-text("Desativar")')).toHaveCount(0)
    await expect(page.locator('.detail select.roleSel')).toHaveCount(0)
  })

  test('API keys: the plaintext is shown once, then only the prefix; revoking works', async ({ page }) => {
    autoDialogs(page)
    await loginUI(page, 'admin', 'admin')
    await navTo(page, 'Chaves de API')

    const label = `e2e-key-${tag()}`
    await page.click('.pageTop .btn.primary')
    await page.locator('.formRow input').first().fill(label)
    await expect(page.locator('.formActions .btn.primary')).toBeDisabled()       // at least one permission
    await page.locator('.scope').filter({ has: page.getByText('vulns:write', { exact: true }) }).locator('input').check()
    await page.click('.formActions .btn.primary')

    const reveal = page.locator('.keyReveal')
    await expect(reveal).toBeVisible()
    const plaintext = (await reveal.locator('.plaintext').innerText()).trim()
    expect(plaintext.length).toBeGreaterThanOrEqual(32)
    await reveal.locator('.btn.primary').click()                                // "Pronto" hides it for good
    await expect(reveal).toHaveCount(0)
    await page.reload()
    await expect(page.locator('body')).not.toContainText(plaintext)

    const row = page.locator(`tbody tr:has-text("${label}")`)
    await expect(row).toContainText(plaintext.slice(0, 8))                      // only the prefix is kept
    await expect(row.locator('.pill')).toHaveText('Ativa')
    await expect(row.locator('.scopeTag')).toHaveText(['vulns:write'])
    const ingest = (key) => fetch(`${process.env.E2E_BASE_URL || 'http://nginx:80'}/api/v1/vulnerabilities`, {
      method: 'POST', headers: { 'X-API-Key': key, 'Content-Type': 'application/json' },
      body: JSON.stringify({ identifier: `e2e-ingest-${tag()}` }),
    })
    expect((await ingest(plaintext)).status).toBe(201)                          // the key works...
    await row.locator('.link:has-text("Revogar")').click()
    await expect(row.locator('.pill')).toHaveText('Revogada')
    expect((await ingest(plaintext)).status).toBe(401)                          // ...until it is revoked
  })

  test('audit log: the filter bar narrows by action and actor; a click on a value filters by it', async ({ page }) => {
    const user = await createUser(admin, 'write_all')
    await login(user.username, user.password)
    await loginUI(page, 'admin', 'admin')
    await navTo(page, 'Logs de Auditoria')
    await expect(page.locator('tbody tr.row').first()).toBeVisible()

    // "/" menu: keys, then the action's values
    const input = page.locator('.filterbar input')
    await input.fill('/')
    await expect(page.locator('.filterbar .menu li').first()).toHaveText('action')
    await input.fill(`actor:${user.username} action:`)
    await page.locator('.filterbar .menu li', { hasText: /^login$/ }).click()
    await expect(page).toHaveURL(/q=actor/)
    // two logins: the first one (temporary password) and the one above
    await expect.poll(() => page.locator('tbody tr.row').count()).toBe(2)
    await expect(page.locator('tbody .act')).toHaveText(['login', 'login'])
    await expect(page.locator('tbody .actor').first()).toContainText(user.username)

    // negation: everything else that user did (they changed their password, too)
    await input.fill(`actor:${user.username} -action:login`)
    await expect.poll(() => page.locator('tbody .act').evaluateAll((els) => els.length > 0 && els.every((e) => e.textContent !== 'login'))).toBe(true)

    // clicking a value adds it; an invalid token is reported and ignored
    await input.fill(`actor:${user.username} action:nope`)
    await expect(page.locator('.ignored')).toContainText('action:nope')
    await input.fill(`actor:${user.username}`)
    await expect.poll(() => page.locator('tbody tr.row').count()).toBeGreaterThan(1)
    await page.locator('tbody .act', { hasText: /^update$/ }).first().click()
    await expect(input).toHaveValue(`actor:${user.username} action:update`)
    await expect.poll(() => page.locator('tbody .act').evaluateAll((els) => els.length > 0 && els.every((e) => e.textContent === 'update'))).toBe(true)

    // a row opens to show the whole detail; the URL keeps the search across a reload
    await page.locator('tbody tr.row td').first().click()
    await expect(page.locator('tbody tr.more')).toContainText('password')
    await page.reload()
    await expect(input).toHaveValue(`actor:${user.username} action:update`)
    await expect(page.locator('.pagination.top .pageInfo')).toContainText(/Mostrando 1-\d+ de \d+/)
  })

  test('the audit log is not reachable by a writer', async ({ page }) => {
    const user = await createUser(admin, 'write_all')
    await loginUI(page, user.username, user.password)
    await expect(nav(page, 'Logs de Auditoria')).toHaveCount(0)
    await page.goto('/audit-logs')
    await expect(page).toHaveURL(/\/hub/)
  })
})

test('Blue Team integration: the export and import columns, with a live preview', async ({ page }) => {
  // There is no default: the dev data's admin saved the layout this starts from, put back at the end.
  const original = (await api('/blue-team-layout', { token: admin })).data.layout
  expect(original).not.toBeNull()
  const restore = () => api('/blue-team-layout', { token: admin, method: 'PUT', body: original })
  try {
    autoDialogs(page)
    await loginUI(page, 'admin', 'admin')
    await navTo(page, 'Integração Blue Team')
    const exp = page.locator('[data-part="export"]')
    await expect(exp.locator('.cols tbody tr')).toHaveCount(15)
    await expect(exp.locator('.cols tbody td.n').nth(14)).toHaveText('O')               // lettered like a spreadsheet
    await expect(page.locator('.btn.primary', { hasText: 'Salvar' })).toBeDisabled()     // nothing changed yet

    // Rename a header, add a fixed column: the preview follows what is on screen.
    await exp.locator('.cols tbody tr').nth(1).locator('.headerInput').fill('Chave')
    await exp.locator('.addBtn').click()
    const last = exp.locator('.cols tbody tr').last()
    await last.locator('.headerInput').fill('Área')
    await last.locator('td.data select').selectOption('fixed')
    await last.locator('.valueInput').fill('Segurança')
    await expect(exp.locator('.previewTable thead th').nth(1)).toHaveText('Chave')
    await expect(exp.locator('.previewTable tbody tr')).toHaveCount(5)
    await expect(exp.locator('.previewTable tbody tr').first().locator('td').last()).toHaveText('Segurança')
    // A repeated header is shown as a problem, not saved.
    await last.locator('.headerInput').fill('chave')
    await expect(exp.locator('.previewError')).toContainText('repeated')
    await last.locator('.headerInput').fill('Área')

    // Move it to the top, save, and it stays after a reload.
    for (let i = 15; i > 0; i--) await exp.locator('.cols tbody tr').nth(i).locator('.tools .link').first().click()   // ↑ follows the row
    await page.click('.btn.primary:has-text("Salvar")')
    await expect(page.locator('.flash.ok .text')).toContainText('Layout salvo')
    await page.reload()
    await expect(exp.locator('.cols tbody tr').first().locator('.headerInput')).toHaveValue('Área')
    await expect(page.locator('.meta')).toContainText('Versão')
    const { data } = await api('/blue-team-layout', { token: admin })
    expect(data.layout.export[0]).toEqual({ header: 'Área', field: 'fixed', value: 'Segurança' })

    // The key: ID interno (now column C) by default; only an identifying column can be it.
    const row = (i) => exp.locator('.cols tbody tr').nth(i)
    await expect(row(2).locator('.keyTag')).toHaveText('Chave')
    await expect(row(0).locator('button.keyBtn:not(.keyNone)')).toHaveCount(0)                    // fixed text: never a key
    await expect(row(2)).toHaveClass(/isKey/)                                        // the key row is highlighted
    await expect(row(2).locator('.tools .danger')).toBeDisabled()
    await expect(exp.locator('.previewTable thead th.keyHead')).toHaveText('Chave')          // renamed above
    await row(3).locator('.keyBtn').click()                                          // Identificador
    await expect(row(3).locator('.keyTag')).toHaveText('Chave')
    await expect(row(2).locator('.keyBtn')).toHaveText('Definir como chave')
    await expect(exp.locator('.previewTable thead th.keyHead')).toHaveText('Identificador')

    // Options: the targets joined by "; ", a short description, the severity as a number.
    await row(8).locator('select[data-opt="sep"]').selectOption('semicolon')            // Alvos
    await expect(exp.locator('.previewTable tbody tr').first().locator('td').nth(8)).toHaveText('10.0.0.5; portal.exemplo.com.br')
    await row(5).locator('select[data-opt="labels"]').selectOption('number')            // Severidade
    await expect(exp.locator('.previewTable tbody tr').first().locator('td').nth(5)).toHaveText('4')
    await row(12).locator('.limitInput').fill('12')                                     // Descrição
    await expect(exp.locator('.previewTable tbody tr').first().locator('td').nth(12)).toHaveText(/^.{11}…$/)
    await expect(row(1).locator('td.opts')).toHaveText('—')                            // Lote: no options

    // The import always keeps its key and RV columns; others may be added and ignored.
    const imp = page.locator('[data-part="import"]')
    for (const i of [0, 1]) await expect(imp.locator('.cols tbody tr').nth(i).locator('.tools .danger')).toBeDisabled()
    await expect(imp.locator('.cols tbody tr').nth(0).locator('.keyTag')).toHaveText('Chave')     // the same buttons
    await expect(imp.locator('.cols tbody tr').nth(1).locator('button.keyBtn:not(.keyNone)')).toHaveCount(0)    // the only RV column
    await imp.locator('.addBtn').click()
    await imp.locator('.cols tbody tr').last().locator('.headerInput').fill('Observação')
    await expect(imp.locator('.cols tbody tr').last().locator('select')).toHaveValue('ignore')
    await page.click('.btn.primary:has-text("Salvar")')
    await expect(page.locator('.flash.ok .text')).toContainText('Layout salvo')
    const saved = (await api('/blue-team-layout', { token: admin })).data.layout
    expect(saved.export.find((c) => c.key).field).toBe('identifier')
    expect(saved.export.find((c) => c.field === 'targets').sep).toBe('semicolon')
    expect(saved.export.find((c) => c.field === 'description').limit).toBe(12)
    expect(saved.import.map((c) => c.field)).toEqual(['key', 'rv_id', 'ignore'])
  } finally {
    await restore()
  }
})
