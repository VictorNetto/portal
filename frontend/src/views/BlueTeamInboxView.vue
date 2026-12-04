<script setup>
// One section of the Blue Team's work (D17), laid out like the Hub: the filter bar,
// pagination, and a batch menu with the actions that fit the section's vulns.
// Each section is its own page in the left rail (blueTeamSections.js).
//
// Novas: any number of vulns can be selected (every one the filter matches, across pages) and
// accepted together, as one lote. Aguardando RV lists those lotes: each is exported whole, for
// the tool that opens the RVs, and waits for the RV IDs to come back.
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  blueTeamVulns, blueTeamAcceptMany, blueTeamAcceptRisk, blueTeamSetRv, blueTeamTransition, blueTeamUndoRisk,
  blueTeamGroups, blueTeamCancelGroup, blueTeamRemoveFromGroup, blueTeamExportGroup, blueTeamImportGroup, ApiError,
} from '../api'
import { t } from '../i18n'
import { fmtDate, fmtDateTime } from '../dates'
import { confirmDialog, promptDialog } from '../dialog'
import { blueTeamFilterKeys, parseQuery } from '../filterQuery'
import AppShell from '../components/AppShell.vue'
import FlashMsg from '../components/FlashMsg.vue'
import PageButtons from '../components/PageButtons.vue'
import FilterBar from '../components/FilterBar.vue'
import { SECTIONS } from '../blueTeamSections'

const router = useRouter()
const route = useRoute()
const items = ref([])
const groups = ref([])
const loading = ref(true)
const error = ref('')
const notice = ref('')

const byKey = Object.fromEntries(SECTIONS.map((s) => [s.key, s]))
const isNew = byKey.new.test
const awaitingRv = byKey.awaitingRv.test
const riskAccepted = byKey.riskAccepted.test
// Each section offers only what its vulns allow. A retest and its outcome belong to the red
// team, and fixed is the end, so only "being fixed" has actions in Em andamento.
const SECTION_ACTIONS = {
  new: ['accept', 'acceptRisk'],
  awaitingRv: ['rv', 'acceptRisk', 'removeFromLote'],
  fixing: ['retest', 'markFixed'],
  retesting: [],
  fixed: [],
  riskAccepted: ['undoRisk'],
}
const tab = computed(() => route.meta.section || 'new')
const section = computed(() => byKey[tab.value])
const tabActions = computed(() => SECTION_ACTIONS[tab.value])
// Selecting (checkboxes, and report names that select their vulns) only where something can follow.
const selectable = computed(() => tabActions.value.length > 0)
// Aguardando RV shows lotes, not one flat list.
const isLotes = computed(() => tab.value === 'awaitingRv')
// Recebidas (Novas | Aguardando RV), Em andamento (Em correção | Em reteste) and Encerradas
// (Corrigidas | Aceitas sem correção) are pages with two tabs, like the Hub's Vulnerabilidades |
// Relatórios, each tab in its own color (style.css: bt-new blue, bt-wait amber, bt-fixing teal,
// bt-retest gold, green for fixed, bt-closed slate).
const PAGES = { received: ['new', 'awaitingRv'], inProgress: ['fixing', 'retesting'], closed: ['fixed', 'riskAccepted'] }
const pageKey = computed(() => Object.keys(PAGES).find((p) => PAGES[p].includes(tab.value)))
const pageTabs = computed(() => PAGES[pageKey.value] || [])
const ENTITY = { new: 'bt-new', awaitingRv: 'bt-wait', fixing: 'bt-fixing', retesting: 'bt-retest', riskAccepted: 'bt-closed' }
watch(tab, (k) => document.documentElement.setAttribute('data-entity', ENTITY[k] || 'vulns'), { immediate: true })

// The filter applies within the tab (the report field is matched by name, as in the Hub).
const query = ref('')
const filterBar = ref(null)
const filtering = computed(() => !!query.value.trim())
const rows = computed(() => {
  let list = items.value.filter(section.value.test)
  if (filtering.value) list = list.filter(parseQuery(query.value).predicate)
  return list
})

