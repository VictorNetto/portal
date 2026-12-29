import { expect, test } from '@playwright/test'
import { adminToken, api, cleanup, createUser, fixingVuln, login, newReport, pngBuffer, recordRv, reportVuln, savedVuln, tag } from '../support/api.js'
import { navTo } from '../support/ui.js'
let admin
let blue_team
let btToken
const vulns = []

test.beforeAll(async () => {
  admin = await adminToken()
  blue_team = await createUser(admin, 'blue_team')
  btToken = await login(blue_team.username, blue_team.password)
})
test.afterAll(async () => cleanup(admin, { vulns }))

// A sent vuln whose finding embeds an evidence image, as the red team writes them.
async function sentWithEvidence(identifier) {
  const v = await savedVuln(admin, { identifier, internal_notes: `segredo-${identifier}` })
  vulns.push(v.id)
  const form = new FormData()
  form.append('file', new Blob([pngBuffer(40, 20)], { type: 'image/png' }), 'prova.png')
  const res = await fetch(`${process.env.E2E_BASE_URL || 'http://nginx:80'}/api/vulnerabilities/${v.id}/attachments`, {
    method: 'POST', headers: { Authorization: `Bearer ${admin}` }, body: form,
  })
  const att = await res.json()
  await api(`/vulnerabilities/${v.id}`, {
    token: admin, method: 'PATCH',
    body: { version: v.version, finding_detail: `Prova:\n\n![prova](/api/attachments/${att.id}/content)` },
  })
  await api(`/vulnerabilities/${v.id}/send`, { token: admin, method: 'POST' })
  return v
}

// A vuln in fixing, for an RV id that is already taken.
async function fixingRv() {
  const v = await savedVuln(admin, { identifier: `e2e-used-${tag()}` })
  vulns.push(v.id)
  await api(`/vulnerabilities/${v.id}/send`, { token: admin, method: 'POST' })
  return (await recordRv(v.id)).data
}

// Opens a section from the left rail; Recebidas and Encerradas hold theirs as tabs.
const TAB_OF = {
  'Novas': 'Recebidas', 'Aguardando RV': 'Recebidas', 'Em correção': 'Em andamento', 'Em reteste': 'Em andamento',
  'Corrigidas': 'Encerradas', 'Aceitas sem correção': 'Encerradas',
}
async function section(page, label) {
  if (!TAB_OF[label]) return navTo(page, label)
  await navTo(page, TAB_OF[label])
  await page.click(`.top .tabs .tab:has-text("${label}")`)
}

async function loginBlueTeam(page) {
  await page.goto('/login')
  await page.fill('input[autocomplete=username]', blue_team.username)
  await page.fill('input[type=password]', blue_team.password)
  await page.click('button')
  await expect(page).toHaveURL(/\/blue-team\/new$/)
}

