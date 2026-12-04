<script setup>
// Integração Blue Team (admins, D17): the columns of the file the Blue Team exports from each lote
// for the tool that opens the RVs, and of the file that comes back with the RV IDs. Each table is
// an ordered list of columns: a header (what the tool expects), the data (from a fixed catalog) and
// the data's options. There is no default: until an admin saves one, lotes can't be exported.
// Nothing changes until Salvar; the preview and the sample file use what is on the screen.
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { getBtLayout, saveBtLayout, previewBtLayout, sampleBtLayout, ApiError } from '../api'
import { t } from '../i18n'
import { fmtDateTime } from '../dates'
import { confirmDialog } from '../dialog'
import AppShell from '../components/AppShell.vue'
import FlashMsg from '../components/FlashMsg.vue'

const loading = ref(true)
const saving = ref(false)
const error = ref('')
const notice = ref('')
const info = ref(null)          // { layout|null, export_fields, import_fields, key_fields, options, limited, version, … }
const layout = ref({ export: [], import: [] })
const savedJson = ref('')

const clone = (x) => JSON.parse(JSON.stringify(x))
// The options a data takes ({ sep: ['newline', …] }), and whether its text can be cut to a length.
const optionsOf = (c) => info.value?.options[c.field] || {}
const limited = (c) => !!info.value?.limited.includes(c.field)
const hasOptions = (c) => c.field === 'fixed' || limited(c) || Object.keys(optionsOf(c)).length > 0
// What the API keeps: `value` only on fixed-text columns, `key` only on the export's key column, and
// only the options of the column's data (a missing choice is the first one).
function plain(l) {
  return {
    export: l.export.map((c) => {
      const out = { header: c.header, field: c.field }
      if (c.field === 'fixed') out.value = c.value || ''
      if (c.key) out.key = true
      for (const [opt, choices] of Object.entries(optionsOf(c))) out[opt] = c[opt] || choices[0]
      const limit = Number(c.limit)
      if (limited(c) && c.limit !== '' && c.limit != null && limit > 0) out.limit = Math.floor(limit)
      return out
    }),
    import: l.import.map((c) => ({ header: c.header, field: c.field })),
  }
}
const dirty = computed(() => !loading.value && JSON.stringify(plain(layout.value)) !== savedJson.value)

function take(body) {
  info.value = body
  const l = body.layout || { export: [], import: [] }   // nothing saved yet: empty tables, no default
  layout.value = clone(l)
  savedJson.value = JSON.stringify(plain(l))
}

async function load() {
  loading.value = true; error.value = ''
  try { take(await getBtLayout()) }
  catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.load') }
  finally { loading.value = false }
}

// --- editing a table ------------------------------------------------------------------
function move(part, i, d) {
  const cols = layout.value[part]
  const j = i + d
  if (j < 0 || j >= cols.length) return
  ;[cols[i], cols[j]] = [cols[j], cols[i]]
}
// A new import column holds what is still missing: the key, then the RV ID, then nothing.
function add(part) {
  if (part === 'export') { layout.value.export.push({ header: '', field: 'identifier' }); return }
  const has = (f) => layout.value.import.some((c) => c.field === f)
  layout.value.import.push({ header: '', field: !has('key') ? 'key' : !has('rv_id') ? 'rv_id' : 'ignore' })
}
function remove(part, i) { layout.value[part].splice(i, 1) }

// The key: one export column identifies each vuln; the returned file brings that value back in
// its own key column, and the RV column next to it is applied to that vuln.
const keyable = (c) => info.value?.key_fields.includes(c.field)
const isKey = (part, c) => (part === 'export' ? !!c.key : c.field === 'key')
// "Definir como chave", the same in both tables. In the import, the old key column becomes Ignorar;
// the only RV column can't become the key (the RV column is always there).
const canBeKey = (part, c) => (part === 'export' ? keyable(c) : !(c.field === 'rv_id' && only('rv_id')))
function setKey(part, i) {
  if (part === 'export') { layout.value.export.forEach((c, j) => { c.key = j === i }); return }
  layout.value.import.forEach((c, j) => {
    if (j === i) c.field = 'key'
    else if (c.field === 'key') c.field = 'ignore'
  })
}
const keyIndex = computed(() => layout.value.export.findIndex((c) => c.key))
// The import's key and RV columns are always there: the last of each can't be removed.
const only = (field) => layout.value.import.filter((c) => c.field === field).length === 1
const removable = (part, c) => part === 'export' ? !c.key : !(['key', 'rv_id'].includes(c.field) && only(c.field))

async function save() {
  saving.value = true; error.value = ''; notice.value = ''
  try { take(await saveBtLayout(plain(layout.value))); notice.value = t('btLayout.saved') }
  catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.save') }
  finally { saving.value = false }
}