// --- Lotes (Aguardando RV) -------------------------------------------------------------
// Each lote with its members the filter matches; with a filter, lotes with none are hidden.
const lotes = computed(() => {
  if (!isLotes.value) return []
  const members = new Map(groups.value.map((g) => [g.id, []]))
  for (const v of rows.value) members.get(v.rv_group_id)?.push(v)
  return groups.value.map((g) => ({ g, members: members.get(g.id) })).filter((l) => l.members.length || !filtering.value)
})
const expanded = ref(new Set())
const showAll = ref(new Set())
const LOTE_PREVIEW = 100   // rows shown in an open lote before "Mostrar todas"
const isOpen = (l) => filtering.value || expanded.value.has(l.g.id)
function toggleLote(id) {
  expanded.value.has(id) ? expanded.value.delete(id) : expanded.value.add(id)
  expanded.value = new Set(expanded.value)
}
const shownMembers = (l) => (showAll.value.has(l.g.id) ? l.members : l.members.slice(0, LOTE_PREVIEW))
function revealAll(id) { showAll.value = new Set(showAll.value).add(id) }

// Pagination, as in the Hub (fixed page size): vulns, or lotes in Aguardando RV.
const pageSize = computed(() => (isLotes.value ? 20 : 50))
const page = ref(1)
const listLength = computed(() => (isLotes.value ? lotes.value.length : rows.value.length))
const pageCount = computed(() => Math.max(1, Math.ceil(listLength.value / pageSize.value)))
const slice = (list) => list.slice((page.value - 1) * pageSize.value, page.value * pageSize.value)
const pageRows = computed(() => (isLotes.value ? [] : slice(rows.value)))
const pageLotes = computed(() => slice(lotes.value))
const rangeLabel = computed(() => {
  const total = listLength.value
  const from = total ? (page.value - 1) * pageSize.value + 1 : 0
  const to = Math.min(page.value * pageSize.value, total)
  return `${from}-${to} ${t('hub.of')} ${total}`
})

// Each section starts clean; a new filter starts on page 1 with nothing selected.
const selected = ref(new Set())
watch(tab, () => { query.value = ''; notice.value = ''; error.value = '' })
// ?q= (from a notification) is taken into the filter and dropped from the URL, so the URL never
// shows a filter the box no longer has, and the same link applies it again next time. Runs
// after the section reset above when both change together.
function takeFromRoute() {
  const { q, ...rest } = route.query
  if (typeof q !== 'string') return
  query.value = q
  router.replace({ query: rest })
}
takeFromRoute()
watch(() => route.query.q, takeFromRoute)
watch([tab, query], () => { page.value = 1; selected.value = new Set() })

function setSelected(ids, on) {
  for (const id of ids) on ? selected.value.add(id) : selected.value.delete(id)
  selected.value = new Set(selected.value)
}
const allChecked = computed(() => pageRows.value.length > 0 && pageRows.value.every((v) => selected.value.has(v.id)))
const someChecked = computed(() => pageRows.value.some((v) => selected.value.has(v.id)) && !allChecked.value)
function toggleAll(e) { setSelected(pageRows.value.map((v) => v.id), e.target.checked) }
function toggleRow(id) { setSelected([id], !selected.value.has(id)) }
const selectedRows = computed(() => items.value.filter((v) => selected.value.has(v.id)))
// Beyond the page: every vuln the filter matches, however many pages they take.
const manyPages = computed(() => !isLotes.value && rows.value.length > pageRows.value.length)
const everyMatchSelected = computed(() => rows.value.length > 0 && rows.value.every((v) => selected.value.has(v.id)))
function selectAllMatching() { setSelected(rows.value.map((v) => v.id), true) }
function clearSelection() { selected.value = new Set() }

// A lote's checkbox: all its members the filter matches.
const loteState = (l) => {
  const n = l.members.filter((v) => selected.value.has(v.id)).length
  return { all: n > 0 && n === l.members.length, some: n > 0 && n < l.members.length }
}
function toggleLoteSel(l, e) { setSelected(l.members.map((v) => v.id), e.target.checked) }

// Selects every vuln of the report in this tab (all pages, within the filter);
// a second click, with all of them selected, clears them.
function pickReport(report) {
  const ids = rows.value.filter((v) => v.report?.id === report.id).map((v) => v.id)
  setSelected(ids, !ids.every((id) => selected.value.has(id)))
}

