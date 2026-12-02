import { expect, test } from '@playwright/test'
import { adminToken, api, createUser, fixingVuln, login, newReport, reportVuln, savedVuln } from '../support/api.js'
import { loginUI } from '../support/ui.js'

// The header bell: the user's to-dos. A pending notice opens the list of that kind of work,
// filtered; a done one opens its record. It is marked done by itself once someone acts.
test('a retest to do: the bell counts it, opens the retests waiting, and marks it done', async ({ page }) => {
  const admin = await adminToken()
  const author = await createUser(admin, 'write_all')
  const colleague = await createUser(admin, 'write_all')
  const team = await createUser(admin, 'blue_team')
  const authorTok = await login(author.username, author.password)
  const teamTok = await login(team.username, team.password)

  const v = await fixingVuln(authorTok, { operator_ids: [author.id, colleague.id] })
  await api(`/blue-team/vulnerabilities/${v.id}/transition`, { token: teamTok, body: { to: 'retesting' } })

  await loginUI(page, colleague.username, colleague.password)
  const badge = page.locator('.bell .badge')
  await expect(badge).toHaveText('1')
  await page.click('.bell')
  const item = page.locator('.bellWrap .item').first()
  await expect(item.locator('.text')).toHaveText('Reteste solicitado')                 // the fact,
  await expect(item.locator('.sub')).toHaveText([v.identifier])                         // the title, the time
  await expect(item).not.toContainText(author.username)                               // no names
  await item.click()
  const filter = page.locator('.filterbar input')
  const wanted = `status:retesting operator:${colleague.username}`
  await expect(filter).toHaveValue(wanted)
  await expect(page).toHaveURL(/\/hub\?entity=vulnerabilities$/)                // the filter is in the box, not the URL
  await expect(page.locator('.details .detailsId')).toHaveText(v.identifier)       // the vuln itself, opened
  await expect(page.locator('.vtable tbody tr.preview')).toHaveCount(1)
  await expect(badge).toHaveCount(0)

  // Cleared by hand, then the same notice again: it fills the filter again.
  await page.locator('.filterbar .adorn.clear').click()
  await expect(filter).toHaveValue('')
  await page.click('.bell')
  await page.locator('.bellWrap .item').first().click()
  await expect(filter).toHaveValue(wanted)
  await expect(page).toHaveURL(/\/hub\?entity=vulnerabilities$/)

  await api(`/vulnerabilities/${v.id}/transition`, { token: authorTok, body: { to: 'fixed' } })   // someone retests
  await page.click('.bell')
  await expect(page.locator('.bellWrap .empty')).toHaveText('Nada a fazer por enquanto.')
  await expect(page.locator('.bellWrap .item.resolved')).toContainText('Feito')
  await page.locator('.bellWrap .item.resolved').first().click()                  // done: the record
  await expect(page).toHaveURL(new RegExp(`/vulnerabilities/${v.id}$`))
})

test('notices of the same kind are one line that opens the list of that work', async ({ page }) => {
  const admin = await adminToken()
  const author = await createUser(admin, 'write_all')
  const colleague = await createUser(admin, 'write_all')
  const authorTok = await login(author.username, author.password)
  const blue_team = await createUser(admin, 'blue_team')
  const blueTeamTok = await login(blue_team.username, blue_team.password)
  const vs = []
  for (let i = 0; i < 3; i++) {
    const v = await fixingVuln(authorTok, { operator_ids: [author.id, colleague.id] })
    await api(`/blue-team/vulnerabilities/${v.id}/transition`, { token: blueTeamTok, body: { to: 'retesting' } })
    vs.push(v)
  }
  await loginUI(page, colleague.username, colleague.password)
  await expect(page.locator('.bell .badge')).toHaveText('3')
  await page.click('.bell')
  const rows = page.locator('.bellWrap .item')
  await expect(rows).toHaveCount(1)
  await expect(rows.first().locator('.text')).toHaveText('3 retestes solicitados')
  await expect(rows.first().locator('.sub')).toHaveCount(3)                          // two titles, then how many more
  await expect(rows.first().locator('.sub').last()).toHaveText('+1')
  await rows.first().click()
  await expect(page.locator('.filterbar input')).toHaveValue(`status:retesting operator:${colleague.username}`)
  await expect(page.locator('.details.open')).toHaveCount(0)                         // a list, no single record
  await expect(page.locator('.bell .badge')).toHaveCount(0)                          // all three read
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

test("the Blue Team's to-do opens its queue, filtered by the report", async ({ page }) => {
  const admin = await adminToken()
  const author = await createUser(admin, 'write_all')
  const team = await createUser(admin, 'blue_team')
  const tok = await login(author.username, author.password)
  const rep = await newReport(tok)
  const a = await reportVuln(tok, rep.id, { finding_detail: 'f' })
  const b = await reportVuln(tok, rep.id, { finding_detail: 'f' })
  await api(`/reports/${rep.id}/lock`, { token: tok, method: 'DELETE' })        // the author stops editing
  await api(`/reports/${rep.id}/send`, { token: admin, method: 'POST' })          // only admins send
  const other = await savedVuln(tok)                                    // new too, but not of this report
  await api(`/vulnerabilities/${other.id}/send`, { token: admin, method: 'POST' })
  const sent = (await api(`/reports/${rep.id}`, { token: tok })).data

  await page.goto('/login')
  await page.fill('input[autocomplete=username]', team.username)
  await page.fill('input[type=password]', team.password)
  await page.click('button')
  await page.click('.bell')
  await page.locator('.bellWrap .item', { hasText: rep.name }).click()
  await expect(page.locator('.filterbar input')).toHaveValue(`report:${sent.internal_id}`)
  await expect(page).toHaveURL(/\/blue-team\/new$/)
  await expect(page.locator('tbody tr', { hasText: a.identifier })).toHaveCount(1)
  await expect(page.locator('tbody tr', { hasText: b.identifier })).toHaveCount(1)
  await expect(page.locator('tbody tr', { hasText: other.identifier })).toHaveCount(0)
})