// --- preview: the server renders a sample row with the columns on screen -------------------------
const preview = ref(null)        // { headers, row }
const previewError = ref('')
let timer = null
watch(() => JSON.stringify(plain(layout.value)), () => {
  clearTimeout(timer)
  timer = setTimeout(async () => {
    if (loading.value) return
    if (!layout.value.export.length) { preview.value = null; previewError.value = ''; return }
    try { preview.value = await previewBtLayout(plain(layout.value)); previewError.value = '' }
    catch (e) { previewError.value = e instanceof ApiError ? e.detail : '' }
  }, 300)
})
const cell = (v) => (v === null || v === undefined ? '' : String(v))
// Columns are lettered like a spreadsheet's: A, B, … Z, AA, AB…
function letter(i) {
  let s = ''
  for (let n = i + 1; n > 0; n = Math.floor((n - 1) / 26)) s = String.fromCharCode(65 + ((n - 1) % 26)) + s
  return s
}

async function sample(format) {
  error.value = ''
  try { await sampleBtLayout(plain(layout.value), format) }
  catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.load') }
}

// Leaving with unsaved changes asks first.
onBeforeRouteLeave(async () => !dirty.value || await confirmDialog(t('common.unsavedLeave'), { danger: true, ok: t('dialog.leave') }))
const beforeUnload = (e) => { if (dirty.value) { e.preventDefault(); e.returnValue = '' } }
onMounted(() => {
  document.documentElement.removeAttribute('data-entity')
  window.addEventListener('beforeunload', beforeUnload)
  load()
})
onBeforeUnmount(() => { window.removeEventListener('beforeunload', beforeUnload); clearTimeout(timer) })
</script>

<template>
  <AppShell>
    <div class="pageTop">
      <div class="titleBlock">
        <h1>{{ t('btLayout.title') }}</h1>
        <p>{{ t('btLayout.subtitle') }}</p>
      </div>
      <div class="actions">
        <span v-if="dirty" class="unsaved">{{ t('btLayout.unsaved') }}</span>
        <button class="btn primary" :disabled="loading || saving || !dirty" @click="save">{{ t('btLayout.save') }}</button>
      </div>
    </div>

    <FlashMsg v-model="notice" />
    <FlashMsg v-model="error" kind="err" />

    <p v-if="info" class="meta">
      <template v-if="info.version">{{ t('btLayout.version', { n: info.version, when: fmtDateTime(info.updated_at), user: info.updated_by || '—' }) }}</template>
      <template v-else><span class="notSet">{{ t('btLayout.neverSaved') }}</span></template>
    </p>

    <section v-for="part in ['export', 'import']" v-show="!loading" :key="part" class="panel layoutCard" :data-part="part">
      <h2 class="secTitle">{{ t('btLayout.' + part) }}</h2>
      <p class="hint">{{ t('btLayout.' + part + 'Hint') }}</p>
      <div class="colsWrap">
      <table class="cols">
        <thead>
          <tr>
            <th class="n">#</th>
            <th class="head">{{ t('btLayout.header') }}</th>
            <th class="data">{{ t('btLayout.data') }}</th>
            <th class="opts">{{ t('btLayout.options') }}</th>
            <th class="tools"></th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="(c, i) in layout[part]" :key="i" :class="{ isKey: isKey(part, c) }">
            <td class="n mono">{{ letter(i) }}</td>
            <td class="head"><input v-model="c.header" class="headerInput" maxlength="100" :aria-label="t('btLayout.header')" /></td>
            <td class="data">
              <select v-model="c.field" :aria-label="t('btLayout.data')">
                <option v-for="f in (part === 'export' ? info.export_fields : info.import_fields)" :key="f" :value="f">
                  {{ t((part === 'export' ? 'btLayout.fields.' : 'btLayout.importFields.') + f) }}
                </option>
              </select>
            </td>
            <td class="opts">
              <div v-if="part === 'export' && hasOptions(c)" class="optCell">
                <input v-if="c.field === 'fixed'" v-model="c.value" class="valueInput" maxlength="200"
                       :placeholder="t('btLayout.value')" :aria-label="t('btLayout.value')" />
                <label v-for="(choices, opt) in optionsOf(c)" :key="opt" class="opt">
                  <span>{{ t('btLayout.opt.' + opt) }}</span>
                  <select :value="c[opt] || choices[0]" :data-opt="opt" @change="c[opt] = $event.target.value">
                    <option v-for="ch in choices" :key="ch" :value="ch">{{ t('btLayout.opt.' + opt + '_' + ch) }}</option>
                  </select>
                </label>
                <label v-if="limited(c)" class="opt">
                  <span>{{ t('btLayout.opt.limit') }}</span>
                  <input v-model="c.limit" class="limitInput" type="number" min="1" max="32000" step="1"
                         :placeholder="t('btLayout.opt.noLimit')" />
                </label>
              </div>
              <span v-else class="muted">—</span>
            </td>
            <td class="tools"><div class="toolRow">
              <button class="link" :disabled="i === 0" @click="move(part, i, -1)">{{ t('btLayout.up') }}</button>
              <button class="link" :disabled="i === layout[part].length - 1" @click="move(part, i, 1)">{{ t('btLayout.down') }}</button>
              <button v-if="isKey(part, c)" class="link keyBtn keyTag" tabindex="-1" aria-disabled="true">{{ t('btLayout.key') }}</button>
              <button v-else-if="canBeKey(part, c)" class="link keyBtn" @click="setKey(part, i)">{{ t('btLayout.setKey') }}</button>
              <button v-else class="link keyBtn keyNone" tabindex="-1" aria-hidden="true"></button>
              <button class="link danger" :disabled="!removable(part, c)" :title="removable(part, c) ? '' : t('btLayout.cantRemove')"
                      @click="remove(part, i)">{{ t('btLayout.remove') }}</button>
            </div></td>
          </tr>
        </tbody>
      </table>
      </div>
      <p v-if="!layout[part].length" class="empty">{{ t('btLayout.noColumns') }}</p>
      <button class="btn addBtn" @click="add(part)">{{ t('btLayout.addColumn') }}</button>

      <template v-if="part === 'export'">
        <div class="previewHead">
          <h3>{{ t('btLayout.preview') }}</h3>
          <div class="sampleBtns">
            <span class="muted">{{ t('btLayout.sample') }}:</span>
            <button class="btn small" @click="sample('xlsx')">Excel (.xlsx)</button>
            <button class="btn small" @click="sample('csv')">CSV (.csv)</button>
          </div>
        </div>
        <p v-if="!layout.export.length" class="muted small">{{ t('btLayout.previewEmpty') }}</p>
        <p v-else-if="previewError" class="previewError">{{ previewError }}</p>
        <div v-else-if="preview" class="previewWrap">
          <table class="previewTable">
            <thead><tr><th v-for="(h, i) in preview.headers" :key="i" :class="{ keyHead: i === keyIndex }">{{ h }}</th></tr></thead>
            <tbody>
              <tr v-for="(row, r) in preview.rows" :key="r"><td v-for="(v, i) in row" :key="i" :class="{ keyCell: i === keyIndex }" :title="cell(v)">{{ cell(v) }}</td></tr>
            </tbody>
          </table>
        </div>
      </template>
    </section>
  </AppShell>