const sevClass = (s) => { const n = Number(s); return n >= 7 ? 'hi' : n >= 4 ? 'me' : 'lo' }
// Each tab is one status, so the list has no status column; it shows the date the vuln entered
// the tab, and the RV ID only where there is one.
const filterKeys = computed(() => blueTeamFilterKeys(tab.value))
const STAGE_DATE = { fixing: 'fixing_at', retesting: 'retesting_at', fixed: 'fixed_at', riskAccepted: 'risk_accepted_at' }
const stageDate = computed(() => STAGE_DATE[tab.value])
const showsRv = computed(() => ['fixing', 'retesting', 'fixed'].includes(tab.value))
const columns = computed(() => 4 + (stageDate.value ? 1 : 0) + (showsRv.value ? 1 : 0))
const open = (v) => router.push({ path: `/blue-team/vulnerabilities/${v.id}`, query: { from: tab.value } })

async function load() {
  loading.value = true; error.value = ''
  try { [items.value, groups.value] = await Promise.all([blueTeamVulns(), blueTeamGroups()]) }
  catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.load') }
  finally { loading.value = false }
}
const failure = (e, fallback = 'errors.register') => (e instanceof ApiError ? e.detail : t(fallback))

// --- Menus: the batch actions, a lote's export formats ----------------------------------
const batchOpen = ref(false)
const batchPos = ref({})
const exportFor = ref(null)   // the lote whose export menu is open
function toggleBatch(ev) {
  batchOpen.value = !batchOpen.value
  if (!batchOpen.value) return
  const rect = ev.currentTarget.getBoundingClientRect()
  batchPos.value = { top: rect.bottom + 4 + 'px', right: window.innerWidth - rect.right + 'px' }
}
function onDocClick(e) {
  if (batchOpen.value && !e.target.closest('.batchWrap')) batchOpen.value = false
  if (exportFor.value && !e.target.closest('.exportWrap')) exportFor.value = null
}
function onKeydown(e) {
  const typing = ['INPUT', 'TEXTAREA', 'SELECT'].includes(e.target.tagName)
  if (e.key === '/' && !typing) { e.preventDefault(); filterBar.value?.focusAndTrigger() }
}

// One by one, reporting successes, skips and failures (as the Hub does).
async function runBatch(list, fn, label) {
  let done = 0
  const failures = []
  for (const v of list) {
    try { await fn(v); done++ }
    catch (e) { failures.push(`${v.identifier || v.internal_id}: ${e instanceof ApiError ? e.detail : e.message}`) }
  }
  notice.value = t('hub.batchResult', { label, done, skipped: selectedRows.value.length - list.length, failed: failures.length })
  error.value = failures.slice(0, 3).join(' · ') + (failures.length > 3 ? ` (+${failures.length - 3})` : '')
  selected.value = new Set()
  await load()
}

// Accepting is one request for the whole selection: it makes one lote.
async function acceptAsLote(list) {
  try {
    const res = await blueTeamAcceptMany(list.map((v) => v.id))
    notice.value = [
      t('blue_team.acceptedMany', { count: res.accepted }),
      res.skipped ? t('blue_team.acceptedSkipped', { n: res.skipped }) : '',
    ].filter(Boolean).join(' ')
  } catch (e) { error.value = failure(e) }
  selected.value = new Set()
  await load()
}

// `fits`: which vulns the action applies to. `ask`: what to confirm or ask first; it resolves
// to the value the action needs (true for a plain confirmation), or false/null to stop.
// `invalid`: an error message key when the value typed can't be used. `all`: run once, with
// the whole list, instead of `run` for each vuln.
const ACTIONS = {
  accept: {
    label: 'blue_team.accept', fits: isNew,
    ask: (n) => confirmDialog(t('blue_team.confirmAcceptLote', { n })),
    all: acceptAsLote,
  },
  // Each vuln gets its own RV ID, so this one opens a form instead of a single question.
  rv: { label: 'rv.enter', fits: awaitingRv, form: true },
  acceptRisk: {
    label: 'blue_team.acceptRisk', fits: (v) => v.status === 'sent',
    ask: (n) => promptDialog(t('blue_team.riskPromptBatch', { n }), { ok: t('blue_team.acceptRisk') }),
    invalid: (reason) => (reason.trim().length >= 5 ? '' : 'blue_team.riskShort'),
    run: (v, reason) => blueTeamAcceptRisk(v.id, reason.trim()),
  },
  removeFromLote: {
    label: 'blue_team.removeFromLote', fits: (v) => awaitingRv(v) && !!v.rv_group_id,
    ask: (n) => confirmDialog(t('blue_team.confirmBatchRemove', { n })),
    run: (v) => blueTeamRemoveFromGroup(v.rv_group_id, v.id),
  },
  retest: {
    label: 'blue_team.requestRetest', fits: (v) => v.status === 'fixing',
    ask: (n) => confirmDialog(t('blue_team.confirmBatchRetest', { n })),
    run: (v) => blueTeamTransition(v.id, 'retesting'),
  },
  markFixed: {
    label: 'blue_team.markFixed', fits: (v) => v.status === 'fixing',
    ask: (n) => confirmDialog(t('blue_team.confirmBatchFixed', { n })),
    run: (v) => blueTeamTransition(v.id, 'fixed'),
  },
  undoRisk: {
    label: 'blue_team.undoRisk', fits: riskAccepted,
    ask: (n) => confirmDialog(t('blue_team.confirmBatchUndoRisk', { n })),
    run: (v) => blueTeamUndoRisk(v.id),
  },
}