test('the Blue Team accepts a received vuln and records its RV id', async ({ page }) => {
  const id = `e2e-def-${tag()}`
  await sentWithEvidence(id)
  await loginBlueTeam(page)

  // Its own rail, nothing of the red team's.
  // Its own rail: one item per section, nothing of the red team's.
  await expect(page.locator('.sidebar .navItem .navLabel')).toHaveText(['Recebidas', 'Em andamento', 'Encerradas'])
  await expect(page.locator('.sidebar .navSub')).toHaveCount(0)
  // Recebidas: Novas and Aguardando RV as tabs, each in its own color.
  await expect(page.locator('.top .tabs .tab')).toHaveText(['Novas', 'Aguardando RV'])
  await expect(page.locator('.top .tabs .tab.active')).toHaveText('Novas')
  await expect(page.locator('html')).toHaveAttribute('data-entity', 'bt-new')
  await page.click('.profileBtn')
  await expect(page.locator('.menuItem', { hasText: 'Documentação' })).toHaveCount(1)       // its own guide
  await page.click('.profileBtn')

  const row = page.locator('tbody tr', { hasText: id })
  await expect(row.locator('td')).toHaveCount(5)                               // one status per tab: no status column
  await row.click()
  await expect(page).toHaveURL(/\/blue-team\/vulnerabilities\//)
  await expect(page.locator('h1')).toHaveText(id)
  await expect(page.locator('body')).not.toContainText(`segredo-${id}`)
  const img = page.locator('.mdView img')
  // The image is fetched with the token and swapped in; until then it has no src (yet "complete").
  await expect.poll(() => img.evaluate((el) => el.naturalWidth)).toBeGreaterThan(0)

  // No RV before accepting.
  await expect(page.locator('.rvForm')).toHaveCount(0)
  await page.click('.pageActions .btn.primary:has-text("Aceitar")')
  await expect(page.locator('.flash.ok .text')).toContainText('aceita')
  await expect(page.locator('.titleBlock p')).toContainText(`aceita por ${blue_team.username}`)

  const rv = `RV-e2e-${tag()}`
  await page.fill('.rvForm input', rv)
  await page.click('.rvForm .btn.primary')
  await expect(page.locator('.flash.ok .text')).toContainText('RV registrado')
  await expect(page.locator('.titleBlock p')).toContainText('Em correção')
  await expect(page.locator('.rvForm')).toHaveCount(0)
  await expect(page.locator('.timeline .rv')).toHaveText(rv)

  // The breadcrumb leads back to Novas, where it was opened; it now lives in "Em andamento".
  await expect(page.locator('.crumbs a')).toHaveText('Novas')
  await expect(page.locator('.sidebar .navItem.active')).toHaveAttribute('aria-label', 'Recebidas')
  await page.click('.crumbs a')
  await expect(page).toHaveURL(/\/blue-team\/new$/)
  await section(page, 'Aguardando RV')
  await expect(page.locator('.top .tabs .tab.active')).toHaveText('Aguardando RV')
  await expect(page.locator('html')).toHaveAttribute('data-entity', 'bt-wait')
  await section(page, 'Em andamento')
  await expect(page.locator('.top .tabs .tab')).toHaveText(['Em correção', 'Em reteste'])
  await expect(page.locator('.top .tabs .tab.active')).toHaveText('Em correção')
  await expect(page.locator('html')).toHaveAttribute('data-entity', 'bt-fixing')
  await expect(page.locator('tbody tr', { hasText: id })).toContainText(rv)
  // Encerradas: Corrigidas | Aceitas sem correção, in their own colors.
  await section(page, 'Aceitas sem correção')
  await expect(page.locator('.top .tabs .tab')).toHaveText(['Corrigidas', 'Aceitas sem correção'])
  await expect(page.locator('html')).toHaveAttribute('data-entity', 'bt-closed')
  await section(page, 'Corrigidas')
  await expect(page.locator('html')).toHaveAttribute('data-entity', 'vulns')
})

test('red-team pages are out of reach for a Blue Team account', async ({ page }) => {
  await loginBlueTeam(page)
  for (const path of ['/hub', '/users', '/reports/new']) {
    await page.goto(path)
    await expect(page).toHaveURL(/\/blue-team\/new$/)
  }
})

test('the Blue Team assumes the risk instead of fixing, and the red team sees why', async ({ page }) => {
  const id = `e2e-risk-${tag()}`
  const v = await sentWithEvidence(id)
  await loginBlueTeam(page)
  await page.goto(`/blue-team/vulnerabilities/${v.id}`)
  await page.click('.pageActions .btn:has-text("Aceitar sem correção")')
  const box = page.locator('.appDialog .modal')
  await box.locator('input').fill('Sistema será desativado em dezembro')
  await box.locator('.modalActions .btn', { hasText: 'Aceitar sem correção' }).click()
  await expect(page.locator('.flash.ok .text')).toContainText('Aceita sem correção')
  await expect(page.locator('.pageActions .btn')).toHaveText(['Desfazer aceite sem correção'])  // the only way back
  await expect(page.locator('.timeline .label')).toHaveText(['Recebida', 'Aceita sem correção'])
  await expect(page.locator('.riskReason')).toContainText('desativado em dezembro')

  const { data } = await api(`/vulnerabilities/${v.id}`, { token: admin })
  expect(data.status).toBe('risk_accepted')
  expect(data.risk_reason).toBe('Sistema será desativado em dezembro')
})

test('batch accept over a filtered selection', async ({ page }) => {
  const u = tag()
  const ids = [`e2e-batch-${u}-a`, `e2e-batch-${u}-b`]
  const made = []
  for (const identifier of ids) {
    const v = await savedVuln(admin, { identifier })
    vulns.push(v.id); made.push(v)
    await api(`/vulnerabilities/${v.id}/send`, { token: admin, method: 'POST' })
  }
  await loginBlueTeam(page)
  await page.fill('.filterbar input', `e2e-batch-${u}`)
  await expect(page.locator('tbody tr:not(:has(td.empty))')).toHaveCount(2)
  await page.click('thead .check')
  await expect(page.locator('.selectionHint')).toContainText('2')
  await page.click('.batchWrap .btn')
  await page.locator('.rowMenuInline button').getByText('Aceitar', { exact: true }).click()
  await page.locator('.appDialog .modal .modalActions .btn').last().click()
  await expect(page.locator('.flash.ok .text')).toContainText('2 vulnerabilidade(s) aceita(s)')
  // They left "Novas" and wait for their RV, together, in one lote.
  await expect(page.locator('tbody tr:not(:has(td.empty))')).toHaveCount(0)
  await section(page, 'Aguardando RV')
  await expect(page.locator('.filterbar input')).toHaveValue('')                 // each section starts clean
  await page.fill('.filterbar input', `e2e-batch-${u}`)
  await expect(page.locator('.lote')).toHaveCount(1)
  await expect(page.locator('.lote tbody tr')).toHaveCount(2)
  const groups = new Set()
  for (const v of made) {
    const { data } = await api(`/vulnerabilities/${v.id}`, { token: admin })
    expect(data.accepted_at).toBeTruthy()
    groups.add((await api(`/blue-team/vulnerabilities/${v.id}`, { token: btToken })).data.rv_group_id)
  }
  expect(groups.size).toBe(1)
})

test('a report name selects its vulns, and a quoted filter keeps spaces', async ({ page }) => {
  const u = tag()
  const name = `e2e Rede ${u} Data Center`
  const r = await newReport(admin, { name })
  const a = await reportVuln(admin, r.id, { identifier: `e2e-pick-${u}-a`, finding_detail: 'f', mitigation: 'm' })
  const b = await reportVuln(admin, r.id, { identifier: `e2e-pick-${u}-b`, finding_detail: 'f', mitigation: 'm' })
  await api(`/reports/${r.id}/lock`, { token: admin, method: 'POST' })
  expect((await api(`/reports/${r.id}/send`, { token: admin, method: 'POST' })).status).toBe(200)
  vulns.push(a.id, b.id)
  const other = await savedVuln(admin, { identifier: `e2e-pick-${u}-other` })
  vulns.push(other.id)
  await api(`/vulnerabilities/${other.id}/send`, { token: admin, method: 'POST' })

  await loginBlueTeam(page)
  const rowsShown = page.locator('tbody tr:not(:has(td.empty))')
  await page.fill('.filterbar input', `report:"Rede ${u} Data"`)
  await page.keyboard.press('Escape')
  await expect(rowsShown).toHaveCount(2)
  // Unquoted, the value stops at the space: "Data" becomes a search on the identifier.
  await page.fill('.filterbar input', `report:${u} Data`)
  await page.keyboard.press('Escape')
  await expect(rowsShown).toHaveCount(0)

  // Clicking the report name selects its vulns (and only them), a second click clears them.
  await page.fill('.filterbar input', `e2e-pick-${u}`)
  await page.keyboard.press('Escape')
  await expect(rowsShown).toHaveCount(3)
  await page.locator('tbody .repLink', { hasText: name }).first().click()
  await expect(page.locator('.selectionHint')).toContainText('2')
  await expect(page).toHaveURL(/\/blue-team\/new$/)                           // it selects, it does not open
  await expect(page.locator('tbody tr.selected')).toHaveCount(2)
  await page.locator('tbody .repLink', { hasText: name }).first().click()
  await expect(page.locator('.selectionHint')).toHaveCount(0)

  // Not a link where nothing can be done with the selection.
  await section(page, 'Corrigidas')
  await expect(page.locator('tbody .repLink')).toHaveCount(0)
})

test('each tab offers only the batch actions its vulns allow', async ({ page }) => {
  const u = tag()
  const made = []
  for (const s of ['a', 'b']) {
    const v = await savedVuln(admin, { identifier: `e2e-tabs-${u}-${s}` })
    vulns.push(v.id); made.push(v)
    await api(`/vulnerabilities/${v.id}/send`, { token: admin, method: 'POST' })
  }
  await loginBlueTeam(page)
  const menu = page.locator('.rowMenuInline button')
  const openMenu = async () => { await page.click('thead .check'); await page.click('.batchWrap .btn') }
  const filter = async () => { await page.fill('.filterbar input', `e2e-tabs-${u}`); await page.keyboard.press('Escape') }
  const okDialog = () => page.locator('.appDialog .modal .modalActions .btn').last().click()

  await filter()
  await openMenu()
  await expect(menu).toHaveText(['Aceitar', 'Aceitar sem correção'])
  await menu.getByText('Aceitar', { exact: true }).click()
  await okDialog()

  // Aguardando RV lists lotes: the lote's checkbox selects its vulns.
  const openLoteMenu = async () => { await page.click('.loteHead .check'); await page.click('.batchWrap .btn') }
  await section(page, 'Aguardando RV')
  await filter()
  await openLoteMenu()
  await expect(menu).toHaveText(['Registrar RV', 'Aceitar sem correção', 'Tirar do lote'])
  await menu.filter({ hasText: 'Aceitar sem correção' }).click()
  await page.locator('.appDialog .modal input').fill('Sistema em desativação')
  await okDialog()
  await expect(page.locator('.flash.ok .text')).toContainText('2')

  await section(page, 'Aceitas sem correção')
  await filter()
  await openMenu()
  await expect(menu).toHaveText(['Desfazer aceite sem correção'])
  await menu.click()
  await okDialog()
  await expect(page.locator('.flash.ok .text')).toContainText('2')

  // Undone, they go back to Novas; accepted again, they wait for their RV, one id each.
  await section(page, 'Novas')
  await filter()
  await openMenu()
  await menu.getByText('Aceitar', { exact: true }).click()
  await okDialog()
  await section(page, 'Aguardando RV')
  await filter()
  await openLoteMenu()
  await menu.filter({ hasText: 'Registrar RV' }).click()
  const form = page.locator('.rvModal')
  const fields = form.locator('.rvRow input')
  await expect(form.locator('.rvRow .who')).toHaveText([new RegExp(`e2e-tabs-${u}-[ab]`), new RegExp(`e2e-tabs-${u}-[ab]`)])
  const used = (await fixingRv()).rv_id                                        // an id another vuln already has
  const rvA = `RV-e2e-${tag()}`
  await fields.nth(0).fill(rvA)
  await fields.nth(1).fill(` ${rvA.toLowerCase()}`)
  await form.locator('.btn.primary').click()
  await expect(form.locator('.fieldErr')).toHaveText(['ID repetido nesta lista.', 'ID repetido nesta lista.'])
  await fields.nth(1).fill(used)
  await form.locator('.btn.primary').click()
  await expect(form.locator('.rvRow')).toHaveCount(1)                            // the first was recorded
  await expect(form.locator('.fieldErr')).toContainText('already used')
  const rvB = `RV-e2e-${tag()}`
  await fields.nth(0).fill(rvB)
  await form.locator('.btn.primary').click()
  await expect(form).toHaveCount(0)

  await section(page, 'Em andamento')
  await filter()
  await expect(page.locator('tbody tr', { hasText: rvA })).toHaveCount(1)
  await expect(page.locator('tbody tr', { hasText: rvB })).toHaveCount(1)
  await section(page, 'Corrigidas')
  await expect(page.locator('tbody .check, thead .check')).toHaveCount(0)       // nothing to do here
})

test('the documentation shows the Blue Team only its own guide', async ({ page }) => {
  await loginBlueTeam(page)
  await page.click('.profileBtn')
  await page.click('.profileMenu .menuItem:has-text("Documentação")')
  await expect(page).toHaveURL(/\/docs\/blue-team$/)                         // its guide is the whole book
  await expect(page.locator('.toc .chapterLink')).toHaveText(['1.O Blue Team no portal'])
  await expect(page.locator('.toc .sections .tocLink')).toHaveText([
    '1.1.A sessão', '1.2.Notificações', '1.3.As seções e as vulnerabilidades', '1.4.Aceitar, exportar e registrar o RV', '1.5.Aceitar sem correção',
    '1.6.Várias vulnerabilidades de uma vez', '1.7.Filtros', '1.8.Depois do RV',
  ])
  await page.click('.toc .tocLink:has-text("Filtros")')
  await expect(page).toHaveURL(/\/docs\/def-filtros$/)
  await expect(page.locator('.prose code').first()).toHaveText('/')
  await page.click('.pager .prev')
  await expect(page.locator('.page h1')).toHaveText('Várias vulnerabilidades de uma vez')
  await page.goto('/docs/api')                                               // the red team's pages are not there
  await expect(page).toHaveURL(/\/docs\/blue-team$/)
})

test('a fix is handed back: retest requested, or closed without one', async ({ page }) => {
  const u = tag()
  const retest = await fixingVuln(admin, { identifier: `e2e-fix-${u}-retest` })
  const direct = await fixingVuln(admin, { identifier: `e2e-fix-${u}-direct` })
  const batch = [await fixingVuln(admin, { identifier: `e2e-fix-${u}-b1` }), await fixingVuln(admin, { identifier: `e2e-fix-${u}-b2` })]
  vulns.push(retest.id, direct.id, ...batch.map((v) => v.id))
  const okDialog = () => page.locator('.appDialog .modal .modalActions .btn').last().click()
  await loginBlueTeam(page)

  await page.goto(`/blue-team/vulnerabilities/${retest.id}`)
  await expect(page.locator('.pageActions .btn')).toHaveText(['Marcar como corrigida', 'Solicitar reteste'])
  await page.click('.pageActions .btn:has-text("Solicitar reteste")')
  await okDialog()
  await expect(page.locator('.flash.ok .text')).toContainText('Reteste solicitado')
  await expect(page.locator('.titleBlock p')).toContainText('Em reteste')
  await expect(page.locator('.pageActions .btn')).toHaveCount(0)                 // the outcome is the red team's

  await page.goto(`/blue-team/vulnerabilities/${direct.id}`)
  await page.click('.pageActions .btn:has-text("Marcar como corrigida")')
  await okDialog()
  await expect(page.locator('.titleBlock p')).toContainText('Corrigida')
  await expect(page.locator('.timeline .label')).toHaveText(['Recebida', 'Em correção', 'Corrigida'])   // no retest step

  // In batch, from "Em andamento".
  await section(page, 'Em andamento')
  await page.fill('.filterbar input', `e2e-fix-${u}-b`)
  await page.click('thead .check')
  await page.click('.batchWrap .btn')
  await expect(page.locator('.rowMenuInline button')).toHaveText(['Solicitar reteste', 'Marcar como corrigida'])
  await page.click('.rowMenuInline button:has-text("Solicitar reteste")')
  await okDialog()
  await expect(page.locator('.flash.ok .text')).toContainText('2')
  for (const v of batch) expect((await api(`/vulnerabilities/${v.id}`, { token: admin })).data.status).toBe('retesting')
})

test('a lote is exported whole, loses a vuln taken out, and is cancelled back to Novas', async ({ page }) => {
  const u = tag()
  const made = []
  for (const s of ['a', 'b', 'c']) {
    const v = await savedVuln(admin, { identifier: `e2e-lote-${u}-${s}` })
    vulns.push(v.id); made.push(v)
    await api(`/vulnerabilities/${v.id}/send`, { token: admin, method: 'POST' })
  }
  const res = await api('/blue-team/rv-groups', { token: btToken, method: 'POST', body: { vuln_ids: made.map((v) => v.id) } })
  const lote = res.data.group
  const okDialog = () => page.locator('.appDialog .modal .modalActions .btn').last().click()
  const filter = async (q) => { await page.fill('.filterbar input', q); await page.keyboard.press('Escape') }
  await loginBlueTeam(page)
  await section(page, 'Aguardando RV')
  await filter(`e2e-lote-${u}`)
  const head = page.locator('.loteHead')
  await expect(head).toHaveCount(1)
  // Only the count and the accept date: no lote number, no export record on screen.
  await expect(head.locator('.loteName')).toHaveText('3 vulnerabilidade(s)')
  await expect(head).toContainText('aceitas em')
  await expect(head).not.toContainText(`Lote`)
  await expect(head.locator('.exportWrap .btn')).toHaveText('Exportar')
  await expect(head.locator('.btn.danger')).toHaveText('Cancelar')

  // Export: the whole lote, whatever the filter shows.
  await filter(`e2e-lote-${u}-a`)
  await expect(page.locator('.lote tbody tr')).toHaveCount(1)
  await head.locator('.exportWrap .btn').click()
  const [download] = await Promise.all([page.waitForEvent('download'), page.click('.exportMenu button:has-text("CSV")')])
  expect(download.suggestedFilename()).toBe(`lote-${String(lote.number).padStart(4, '0')}.csv`)
  const csv = await (await download.createReadStream()).toArray().then((c) => Buffer.concat(c).toString('utf-8'))
  for (const v of made) expect(csv).toContain(v.identifier)
  const after = (await api('/blue-team/rv-groups', { token: btToken })).data.find((g) => g.id === lote.id)
  expect(after.export_count).toBe(1)

  // One out: back to Novas; the lote keeps the other two.
  await page.click('.loteHead .check')
  await page.click('.batchWrap .btn')
  await page.click('.rowMenuInline button:has-text("Tirar do lote")')
  await okDialog()
  await expect(page.locator('.flash.ok .text')).toContainText('1')
  await filter(`e2e-lote-${u}`)
  await expect(head.locator('.loteName')).toHaveText('2 vulnerabilidade(s)')

  // Cancelled: the rest go back to Novas.
  await head.locator('.btn.danger').click()
  await okDialog()
  await expect(page.locator('.flash.ok .text')).toContainText('2 vulnerabilidade(s) voltaram para Novas')
  await expect(head).toHaveCount(0)
  await section(page, 'Novas')
  await page.fill('.filterbar input', `e2e-lote-${u}`)
  await expect(page.locator('tbody tr:not(:has(td.empty))')).toHaveCount(3)
})

test('accepting every vuln the filter matches, across pages, makes one lote', async ({ page }) => {
  const u = tag()
  const made = []
  for (let i = 0; i < 53; i++) {
    const v = await savedVuln(admin, { identifier: `e2e-many-${u}-${String(i).padStart(2, '0')}` })
    vulns.push(v.id); made.push(v)
    await api(`/vulnerabilities/${v.id}/send`, { token: admin, method: 'POST' })
  }
  await loginBlueTeam(page)
  await page.fill('.filterbar input', `e2e-many-${u}`)
  await page.keyboard.press('Escape')
  await page.click('thead .check')
  await expect(page.locator('.selectAll')).toContainText('As 50 desta página estão selecionadas.')
  await page.click('.selectAll .linkBtn')
  await expect(page.locator('.selectAll')).toContainText('Todas as 53 estão selecionadas.')
  await expect(page.locator('.selectionHint')).toContainText('53')
  await page.click('.batchWrap .btn')
  await page.locator('.rowMenuInline button').getByText('Aceitar', { exact: true }).click()
  await page.locator('.appDialog .modal .modalActions .btn').last().click()
  await expect(page.locator('.flash.ok .text')).toContainText('53 vulnerabilidade(s) aceita(s)')
  await section(page, 'Aguardando RV')
  await page.fill('.filterbar input', `e2e-many-${u}`)
  await page.keyboard.press('Escape')
  await expect(page.locator('.lote')).toHaveCount(1)
  await expect(page.locator('.lote tbody tr')).toHaveCount(53)
})

test('Importar: the RV tool file records the RVs of the lote, and lists what it could not apply', async ({ page }) => {
  const u = tag()
  const made = []
  for (const s of ['a', 'b', 'c']) {
    const v = await savedVuln(admin, { identifier: `e2e-imp-${u}-${s}` })
    vulns.push(v.id); made.push(v)
    await api(`/vulnerabilities/${v.id}/send`, { token: admin, method: 'POST' })
  }
  await api('/blue-team/rv-groups', { token: btToken, method: 'POST', body: { vuln_ids: made.map((v) => v.id) } })
  const used = await fixingRv()
  const [a, b, c] = made
  const rvA = `RV-${u}-A`
  const file = (rows) => ({ name: 'retorno.csv', mimeType: 'text/csv', buffer: Buffer.from(rows.map((r) => r.join(';')).join('\r\n')) })
  const pick = async (rows) => {
    const [chooser] = await Promise.all([page.waitForEvent('filechooser'), page.locator('.loteHead .btn', { hasText: 'Importar' }).click()])
    await chooser.setFiles(file(rows))
  }

  await loginBlueTeam(page)
  await section(page, 'Aguardando RV')
  await page.fill('.filterbar input', `e2e-imp-${u}`)
  await page.keyboard.press('Escape')
  const head = page.locator('.loteHead')
  await expect(head.locator('.loteActions .btn').nth(1)).toHaveText('Importar')       // just after Exportar

  await pick([['ID interno', 'ID RV'], [a.internal_id, rvA], [b.internal_id, ''], [c.internal_id, used.rv_id]])
  const box = page.locator('.importResult')
  await expect(box).toContainText('1 RV(s) registrado(s); 2 vulnerabilidade(s) do lote continuam aguardando.')
  await expect(box.locator('tbody tr')).toHaveCount(2)
  await expect(box.locator('tr[data-outcome="no_rv"]')).toContainText('Sem ID do RV')
  await expect(box.locator('tr[data-outcome="rv_taken"]')).toContainText('já pertence a outra vulnerabilidade')
  await expect(head.locator('.loteName')).toHaveText('2 vulnerabilidade(s)')
  const got = (await api(`/blue-team/vulnerabilities/${a.id}`, { token: btToken })).data
  expect(got.status).toBe('fixing')
  expect(got.rv_id).toBe(rvA)

  // Fixed and sent again: everything applies, and a short note is enough.
  await box.locator('.btn', { hasText: 'Fechar' }).click()
  await pick([['ID interno', 'ID RV'], [a.internal_id, rvA], [b.internal_id, `RV-${u}-B`], [c.internal_id, `RV-${u}-C`]])
  await expect(page.locator('.flash.ok .text')).toContainText('2 RV(s) registrado(s); 0 vulnerabilidade(s)')
  await expect(head).toHaveCount(0)
  await expect(box).toHaveCount(0)
})