</template>

<style scoped>
.actions { display: flex; gap: 10px; align-items: center; }
.unsaved { color: var(--st-wait-fg); font-size: 12px; }
.meta { color: var(--muted); font-size: 12px; margin: 0 0 14px; }
.layoutCard { margin-bottom: 18px; padding: 18px 20px; }
.layoutCard .secTitle { margin: 0; }
.hint { color: var(--muted); font-size: 13px; margin: 4px 0 12px; }
/* The rows fill the card: number and tools fixed, header and data a share, the options the rest. */
.colsWrap { overflow-x: auto; }
.cols { width: 100%; min-width: 980px; table-layout: fixed; }
.cols th.n, .cols td.n { width: 44px; color: var(--muted); }
.cols th.head, .cols td.head { width: 20%; }
.cols th.data, .cols td.data { width: 22%; }
.cols th.tools, .cols td.tools { width: 400px; padding-left: 12px; }
.toolRow { display: flex; justify-content: flex-end; align-items: center; gap: 2px; white-space: nowrap; }
.tools .keyBtn { flex: 0 0 150px; padding: 0; text-align: center; }
.tools .keyNone { visibility: hidden; }
.tools .keyTag { color: var(--accent); font-weight: 500; cursor: default; text-decoration: none; }
.cols tr.isKey td { background: var(--accent-soft); }
.cols tr.isKey td.n { color: var(--accent); font-weight: 500; }
.keyHead, .keyCell { background: var(--accent-soft); }
.keyHead { color: var(--accent) !important; }
.cols td { padding-top: 6px; padding-bottom: 6px; }
.cols td { vertical-align: middle; }
.headerInput, .data select { width: 100%; }
.optCell { display: flex; gap: 10px; align-items: center; }
.optCell > * { flex: 1 1 0; min-width: 0; }
.opt { display: flex; align-items: center; gap: 6px; font-size: 12px; color: var(--muted); }
.opt span { white-space: nowrap; }
.opt select, .opt input { flex: 1 1 auto; min-width: 0; width: 100%; }
.empty { color: var(--muted); font-size: 13px; margin: 8px 0 0; }
.notSet { color: var(--st-wait-fg); }
.small { font-size: 13px; }
.tools .link { padding: 0 6px; font-size: 13px; }
.tools .link:disabled { opacity: .3; cursor: default; }
.addBtn { margin-top: 10px; }
.previewHead { display: flex; justify-content: space-between; align-items: center; gap: 12px; margin: 22px 0 8px; flex-wrap: wrap; }
.previewHead h3 { font-size: 13px; font-weight: 500; margin: 0; color: var(--text-2); }
.sampleBtns { display: flex; gap: 8px; align-items: center; font-size: 12px; }
.btn.small { height: 28px; padding: 0 10px; font-size: 12px; }
.previewWrap { overflow-x: auto; border: 1px solid var(--line); border-radius: var(--radius); }
.previewTable { width: max-content; min-width: 100%; }
.previewTable th, .previewTable td { white-space: nowrap; max-width: 260px; overflow: hidden; text-overflow: ellipsis; font-size: 12px; }
.previewError { color: var(--danger); font-size: 13px; }
.mono { font-family: var(--mono); font-size: 12px; }
</style>