async function runAction(key) {
  const action = ACTIONS[key]
  batchOpen.value = false
  error.value = ''; notice.value = ''
  const list = selectedRows.value.filter(action.fits)
  if (!list.length) { error.value = t('blue_team.nothingFor', { action: t(action.label) }); return }
  if (action.form) { openRvForm(list); return }
  const value = await action.ask(list.length)
  if (value === null || value === false) return
  const invalid = action.invalid?.(value)
  if (invalid) { error.value = t(invalid); return }
  if (action.all) { await action.all(list); return }
  await runBatch(list, (v) => action.run(v, value), t(action.label))
}

// --- A lote's own actions: export (whole), cancel ----------------------------------------
const loteBusy = ref(null)
async function exportLote(g, format) {
  exportFor.value = null
  error.value = ''; loteBusy.value = g.id
  try {
    await blueTeamExportGroup(g, format)
    groups.value = await blueTeamGroups()   // when and by whom it was last exported
  } catch (e) { error.value = failure(e, 'errors.load') }
  finally { loteBusy.value = null }
}
// Importar: the file that came back from the RV tool. Each row naming a waiting vuln of this lote
// with a new RV ID records it (the vuln moves to Em correção); the other rows are listed, with why.
const importInput = ref(null)
const importFor = ref(null)        // the lote the file picker was opened for
const importResult = ref(null)     // { applied, waiting, rows, skipped: rows not applied }
function pickImport(g) {
  importFor.value = g
  importInput.value.value = ''
  importInput.value.click()
}
async function importLote(e) {
  const file = e.target.files?.[0]
  const g = importFor.value
  if (!file || !g) return
  error.value = ''; notice.value = ''; importResult.value = null; loteBusy.value = g.id
  try {
    const res = await blueTeamImportGroup(g.id, file)
    const skipped = res.rows.filter((r) => r.outcome !== 'applied')
    const quiet = skipped.every((r) => r.outcome === 'no_rv' || r.outcome === 'same_rv')
    if (quiet) notice.value = t('blue_team.importDone', { n: res.applied, waiting: res.waiting })
    else importResult.value = { ...res, file: file.name, skipped }
    selected.value = new Set()
    await load()
  } catch (err) { error.value = failure(err, 'errors.save') }
  finally { loteBusy.value = null; importFor.value = null }
}

async function cancelLote(g) {
  if (!(await confirmDialog(t('blue_team.confirmLoteCancel', { count: g.vuln_count })))) return
  error.value = ''; notice.value = ''; loteBusy.value = g.id
  try {
    await blueTeamCancelGroup(g.id)
    notice.value = t('blue_team.loteCancelled', { count: g.vuln_count })
    selected.value = new Set()
    await load()
  } catch (e) { error.value = failure(e) }
  finally { loteBusy.value = null }
}

// --- Batch RV: one field per vuln --------------------------------------------------
// A blank field is left for later. Each ID may be used once (the server checks against every
// vuln; the form catches repeats within itself first). Recorded rows leave the form; rows that
// failed stay with their reason.
const rvForm = ref(null)  // { rows: [{ v, value, error }], busy }
function openRvForm(list) {
  rvForm.value = { rows: list.map((v) => ({ v, value: '', error: '' })), busy: false }
}
const rvKey = (s) => s.trim().toLowerCase()
async function submitRvForm() {
  const form = rvForm.value
  const filled = form.rows.filter((r) => r.value.trim())
  if (!filled.length) return
  const seen = new Map()
  for (const r of form.rows) r.error = ''
  for (const r of filled) {
    const k = rvKey(r.value)
    if (seen.has(k)) { r.error = seen.get(k).error = t('blue_team.rvRepeated') } else seen.set(k, r)
  }
  if (filled.some((r) => r.error)) return
  form.busy = true
  let done = 0
  for (const r of filled) {
    try { await blueTeamSetRv(r.v.id, r.value.trim()); done++; r.done = true }
    catch (e) { r.error = e instanceof ApiError ? e.detail : t('errors.register') }
  }
  form.rows = form.rows.filter((r) => !r.done)
  form.busy = false
  notice.value = t('blue_team.rvFormResult', { done })
  selected.value = new Set()
  await load()
  if (!form.rows.some((r) => r.error)) rvForm.value = null
}

onMounted(() => {
  document.addEventListener('click', onDocClick)
  window.addEventListener('keydown', onKeydown)
  load()
})
onUnmounted(() => {
  document.documentElement.removeAttribute('data-entity')
  document.removeEventListener('click', onDocClick)
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <AppShell>
    <div class="page">
      <div class="pageTop">
        <div class="titleBlock">
          <h1>{{ pageKey ? t('blue_team.groups.' + pageKey) : t('blue_team.tabs.' + tab) }}</h1>
          <p>{{ t('blue_team.hints.' + tab) }}</p>
        </div>
      </div>
      <div class="top">
        <div v-if="pageTabs.length" class="tabs" role="tablist">
          <button v-for="k in pageTabs" :key="k" class="tab" role="tab" :class="{ active: tab === k }"
                  :aria-selected="tab === k" @click="tab !== k && router.push(byKey[k].path)">
            {{ t('blue_team.tabs.' + k) }}
          </button>
        </div>
        <FilterBar ref="filterBar" v-model="query" class="filter" :keys="filterKeys" help="filter.blueTeamHelp" />
        <!-- Only while something is selected, so the filter reaches the right edge otherwise. -->
        <div v-if="selected.size" class="toolbar">
          <span class="selectionHint mono">{{ selected.size }} {{ t('hub.selected') }}</span>
          <div class="batchWrap">
            <button class="btn" @click="toggleBatch($event)">{{ t('hub.actions') }}</button>
            <div v-if="batchOpen" class="rowMenuInline" :style="batchPos">
              <button v-for="a in tabActions" :key="a" @click="runAction(a)">{{ t(ACTIONS[a].label) }}</button>
            </div>
          </div>
        </div>
      </div>

      <FlashMsg v-model="notice" />
      <FlashMsg v-model="error" kind="err" />
      <input ref="importInput" type="file" accept=".xlsx,.csv" hidden @change="importLote" />

      <!-- What an import did not apply, row by row: the file is for the user to fix and send again. -->
      <section v-if="importResult" class="panel importResult">
        <header class="irHead">
          <div>
            <strong>{{ t('blue_team.importDone', { n: importResult.applied, waiting: importResult.waiting }) }}</strong>
            <p class="muted">{{ t('blue_team.importSkipped', { n: importResult.skipped.length, file: importResult.file }) }}</p>
          </div>
          <button class="btn small" @click="importResult = null">{{ t('common.close') }}</button>
        </header>
        <table class="dtable irTable">
          <thead><tr>
            <th>{{ t('blue_team.importRow') }}</th><th>{{ t('blue_team.importKey') }}</th>
            <th>{{ t('blue_team.importRv') }}</th><th>{{ t('blue_team.importWhy') }}</th>
          </tr></thead>
          <tbody>
            <tr v-for="r in importResult.skipped" :key="r.row" :data-outcome="r.outcome">
              <td class="mono">{{ r.row }}</td>
              <td class="val" :title="r.key">{{ r.key || '—' }}</td>
              <td class="val mono" :title="r.rv_id">{{ r.rv_id || '—' }}</td>
              <td>{{ t('blue_team.outcome.' + r.outcome) }}</td>
            </tr>
          </tbody>
        </table>
      </section>

      <!-- The page is selected: offer every vuln the filter matches, across pages. -->
      <div v-if="selectable && manyPages && (allChecked || everyMatchSelected)" class="selectAll">
        <template v-if="everyMatchSelected">
          {{ t('blue_team.allMatchingSelected', { n: rows.length }) }}
          <button class="linkBtn" @click="clearSelection">{{ t('blue_team.clearSelection') }}</button>
        </template>
        <template v-else>
          {{ t('blue_team.pageAllSelected', { n: pageRows.length }) }}
          <button class="linkBtn" @click="selectAllMatching">{{ t('blue_team.selectAllMatching', { n: rows.length }) }}</button>
        </template>
      </div>

      <div class="pagination top">
        <span class="pageInfo mono">{{ t('hub.showing') }} {{ rangeLabel }}</span>
        <PageButtons :page="page" :page-count="pageCount" @go="n => page = n" />
      </div>

      <!-- Aguardando RV: one block per lote, exported whole. -->
      <section v-if="isLotes" class="lotes">
        <div v-for="l in pageLotes" :key="l.g.id" class="panel lote" :class="{ open: isOpen(l) }">
          <header class="loteHead" @click="toggleLote(l.g.id)">
            <input type="checkbox" class="check" :aria-label="t('blue_team.loteCount', { n: l.g.vuln_count })"
                   :checked="loteState(l).all" :indeterminate.prop="loteState(l).some" :disabled="!l.members.length"
                   @click.stop @change="toggleLoteSel(l, $event)" />
            <span class="caret" aria-hidden="true">{{ isOpen(l) ? '▾' : '▸' }}</span>
            <strong class="loteName">{{ t('blue_team.loteCount', { n: l.g.vuln_count }) }}</strong>
            <span class="loteMeta" :title="fmtDateTime(l.g.created_at)">{{ t('blue_team.loteAccepted', { when: fmtDate(l.g.created_at) }) }}</span>
            <div class="loteActions" @click.stop>
              <div class="exportWrap">
                <button class="btn small" :disabled="loteBusy === l.g.id" :title="t('blue_team.loteExportHint', { n: l.g.vuln_count })"
                        @click="exportFor = exportFor === l.g.id ? null : l.g.id">{{ t('blue_team.loteExport') }}</button>
                <div v-if="exportFor === l.g.id" class="exportMenu">
                  <button @click="exportLote(l.g, 'xlsx')">Excel (.xlsx)</button>
                  <button @click="exportLote(l.g, 'csv')">CSV (.csv)</button>
                </div>
              </div>
              <button class="btn small" :disabled="loteBusy === l.g.id" :title="t('blue_team.loteImportHint')"
                      @click="pickImport(l.g)">{{ t('blue_team.loteImport') }}</button>
              <button class="btn small danger" :disabled="loteBusy === l.g.id" @click="cancelLote(l.g)">{{ t('blue_team.loteCancel') }}</button>
            </div>
          </header>
          <table v-if="isOpen(l)" class="dtable loteTable">
            <tbody>
              <tr v-for="v in shownMembers(l)" :key="v.id" :class="{ selected: selected.has(v.id) }" @click="open(v)">
                <td @click.stop><input type="checkbox" class="check" :checked="selected.has(v.id)" @change="toggleRow(v.id)" /></td>
                <td class="val idcell" :title="v.identifier">{{ v.identifier || '—' }}</td>
                <td>
                  <span v-if="v.cvss_score != null" class="cvss" :class="sevClass(v.cvss_score)">{{ Number(v.cvss_score).toFixed(1) }}</span>
                  <span v-else>—</span>
                </td>
                <td class="val muted" :title="v.report?.name">{{ v.report?.name || '—' }}</td>
                <td class="dateCell" :title="fmtDateTime(v.sent_at)">{{ fmtDate(v.sent_at) }}</td>
              </tr>
              <tr v-if="l.members.length > shownMembers(l).length">
                <td colspan="5" class="more"><button class="linkBtn" @click="revealAll(l.g.id)">{{ t('blue_team.loteShowAll', { n: l.members.length }) }}</button></td>
              </tr>
            </tbody>
          </table>
        </div>
        <p v-if="!loading && !pageLotes.length" class="panel empty">{{ t('blue_team.lotesEmpty') }}</p>
      </section>

      <section v-else class="panel tablePanel">
        <table class="dtable">
          <thead>
            <tr>
              <th><input v-if="selectable" type="checkbox" class="check" :checked="allChecked" :indeterminate.prop="someChecked" @change="toggleAll" /></th>
              <th>{{ t('cols.identifier') }}</th>
              <th class="c-cvss">{{ t('cols.cvss') }}</th>
              <th class="c-report">{{ t('blue_team.report') }}</th>
              <th class="c-date">{{ t('blue_team.receivedAt') }}</th>
              <th v-if="stageDate" class="c-date">{{ t('blue_team.stageAt.' + tab) }}</th>
              <th v-if="showsRv" class="c-rv">{{ t('rv.rvId') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="v in pageRows" :key="v.id" :class="{ selected: selected.has(v.id) }" @click="open(v)">
              <td @click.stop><input v-if="selectable" type="checkbox" class="check" :checked="selected.has(v.id)" @change="toggleRow(v.id)" /></td>
              <td class="val idcell" :title="v.identifier">{{ v.identifier || '—' }}</td>
              <td>
                <span v-if="v.cvss_score != null" class="cvss" :class="sevClass(v.cvss_score)">{{ Number(v.cvss_score).toFixed(1) }}</span>
                <span v-else>—</span>
              </td>
              <td class="val muted" :title="v.report?.name">
                <a v-if="v.report && selectable" class="repLink" @click.stop="pickReport(v.report)">{{ v.report.name }}</a>
                <template v-else>{{ v.report?.name || '—' }}</template>
              </td>
              <td class="dateCell" :title="fmtDateTime(v.sent_at)">{{ fmtDate(v.sent_at) }}</td>
              <td v-if="stageDate" class="dateCell" :title="fmtDateTime(v[stageDate])">{{ fmtDate(v[stageDate]) }}</td>
              <td v-if="showsRv" class="val mono">{{ v.rv_id || '—' }}</td>
            </tr>
            <tr v-if="!loading && !pageRows.length"><td :colspan="columns" class="empty">{{ t('blue_team.empty') }}</td></tr>
          </tbody>
        </table>
      </section>
    </div>

    <div v-if="rvForm" class="modalBack" @click.self="rvForm = null" @keydown.esc="rvForm = null">
      <form class="panel modal rvModal" role="dialog" aria-modal="true" :aria-label="t('rv.enter')"
            @submit.prevent="submitRvForm">
        <h2 class="secTitle">{{ t('rv.enter') }}</h2>
        <p class="hint">{{ t('blue_team.rvFormHint') }}</p>
        <div class="rvRows">
          <label v-for="(r, i) in rvForm.rows" :key="r.v.id" class="rvRow">
            <span class="who" :title="r.v.identifier">
              <span class="mono">{{ r.v.internal_id }}</span>{{ r.v.identifier || '—' }}
            </span>
            <input v-model="r.value" :placeholder="t('rv.placeholder')" maxlength="200" :class="{ invalid: r.error }"
                   :autofocus="i === 0" />
            <small v-if="r.error" class="fieldErr">{{ r.error }}</small>
          </label>
        </div>
        <div class="modalActions">
          <button type="button" class="btn" @click="rvForm = null">{{ t('dialog.cancel') }}</button>
          <button class="btn primary" :disabled="rvForm.busy || !rvForm.rows.some((r) => r.value.trim())">
            {{ t('rv.enter') }}
          </button>
        </div>
      </form>
    </div>
  </AppShell>
</template>

<style scoped>
/* The Hub's layout: only the list scrolls. */
.page { height: 100%; display: flex; flex-direction: column; }
.page > * { flex: 0 0 auto; }
.page > .tablePanel, .page > .lotes { flex: 0 1 auto; min-height: 0; overflow: auto; }
.top { display: flex; align-items: center; gap: 16px; margin-bottom: 14px; }
.filter { flex: 1 1 auto; min-width: 0; }
/* The Hub's tabs. */
.tabs { display: flex; gap: 24px; align-items: center; flex: 0 0 auto; }
.tab { border: 0; background: transparent; color: var(--muted); padding: 10px 0 9px; font-size: 14px; border-bottom: 2px solid transparent; margin-bottom: -1px; }
.tab:hover:not(.active) { color: var(--text); }
.tab.active { color: var(--text); border-color: var(--accent); }
.toolbar { display: flex; gap: 10px; align-items: center; flex: 0 0 auto; }
.selectionHint { color: var(--muted); font-size: 12px; }
.batchWrap { position: relative; }
.pagination.top { margin: 0 0 12px; }
.selectAll {
  margin: 0 0 10px; padding: 8px 12px; border-radius: var(--radius); background: var(--accent-soft);
  font-size: 13px; color: var(--text-2); display: flex; gap: 10px; align-items: center; flex-wrap: wrap;
}
.linkBtn { border: 0; background: none; padding: 0; color: var(--accent); font: inherit; cursor: pointer; text-decoration: underline; }

thead th { position: sticky; top: 0; background: var(--panel); z-index: 1; box-shadow: inset 0 -1px 0 var(--line); }
th { border-bottom: 0; }
table { table-layout: fixed; }
th, td { white-space: nowrap; }
td { cursor: pointer; }
.val { overflow: hidden; text-overflow: ellipsis; }
.dtable th:nth-child(1), .dtable td:nth-child(1) { width: 48px; }
.dtable th.c-cvss { width: 80px; }
.dtable th.c-report { width: 26%; }
.dtable th.c-date { width: 130px; }
.dtable th.c-rv { width: 160px; }
.dateCell { color: var(--muted); font-variant-numeric: tabular-nums; }
.mono { font-family: var(--mono); font-size: 12px; }
tr.selected td { background: var(--accent-soft); }
.repLink { color: var(--report-ink); cursor: pointer; }
.repLink:hover { text-decoration: underline; }

/* Lotes */
.lotes { display: flex; flex-direction: column; gap: 10px; padding-bottom: 4px; }
.lote { padding: 0; overflow: visible; }
.loteHead {
  display: flex; align-items: center; gap: 10px; padding: 10px 14px; cursor: pointer; flex-wrap: wrap;
}
.lote.open .loteHead { border-bottom: 1px solid var(--line); }
.caret { color: var(--muted); width: 10px; font-size: 12px; }
.loteName { font-size: 14px; color: var(--text); }
.loteMeta { color: var(--muted); font-size: 13px; }
.loteActions { margin-left: auto; display: flex; gap: 8px; align-items: center; }
.exportWrap { position: relative; }
.exportMenu {
  position: absolute; right: 0; top: calc(100% + 4px); min-width: 150px; z-index: 20; display: flex; flex-direction: column;
  background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow-pop); padding: 4px;
}
.exportMenu button, .rowMenuInline button {
  width: 100%; height: 30px; border: 0; background: transparent; color: var(--text-2); text-align: left;
  border-radius: var(--radius-sm); padding: 0 10px; font-size: 13px;
}
.exportMenu button:hover, .rowMenuInline button:hover { background: var(--hover); }
.btn.small { height: 28px; padding: 0 10px; font-size: 12px; }
.importResult { margin-bottom: 14px; padding: 14px 18px; border-left: 3px solid var(--st-wait-fg); }
.irHead { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; margin-bottom: 8px; }
.irHead p { margin: 2px 0 0; font-size: 13px; }
.irTable { width: 100%; table-layout: fixed; }
.irTable th:nth-child(1) { width: 70px; }
.irTable th:nth-child(2), .irTable th:nth-child(3) { width: 24%; }
.irTable td { cursor: default; }
.loteTable { width: 100%; }
.loteTable td:nth-child(2) { width: auto; }
.loteTable td:nth-child(3) { width: 80px; }
.loteTable td:nth-child(4) { width: 26%; }
.loteTable td:nth-child(5) { width: 120px; }
.more { text-align: center; cursor: default; }
.empty { color: var(--muted); }
p.empty { padding: 16px; margin: 0; }

.rowMenuInline {
  position: fixed; min-width: 160px; border: 1px solid var(--line); display: flex; flex-direction: column;
  background: var(--panel); border-radius: var(--radius); box-shadow: var(--shadow-pop); padding: 4px; z-index: 50;
}

.rvModal { width: min(720px, 100%); }
.rvRows { display: grid; gap: 10px; max-height: 55vh; overflow: auto; padding-right: 4px; }
.rvRow { display: grid; grid-template-columns: minmax(0, 1fr) 220px; gap: 4px 12px; align-items: center; }
.rvRow .who { overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 13px; color: var(--text); }
.rvRow .who .mono { margin-right: 8px; color: var(--accent); }
.rvRow input { font-family: var(--mono); font-size: 13px; }
.rvRow input.invalid { border-color: var(--danger); }
.rvRow .fieldErr { grid-column: 2; color: var(--danger); font-size: 12px; }
</style>
