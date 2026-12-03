<script setup>
// Report page (SPEC §6, §7). /reports/new is a small "create" card; once created
// the user lands on /reports/:id where the report is edited under the write lock
// (§3): read-only until "Editar" takes the lock, and the lock is kept alive by a
// heartbeat while the page is open.
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { useRoute, useRouter, onBeforeRouteLeave } from 'vue-router'
import {
  getReport, createReport, updateReport, deleteReport, listUsers,
  listReportTemplates, createReportTemplate,
  acquireReportLock, heartbeatReport, releaseReportLock, releaseReportLockOnExit, forceReleaseReport,
  addReportSection, updateReportSection, deleteReportSection, reorderReportSections,
  sendReport, listReportAttachments, uploadReportAttachment, deleteAttachment,
  fetchAttachmentBlob, downloadAuthed, ApiError, listVulns, linkReportVulns, unlinkReportVuln, setReportExportSections,
} from '../api'
import { attachmentPath } from '../markdown'
import { t } from '../i18n'
import { userName } from '../people'
import { reportPillClass, reportProgress, reportStatusLabel } from '../reportState'
import { confirmDialog, promptDialog } from '../dialog'
import { isDiscarding, useUnsaved } from '../session'
import { vField, vSideColumn } from '../directives'
import { fmtDateTime, fmtTime, fmtPlainDate } from '../dates'
import { useAuthStore } from '../stores/auth'
import AppShell from '../components/AppShell.vue'
import FlashMsg from '../components/FlashMsg.vue'
import MarkdownEditor from '../components/MarkdownEditor.vue'
import ExportToggle from '../components/ExportToggle.vue'
import AttachmentsPanel from '../components/AttachmentsPanel.vue'
import OperatorPicker from '../components/OperatorPicker.vue'
import TemplatePicker from '../components/TemplatePicker.vue'
import ExportMenu from '../components/ExportMenu.vue'
import MarkdownView from '../components/MarkdownView.vue'
import { canCreate, canWriteRecord, canDeleteRecord, canSend } from '../access'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

// Reports use the indigo accent. Set on mount (not in setup): the previous page's
// deferred unmount cleanup would otherwise wipe the attribute right after.
onMounted(() => document.documentElement.setAttribute('data-entity', 'reports'))
onBeforeUnmount(() => document.documentElement.removeAttribute('data-entity'))

const isNew = computed(() => route.name === 'report-new')
const id = computed(() => route.params.id)
const isAdmin = computed(() => auth.user?.role === 'admin')
// May this user change THIS report? (new reports: may they create at all)
const isWriter = computed(() => (isNew.value ? canCreate(auth.user) : canWriteRecord(auth.user, report.value)))
const mayDelete = computed(() => !!report.value && canDeleteRecord(auth.user, report.value))

const report = ref(null)
const loading = ref(!isNew.value)
const saving = ref(false)
const error = ref('')
const notice = ref('')
const allUsers = ref([])
const selectedOps = ref(new Set())
const selectedViewers = ref(new Set())
// The picker needs a name for everyone on the record, even for users that cannot list all accounts.
const namesOf = (ids) => knownUsers.value.filter((u) => ids.has(u.id)).map(userName).join(', ')
const knownUsers = computed(() => {
  const byId = new Map(allUsers.value.map((u) => [u.id, u]))
  for (const u of [...(report.value?.operators || []), ...(report.value?.viewers || [])]) if (!byId.has(u.id)) byId.set(u.id, u)
  return [...byId.values()]
})

const blankForm = () => ({
  name: '', client_name: '', start_date: '', end_date: '',
  test_type: '', demand_origin: '', environment: '', test_model: '', scope: '',
  executive_summary_md: '', introduction_md: '', internal_notes: '',
})
const form = ref(blankForm())
const sections = ref([]) // { key, id|null, title, content_markdown }
let keySeed = 0
const newKey = () => `s${++keySeed}`

// --- Lock-driven modes ------------------------------------------------------
const status = computed(() => report.value?.status)
const lock = computed(() => report.value?.lock || null)
const lockMine = computed(() => !!lock.value?.mine)
const lockOther = computed(() => !!lock.value && !lock.value.mine)
// Everything editable: a draft whose lock I hold.
const editing = computed(() => (isNew.value && isWriter.value) || (status.value === 'draft' && lockMine.value && isWriter.value))
// A sent report still takes internal notes.
const notesOnly = computed(() => status.value === 'sent' && isWriter.value)
// A send that started and did not finish: the report stays a frozen draft until retried.
const frozen = computed(() => !!report.value?.sending)
const canEditNotes = computed(() => editing.value || notesOnly.value)
const canTakeLock = computed(() => status.value === 'draft' && !frozen.value && !lock.value && isWriter.value)

// --- Load -------------------------------------------------------------------
function sync() {
  const r = report.value
  const f = blankForm()
  for (const k of Object.keys(f)) f[k] = r[k] ?? ''
  exportHidden.value = [...(r.export_hidden || [])]
  form.value = f
  selectedOps.value = new Set((r.operators || []).map((o) => o.id))
  selectedViewers.value = new Set((r.viewers || []).map((o) => o.id))
  sections.value = (r.sections || []).map((s) => ({
    key: newKey(), id: s.id, title: s.title, content_markdown: s.content_markdown || '', exported: s.exported !== false,
  }))
  snapshot.value = snapshotOf()
}

const snapshot = ref('')
const snapshotOf = () => JSON.stringify({
  f: form.value, o: [...selectedOps.value].sort(), v: [...selectedViewers.value].sort(),
  s: sections.value.map(({ exported, ...rest }) => rest),   // eslint-disable-line no-unused-vars
})
const dirty = computed(() => !!report.value && snapshot.value !== snapshotOf())

async function load() {
  try { allUsers.value = (await listUsers()).filter((u) => u.role !== 'blue_team') } catch { /* non-fatal */ }
  if (isNew.value && !isWriter.value) { router.replace('/hub?entity=reports'); return }
  if (isNew.value) {
    selectedOps.value = new Set(auth.user?.id ? [auth.user.id] : []); selectedViewers.value = new Set()
    templateId.value = null
    try { templates.value = await listReportTemplates() } catch { templates.value = [] }
    loading.value = false; return
  }
  loading.value = true; error.value = ''
  try { report.value = await getReport(id.value); sync(); await loadEvidence() }
  catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.load') }
  finally { loading.value = false }
}

// --- Creating ---------------------------------------------------------------
const created = ref({ name: '', client_name: '', start_date: '', end_date: '' })
// The end date never comes before the start: the picker offers no earlier day (min), and
// a typed earlier end, or a start moved past the end, pulls the end up to the start.
function keepEndAfterStart(dates) {
  if (dates.start_date && dates.end_date && dates.end_date < dates.start_date) dates.end_date = dates.start_date
}
const templates = ref([])
const templateId = ref(null)   // null = "Nenhum"
async function create() {
  saving.value = true; error.value = ''
  try {
    const r = await createReport({
      name: created.value.name,
      client_name: created.value.client_name || null,
      start_date: created.value.start_date || null,
      end_date: created.value.end_date || null,
      operator_ids: [...selectedOps.value],
      viewer_ids: [...selectedViewers.value],
      template_id: templateId.value,
    })
    report.value = r
    sync()  // this component instance is reused for /reports/:id, so fill the editor now
    await router.replace(`/reports/${r.id}`)
  } catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.create') }
  finally { saving.value = false }
}

// --- Saving -----------------------------------------------------------------
const nullIfBlank = (v) => (String(v ?? '').trim() === '' ? null : v)

async function save() {
  saving.value = true; error.value = ''; notice.value = ''
  try {
    let r
    if (editing.value) {
      r = await updateReport(id.value, {
        name: form.value.name,
        client_name: nullIfBlank(form.value.client_name),
        start_date: nullIfBlank(form.value.start_date),
        end_date: nullIfBlank(form.value.end_date),
        test_type: nullIfBlank(form.value.test_type),
        demand_origin: nullIfBlank(form.value.demand_origin),
        environment: nullIfBlank(form.value.environment),
        test_model: nullIfBlank(form.value.test_model),
        scope: nullIfBlank(form.value.scope),
        executive_summary_md: nullIfBlank(form.value.executive_summary_md),
        introduction_md: nullIfBlank(form.value.introduction_md),
        internal_notes: nullIfBlank(form.value.internal_notes),
        operator_ids: [...selectedOps.value],
        viewer_ids: [...selectedViewers.value],
      })
      r = await saveSections(r)
    } else {
      r = await updateReport(id.value, {
        internal_notes: nullIfBlank(form.value.internal_notes),
        viewer_ids: [...selectedViewers.value],
      })
    }
    report.value = r
    sync()
    notice.value = t('rpt.saved')
  } catch (e) {
    error.value = e instanceof ApiError ? e.detail : t('errors.save')
    if (e instanceof ApiError && e.status === 409) await reloadKeepingForm()
  } finally { saving.value = false }
}

// Reconcile the local section list with the server: delete removed ones, add new
// ones, update changed ones, then fix the order.
async function saveSections(r) {
  const keep = new Set(sections.value.filter((s) => s.id).map((s) => s.id))
  for (const s of r.sections) if (!keep.has(s.id)) r = await deleteReportSection(id.value, s.id)
  for (const s of sections.value.filter((x) => !x.id)) {
    r = await addReportSection(id.value, { title: s.title, content_markdown: nullIfBlank(s.content_markdown), exported: s.exported })
    s.id = r.sections[r.sections.length - 1].id
  }
  const byId = Object.fromEntries(r.sections.map((s) => [s.id, s]))
  for (const s of sections.value) {
    const srv = byId[s.id]
    if (srv && (srv.title !== s.title || (srv.content_markdown || '') !== s.content_markdown)) {
      r = await updateReportSection(id.value, s.id, { title: s.title, content_markdown: nullIfBlank(s.content_markdown) })
    }
  }
  const desired = sections.value.map((s) => s.id)
  if (JSON.stringify(desired) !== JSON.stringify(r.sections.map((s) => s.id))) {
    r = await reorderReportSections(id.value, desired)
  }
  return r
}

async function reloadKeepingForm() {
  try { report.value = await getReport(id.value) } catch { /* ignore */ }
}

// --- Sections UI -----------------------------------------------------------
function addSection() { sections.value.push({ key: newKey(), id: null, title: '', content_markdown: '', exported: true }) }
// Which sections go into the documents (Exportar, and the report it is sent in). Not content:
// any writer may change it in any status, and each click is saved at once (on a new, unsaved
// record it goes with the first save).
const exportHidden = ref([])
const inDoc = (key) => !exportHidden.value.includes(key)
const docError = (e) => { error.value = e instanceof ApiError ? e.detail : t('errors.save') }
async function setInDoc(key, on) {
  const before = exportHidden.value
  const rest = before.filter((k) => k !== key)
  exportHidden.value = on ? rest : [...rest, key]
  try { exportHidden.value = (await setReportExportSections(id.value, { hidden: exportHidden.value })).export_hidden }
  catch (e) { exportHidden.value = before; docError(e) }
}
async function setSectionInDoc(s, on) {
  s.exported = on
  if (!s.id) return                       // a new section: created with this choice on save
  try { await setReportExportSections(id.value, { sections: { [s.id]: on } }) }
  catch (e) { s.exported = !on; docError(e) }
}
function removeSection(i) { sections.value.splice(i, 1) }
function moveSection(i, d) {
  const j = i + d
  if (j < 0 || j >= sections.value.length) return
  const next = [...sections.value]
  ;[next[i], next[j]] = [next[j], next[i]]
  sections.value = next
}

// --- Lock -----------------------------------------------------------------
async function takeLock() {
  error.value = ''
  try { report.value = await acquireReportLock(id.value); notice.value = '' }
  catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.update'); await reloadKeepingForm() }
}
async function giveUpLock() {
  if (dirty.value && !(await confirmDialog(t('rpt.discardChanges'), { danger: true, ok: t('dialog.discard') }))) return
  try { await releaseReportLock(id.value) } catch { /* ignore */ }
  await load()
}
async function forceRelease() {
  if (!(await confirmDialog(t('rpt.confirmForce', { user: lock.value?.holder_name })))) return
  try { await forceReleaseReport(id.value); await reloadKeepingForm() }
  catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.update') }
}

// Keep the lock alive while the editor is open. A 409 means it was lost
// (expired, or an admin released it): fall back to read-only.
let beat = null
function startBeat() {
  stopBeat()
  beat = setInterval(async () => {
    if (!lockMine.value || document.hidden) return
    try { report.value = await heartbeatReport(id.value) }
    catch { await reloadKeepingForm(); error.value = t('rpt.lockLost') }
  }, 60_000)
}
function stopBeat() { if (beat) { clearInterval(beat); beat = null } }
watch(lockMine, (mine) => (mine ? startBeat() : stopBeat()), { immediate: true })

// Free the lock when leaving, unless the destination is one of this report's own
// vulnerability editors (the operator is still working on it).
const KEEP_LOCK_ROUTES = ['vuln-detail', 'report-vuln-new']
useUnsaved(() => editing.value && dirty.value)
const warnUnload = (e) => { if (editing.value && dirty.value && !isDiscarding()) { e.preventDefault(); e.returnValue = '' } }
onMounted(() => window.addEventListener('beforeunload', warnUnload))
onBeforeUnmount(() => window.removeEventListener('beforeunload', warnUnload))
onBeforeRouteLeave(async (to) => {
  if (editing.value && dirty.value && !isDiscarding() && !(await confirmDialog(t('common.unsavedLeave'), { danger: true, ok: t('dialog.leave') }))) return false
  // Moving from /reports/new to the report just created is not "leaving" it.
  const sameReport = to.name === 'report-detail' && to.params.id === report.value?.id
  if (lockMine.value && !sameReport && !KEEP_LOCK_ROUTES.includes(to.name)) {
    try { await releaseReportLock(report.value.id) } catch { /* ignore */ }
  }
})
const onPageHide = () => { if (lockMine.value) releaseReportLockOnExit(id.value) }
onMounted(() => window.addEventListener('pagehide', onPageHide))
onBeforeUnmount(() => { window.removeEventListener('pagehide', onPageHide); stopBeat() })

// --- Dispatch & export --------------------------------------------------------
const sendingNow = ref(false)
// Only an administrator sends. A saved draft is sent from its page, whether or not it is being edited, unless someone else
// is editing it (the server refuses that too); a failed send is retried the same way.
const mayDispatch = computed(() => canSend(auth.user) && !isNew.value && status.value === 'draft' && (frozen.value || !lockOther.value))
// Why Enviar is not possible yet: a report is sent with vulnerabilities, all of them ready.
const sendBlock = computed(() => {
  if (frozen.value || !report.value) return ''
  const vs = report.value.vulnerabilities || []
  if (!vs.length) return t('rpt.sendNeedsVulns')
  const drafts = vs.filter((v) => v.status === 'draft').length
  return drafts ? t('rpt.sendNeedsReady', { n: drafts }) : ''
})

async function doSend() {
  const retry = frozen.value
  if (!retry && !(await confirmDialog(t('rpt.confirmSend')))) return
  error.value = ''; notice.value = ''
  if (!retry && dirty.value) { await save(); if (error.value) return }
  sendingNow.value = true
  try {
    report.value = await sendReport(id.value)
    sync()
    notice.value = t('rpt.sentOk')
  } catch (e) {
    error.value = e instanceof ApiError ? e.detail : t('errors.send')
    await reloadKeepingForm()  // shows the new state (e.g. a failed send)
  } finally { sendingNow.value = false }
}

const exportOptions = [
  { format: 'pdf', label: 'PDF' }, { format: 'xlsx', label: 'Excel' }, { format: 'docx', label: 'Word' },
]

async function exportAs(format) {
  error.value = ''
  try { await downloadAuthed(`/reports/${id.value}/export?format=${format}`, `${report.value.internal_id || 'relatorio'}.${format}`) }
  catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.load') }
}

// --- Evidence bundle (§7): files and images usable in the narrative sections ----
const evidence = ref([])
const evUploading = ref(false)
const evError = ref('')
const ALLOWED_EXT = ['pdf', 'png', 'jpg', 'jpeg', 'gif', 'webp', 'txt', 'csv', 'zip']
const MAX_BYTES = 50 * 1024 * 1024

async function loadEvidence() {
  try { evidence.value = await listReportAttachments(id.value) } catch { /* non-fatal */ }
}
function evErrorFor(e, name) {
  if (!(e instanceof ApiError)) return t('attach.errGeneric', { name })
  if (e.status === 413) return t('attach.errSize', { name })
  if (e.status === 409) return t('rpt.lockLost')
  if (e.status === 422) return t('attach.errEmpty', { name })
  if (e.status === 415) {
    return /does not match/i.test(e.detail || '') ? t('attach.errMismatch', { name }) : t('attach.errType', { name })
  }
  return t('attach.errGeneric', { name })
}
async function uploadEvidenceOne(file, displayName) {
  const name = file.name || 'file'
  const ext = name.includes('.') ? name.split('.').pop().toLowerCase() : ''
  if (!ALLOWED_EXT.includes(ext)) { evError.value = t('attach.errType', { name }); return null }
  if (file.size > MAX_BYTES) { evError.value = t('attach.errSize', { name }); return null }
  try {
    const att = await uploadReportAttachment(id.value, file, displayName)
    evidence.value = [...evidence.value, att]
    return att
  } catch (e) { evError.value = evErrorFor(e, name); return null }
}
async function onEvidenceUpload(files) {
  evError.value = ''; evUploading.value = true
  try { for (const f of files) await uploadEvidenceOne(f, null) } finally { evUploading.value = false }
}
// Pasted / dropped / picked images in the narrative editors land in the evidence bundle.
async function uploadEditorImage(file) {
  evError.value = ''
  const base = (file.name || 'imagem').replace(/\.[^.]+$/, '')
  const name = (await promptDialog(t('md.imageName'), { value: base }))
  if (name === null) return null
  const att = await uploadEvidenceOne(file, name.trim() || base)
  return att ? { id: att.id, name: att.display_name || base } : null
}
async function removeEvidence(a) {
  if (!(await confirmDialog(t('attach.confirmRemove', { name: a.display_name || a.original_filename }), { danger: true, ok: t('dialog.delete') }))) return
  try {
    await deleteAttachment(a.id)
    evidence.value = evidence.value.filter((x) => x.id !== a.id)
  } catch (e) { evError.value = e instanceof ApiError ? e.detail : t('errors.delete') }
}
async function downloadEvidence(a) {
  try {
    const url = URL.createObjectURL(await fetchAttachmentBlob(a.id))
    const link = document.createElement('a')
    link.href = url; link.download = a.original_filename; link.click()
    setTimeout(() => URL.revokeObjectURL(url), 10000)
  } catch { evError.value = t('errors.load') }
}
async function copyEvidenceMarkdown(a) {
  const md = `![${a.display_name || a.original_filename}](${attachmentPath(a.id)})`
  try { await navigator.clipboard.writeText(md) } catch { /* clipboard unavailable */ }
}

// --- Vulnerabilities in the report --------------------------------------------
async function openVuln(v) {
  if (dirty.value && editing.value) await save()
  router.push(`/vulnerabilities/${v.id}`)
}
async function addVuln() {
  if (dirty.value) await save()
  if (error.value) return
  router.push(`/reports/${id.value}/vulnerabilities/new`)
}
// Bring existing standalone vulns (not sent yet) into the report, or take one out. Only the
// vulnerability list changes, so unsaved edits elsewhere on the page stay as they are.
const linkModal = ref({ open: false, loading: false, saving: false, error: '', items: [], picked: new Set(), q: '' })
const linkable = (v) => !v.report && ['draft', 'ready'].includes(v.status) && canWriteRecord(auth.user, v)
const linkShown = computed(() => {
  const q = linkModal.value.q.trim().toLowerCase()
  return linkModal.value.items.filter((v) => !q || `${v.identifier || ''} ${v.internal_id || ''}`.toLowerCase().includes(q))
})
async function openLink() {
  linkModal.value = { open: true, loading: true, saving: false, error: '', items: [], picked: new Set(), q: '' }
  try { linkModal.value.items = (await listVulns()).filter(linkable) }
  catch (e) { linkModal.value.error = e instanceof ApiError ? e.detail : t('errors.load') }
  finally { linkModal.value.loading = false }
}
function togglePick(v) {
  const p = new Set(linkModal.value.picked)
  if (p.has(v.id)) p.delete(v.id)
  else p.add(v.id)
  linkModal.value.picked = p
}
const takeVulns = (r) => {
  report.value = { ...report.value, vulnerabilities: r.vulnerabilities, vuln_count: r.vuln_count, max_cvss: r.max_cvss, lock: r.lock }
}
async function doLink() {
  linkModal.value.saving = true; linkModal.value.error = ''
  try {
    takeVulns(await linkReportVulns(id.value, [...linkModal.value.picked]))
    linkModal.value.open = false
  } catch (e) { linkModal.value.error = e instanceof ApiError ? e.detail : t('errors.save') }
  finally { linkModal.value.saving = false }
}
// Out of the report, a vuln keeps only its own access: offered to whoever may still edit it then.
const canUnlink = (v) => editing.value && canWriteRecord(auth.user, v)
async function unlink(v) {
  const name = v.identifier || t('rpt.unnamedVuln')
  if (!(await confirmDialog(t('rpt.confirmUnlink', { name }), { ok: t('rpt.unlink') }))) return
  try { takeVulns(await unlinkReportVuln(id.value, v.id)) }
  catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.save') }
}
const sevClass = (s) => (Number(s) >= 7 ? 'hi' : Number(s) >= 4 ? 'me' : 'lo')
const opNames = (v) => (v.operators?.length ? v.operators.map(userName).join(', ') : '—')

async function remove() {
  if (!(await confirmDialog(t('reports.confirmDelete'), { danger: true, ok: t('dialog.delete') }))) return
  try { await deleteReport(id.value); router.push('/hub?entity=reports') }
  catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.delete') }
}

onMounted(load)
watch(() => route.fullPath, () => { if (!isNew.value && report.value?.id !== id.value) load() })

// --- Save as template ------------------------------------------------------------
// What is on screen (unsaved edits included) becomes the template: summary, introduction
// and the free-form sections. Anyone who can create reports may save one. It starts private;
// sharing it is asked for on the Templates page and approved by an admin.
const canSaveTemplate = computed(() => !!report.value && canCreate(auth.user))
const tplModal = ref({ open: false, name: '', saving: false, error: '' })
const tplNameInput = ref(null)
function openTemplateModal() {
  tplModal.value = { open: true, name: report.value?.name || '', saving: false, error: '' }
  setTimeout(() => tplNameInput.value?.select(), 0)
}
async function saveTemplate() {
  const m = tplModal.value
  if (m.saving || !m.name.trim()) return
  m.saving = true; m.error = ''
  try {
    const tpl = await createReportTemplate({
      name: m.name.trim(),
      executive_summary_md: nullIfBlank(form.value.executive_summary_md),
      introduction_md: nullIfBlank(form.value.introduction_md),
      sections: sections.value
        .filter((x) => x.title.trim())
        .map((x) => ({ title: x.title.trim(), content_markdown: nullIfBlank(x.content_markdown) })),
    })
    m.open = false
    notice.value = t('tpl.saved', { name: tpl.name })
  } catch (e) { m.error = e instanceof ApiError ? e.detail : t('errors.create') }
  finally { m.saving = false }
}
</script>

<template>
  <AppShell>
    <!-- Fixed top: breadcrumb, title, actions, messages and the lock state stay in view. -->
    <div class="stickyTop">
      <nav class="crumbs">
        <a @click="router.push('/hub?entity=reports')">{{ t('hub.tabReports') }}</a>
        <span>›</span>
        <strong>{{ isNew ? t('rpt.newTitle') : (report?.name || '…') }}</strong>
      </nav>
      <template v-if="isNew">
        <div class="pageTop">
          <div class="titleBlock">
            <h1>{{ t('rpt.newTitle') }}</h1>
            <p>{{ t('rpt.newHint') }}</p>
          </div>
        </div>
      </template>
      <template v-else>
        <div class="pageTop">
          <div class="titleBlock">
            <h1>{{ report?.name || '…' }}</h1>
            <p v-if="report" class="subline">
              <span class="pill" :class="reportPillClass(report)">{{ reportStatusLabel(report) }}</span>
              <span v-if="reportProgress(report)">{{ reportProgress(report) }}</span>
              <span v-if="report.internal_id">{{ t('cols.internalId') }} <span class="mono">{{ report.internal_id }}</span></span>
              <span>{{ t('cols.updatedAt') }} {{ fmtDateTime(report.updated_at) }}</span>
            </p>
          </div>
          <div class="pageActions" v-if="report">
            <button v-if="status === 'draft' && !frozen && !lockOther && mayDelete" class="btn danger" @click="remove">{{ t('rowActions.delete') }}</button>
            <ExportMenu :options="exportOptions" @export="exportAs" />
            <button v-if="canSaveTemplate" class="btn" @click="openTemplateModal">{{ t('tpl.saveAs') }}</button>
            <button v-if="canTakeLock" class="btn primary" @click="takeLock">{{ t('rpt.edit') }}</button>
            <button v-if="lockMine && status === 'draft'" class="btn" @click="giveUpLock">{{ t('rpt.stopEditing') }}</button>
            <button v-if="editing || notesOnly" class="btn" :class="{ primary: !mayDispatch || !!sendBlock }" :disabled="saving" @click="save">
              {{ saving ? t('vuln.saving') : t('vuln.save') }}
            </button>
            <button v-if="mayDispatch" class="btn" :class="{ primary: (editing || frozen) && !sendBlock }"
                    :disabled="sendingNow || saving || !!sendBlock" :title="sendBlock || undefined" @click="doSend">
              {{ sendingNow ? t('rpt.sendingBtn') : (frozen ? t('rpt.retry') : t('actions.send')) }}
            </button>
          </div>
        </div>

        <FlashMsg v-model="notice" />
        <FlashMsg v-model="error" kind="err" />
        <!-- lock banner -->
        <template v-if="report && !loading">
          <p v-if="mayDispatch && sendBlock" class="sendBlock">{{ sendBlock }}</p>
          <p v-if="status === 'draft' && lockMine" class="banner mine">
            {{ t('rpt.youAreEditing', { time: fmtTime(lock.expires_at) }) }}
          </p>
          <p v-else-if="status === 'draft' && lockOther" class="banner other">
            {{ t('rpt.lockedBy', { user: lock.holder_name, time: fmtTime(lock.acquired_at) }) }}
            <button v-if="isAdmin" class="link" @click="forceRelease">{{ t('rpt.forceRelease') }}</button>
          </p>
          <p v-else-if="frozen" class="banner other">{{ t('rpt.sendFailed') }}<template v-if="report.send_error"> {{ report.send_error }}</template></p>
        </template>
      </template>
    </div>

    <!-- ===== Create card ===== -->
    <template v-if="isNew">
      <FlashMsg v-model="error" kind="err" />
      <section class="panel card createCard">
        <div class="f">
          <label>{{ t('rpt.name') }} *</label>
          <input v-field v-model="created.name" :placeholder="t('rpt.namePh')" maxlength="200" />
        </div>
        <div class="f">
          <label>{{ t('rpt.client') }}</label>
          <input v-field v-model="created.client_name" maxlength="200" />
        </div>
        <div class="twoCol">
          <div class="f"><label>{{ t('rpt.start') }}</label><input v-model="created.start_date" type="date" @change="keepEndAfterStart(created)" /></div>
          <div class="f"><label>{{ t('rpt.end') }}</label><input v-model="created.end_date" type="date" :min="created.start_date || undefined" @change="keepEndAfterStart(created)" /></div>
        </div>
        <div class="f">
          <label>{{ t('tpl.label') }}</label>
          <TemplatePicker v-model="templateId" :templates="templates" />
        </div>
        <div class="f">
          <label>{{ t('vform.operators') }}</label>
          <OperatorPicker v-model="selectedOps" :users="knownUsers" />
        </div>
        <div class="f">
          <label>{{ t('vform.sharedWith') }}</label>
          <OperatorPicker v-model="selectedViewers" :users="knownUsers" :show-self="false" />
        </div>
        <div class="createActions">
          <button class="btn primary" :disabled="saving || !created.name.trim()" @click="create">
            {{ t('rpt.create') }}
          </button>
        </div>
      </section>
    </template>

    <!-- ===== Editor ===== -->
    <template v-else>
      <p v-if="loading" class="muted">{{ t('vuln.loading') }}</p>

      <template v-else-if="report">
        <!-- General -->
        <section class="panel card">
          <h2 class="secTitle">{{ t('rpt.general') }}</h2>
          <div class="grid4">
            <div class="f wide2">
              <label>{{ t('rpt.name') }}{{ editing ? ' *' : '' }}</label>
              <input v-if="editing" v-field v-model="form.name" maxlength="200" />
              <div v-else class="roVal">{{ form.name || '—' }}</div>
            </div>
            <div class="f wide2">
              <label>{{ t('rpt.client') }}</label>
              <input v-if="editing" v-field v-model="form.client_name" maxlength="200" />
              <div v-else class="roVal">{{ form.client_name || '—' }}</div>
            </div>
            <div class="f"><label>{{ t('rpt.start') }}</label>
              <input v-if="editing" v-model="form.start_date" type="date" @change="keepEndAfterStart(form)" />
              <div v-else class="roVal">{{ form.start_date && fmtPlainDate(form.start_date) || '—' }}</div>
            </div>
            <div class="f"><label>{{ t('rpt.end') }}</label>
              <input v-if="editing" v-model="form.end_date" type="date" :min="form.start_date || undefined" @change="keepEndAfterStart(form)" />
              <div v-else class="roVal">{{ form.end_date && fmtPlainDate(form.end_date) || '—' }}</div>
            </div>
            <div class="f wide2">
              <label>{{ t('vform.operators') }}</label>
              <OperatorPicker v-if="editing" v-model="selectedOps" :users="knownUsers" />
              <div v-else class="roVal">{{ namesOf(selectedOps) || '—' }}</div>
            </div>
            <div v-if="editing || notesOnly || selectedViewers.size" class="f wide2">
              <label>{{ t('vform.sharedWith') }}</label>
              <OperatorPicker v-if="editing || notesOnly" v-model="selectedViewers" :users="knownUsers" :show-self="false" />
              <div v-else class="roVal">{{ namesOf(selectedViewers) || '—' }}</div>
            </div>
          </div>
        </section>

        <!-- Report data -->
        <section class="panel card" :class="{ offDoc: !inDoc('report_data') }">
          <div class="secHead">
            <h2 class="secTitle">{{ t('rpt.data') }}</h2>
            <ExportToggle :model-value="inDoc('report_data')" :editable="isWriter" @update:model-value="setInDoc('report_data', $event)" />
          </div>
          <div class="grid4">
            <div class="f"><label>{{ t('rpt.testType') }}</label>
              <input v-if="editing" v-field v-model="form.test_type" placeholder="infra, web, mobile, API" />
              <div v-else class="roVal">{{ form.test_type || '—' }}</div>
            </div>
            <div class="f"><label>{{ t('rpt.testModel') }}</label>
              <input v-if="editing" v-field v-model="form.test_model" placeholder="graybox, blackbox, whitebox" />
              <div v-else class="roVal">{{ form.test_model || '—' }}</div>
            </div>
            <div class="f"><label>{{ t('rpt.environment') }}</label>
              <input v-if="editing" v-field v-model="form.environment" placeholder="production, staging" />
              <div v-else class="roVal">{{ form.environment || '—' }}</div>
            </div>
            <div class="f"><label>{{ t('rpt.origin') }}</label>
              <input v-if="editing" v-field v-model="form.demand_origin" />
              <div v-else class="roVal">{{ form.demand_origin || '—' }}</div>
            </div>
            <div class="f full">
              <label>{{ t('rpt.scope') }}</label>
              <textarea v-if="editing" v-model="form.scope" rows="3" maxlength="5000"></textarea>
              <div v-else class="roVal pre">{{ form.scope || '—' }}</div>
            </div>
          </div>
        </section>

        <div class="layout">
          <div class="stack">
            <section class="panel card" :class="{ offDoc: !inDoc('executive_summary') }">
              <div class="secHead">
                <h2 class="secTitle">{{ t('rpt.summary') }}</h2>
                <ExportToggle :model-value="inDoc('executive_summary')" :editable="isWriter" @update:model-value="setInDoc('executive_summary', $event)" />
              </div>
              <MarkdownEditor v-if="editing" v-model="form.executive_summary_md" expandable :image-uploader="uploadEditorImage" />
              <MarkdownView v-else :source="form.executive_summary_md || '—'" />
            </section>
            <section class="panel card" :class="{ offDoc: !inDoc('introduction') }">
              <div class="secHead">
                <h2 class="secTitle">{{ t('rpt.intro') }}</h2>
                <ExportToggle :model-value="inDoc('introduction')" :editable="isWriter" @update:model-value="setInDoc('introduction', $event)" />
              </div>
              <MarkdownEditor v-if="editing" v-model="form.introduction_md" expandable :image-uploader="uploadEditorImage" />
              <MarkdownView v-else :source="form.introduction_md || '—'" />
            </section>
            <!-- Free-form sections. Read: one card each, as in the report. Edit: one card to manage them. -->
            <template v-if="!editing">
              <section v-for="s in sections" :key="s.key" class="panel card" :class="{ offDoc: !s.exported }">
                <div class="secHead">
                  <h2 class="secTitle">{{ s.title || '—' }}</h2>
                  <ExportToggle :model-value="s.exported" :editable="isWriter" @update:model-value="setSectionInDoc(s, $event)" />
                </div>
                <MarkdownView :source="s.content_markdown || '—'" />
              </section>
            </template>
            <section v-else class="panel card">
              <h2 class="secTitle">{{ t('rpt.extras') }}</h2>
              <p class="hint">{{ t('rpt.extrasHint') }}</p>
              <p v-if="!sections.length" class="muted small">{{ t('rpt.noExtras') }}</p>
              <div v-for="(s, i) in sections" :key="s.key" class="extra">
                <div class="extraHead">
                  <input v-model="s.title" :placeholder="t('rpt.sectionTitle')" maxlength="200" />
                  <div class="extraActs">
                    <ExportToggle :model-value="s.exported" editable @update:model-value="setSectionInDoc(s, $event)" />
                    <button class="link" :disabled="i === 0" @click="moveSection(i, -1)">{{ t('rpt.up') }}</button>
                    <button class="link" :disabled="i === sections.length - 1" @click="moveSection(i, 1)">{{ t('rpt.down') }}</button>
                    <button class="link danger" @click="removeSection(i)">{{ t('vform.removeRef') }}</button>
                  </div>
                </div>
                <MarkdownEditor v-model="s.content_markdown" expandable :image-uploader="uploadEditorImage" />
              </div>
              <button class="link addRef" @click="addSection">{{ t('rpt.addSection') }}</button>
            </section>
            <section class="panel card">
              <h2 class="secTitle">{{ t('vform.notes') }}</h2>
              <p class="hint">{{ t('vform.notesHint') }}</p>
              <MarkdownEditor v-if="canEditNotes" v-model="form.internal_notes" expandable />
              <MarkdownView v-else :source="form.internal_notes || '—'" />
            </section>
          </div>
          <div v-side-column class="stack side">
            <!-- Vulnerabilities -->
            <section class="panel card">
              <div class="secRow">
                <h2 class="secTitle">{{ t('rpt.vulns') }} ({{ report.vulnerabilities.length }})</h2>
                <div v-if="editing" class="secActs">
                  <button class="btn" @click="openLink">{{ t('rpt.linkVuln') }}</button>
                  <button class="btn" @click="addVuln">{{ t('rpt.addVuln') }}</button>
                </div>
              </div>
              <p v-if="!report.vulnerabilities.length" class="muted small">{{ t('rpt.noVulns') }}</p>
              <table v-else class="vt">
                <thead>
                  <tr><th>{{ t('cols.identifier') }}</th><th>{{ t('cols.status') }}</th><th>{{ t('cols.cvss') }}</th><th>{{ t('cols.operators') }}</th><th v-if="editing"></th></tr>
                </thead>
                <tbody>
                  <tr v-for="v in report.vulnerabilities" :key="v.id" @click="openVuln(v)">
                    <td class="idcell">{{ v.identifier || '—' }}</td>
                    <td><span class="pill" :class="'s-' + v.status">{{ t('status.' + v.status) }}</span></td>
                    <td><span v-if="v.cvss_score != null" class="cvss" :class="sevClass(v.cvss_score)">{{ v.cvss_score }}</span><span v-else>—</span></td>
                    <td>{{ opNames(v) }}</td>
                    <td v-if="editing" class="actCell">
                      <button v-if="canUnlink(v)" class="link" @click.stop="unlink(v)">{{ t('rpt.unlink') }}</button>
                    </td>
                  </tr>
                </tbody>
              </table>
            </section>

            <section class="panel card">
              <h2 class="secTitle">{{ t('rpt.evidence') }}</h2>
              <p v-if="editing" class="hint">{{ t('rpt.evidenceHint') }}</p>
              <AttachmentsPanel :attachments="evidence" :disabled="!editing" :uploading="evUploading" :error="evError"
                                @upload="onEvidenceUpload" @remove="removeEvidence" @dismiss-error="evError = ''"
                                @download="downloadEvidence" @copy-markdown="copyEvidenceMarkdown" />
            </section>

          </div>
        </div>
      </template>
    </template>

    <!-- Link existing vulnerabilities -->
    <div v-if="linkModal.open" class="modalBack" @click.self="linkModal.open = false" @keydown.esc="linkModal.open = false">
      <section class="panel modal linkModal" role="dialog" aria-modal="true" :aria-label="t('rpt.linkTitle')">
        <h2 class="secTitle">{{ t('rpt.linkTitle') }}</h2>
        <p class="hint">{{ t('rpt.linkHint') }}</p>
        <input v-model="linkModal.q" class="linkSearch" :placeholder="t('rpt.linkSearch')" />
        <p v-if="linkModal.loading" class="muted small">{{ t('vuln.loading') }}</p>
        <p v-else-if="!linkModal.items.length" class="muted small">{{ t('rpt.linkNone') }}</p>
        <ul v-else class="linkList">
          <li v-for="v in linkShown" :key="v.id">
            <label>
              <input type="checkbox" :checked="linkModal.picked.has(v.id)" @change="togglePick(v)" />
              <span class="idcell">{{ v.identifier || t('rpt.unnamedVuln') }}</span>
              <span class="pill" :class="'s-' + v.status">{{ t('status.' + v.status) }}</span>
              <span v-if="v.cvss_score != null" class="cvss" :class="sevClass(v.cvss_score)">{{ v.cvss_score }}</span>
            </label>
          </li>
        </ul>
        <FlashMsg v-model="linkModal.error" kind="err" />
        <div class="modalActions">
          <button class="btn" @click="linkModal.open = false">{{ t('vform.cancel') }}</button>
          <button class="btn primary" :disabled="linkModal.saving || !linkModal.picked.size" @click="doLink">
            {{ t('rpt.linkDo', { n: linkModal.picked.size }) }}
          </button>
        </div>
      </section>
    </div>

    <!-- Save as template -->
    <div v-if="tplModal.open" class="modalBack" @click.self="tplModal.open = false" @keydown.esc="tplModal.open = false">
      <section class="panel modal" role="dialog" aria-modal="true" :aria-label="t('tpl.modalTitle')">
        <h2 class="secTitle">{{ t('tpl.modalTitle') }}</h2>
        <p class="hint">{{ t('tpl.modalHint') }}</p>
        <div class="f">
          <label>{{ t('tpl.name') }}</label>
          <input ref="tplNameInput" v-model="tplModal.name" maxlength="120" @keydown.enter="saveTemplate" />
        </div>
        <FlashMsg v-model="tplModal.error" kind="err" />
        <div class="modalActions">
          <button class="btn" @click="tplModal.open = false">{{ t('vform.cancel') }}</button>
          <button class="btn primary" :disabled="tplModal.saving || !tplModal.name.trim()" @click="saveTemplate">
            {{ t('vuln.save') }}
          </button>
        </div>
      </section>
    </div>
  </AppShell>
</template>

<style scoped>
.crumbs { display: flex; gap: 10px; align-items: center; color: var(--muted); font-size: 13px; margin-bottom: 14px; }
.crumbs a { cursor: pointer; }
.crumbs a:hover { color: var(--text); }
.crumbs strong { color: var(--accent); font-weight: 400; }

.subline { display: flex; align-items: center; gap: 12px; }
.pageActions { display: flex; gap: 8px; flex-wrap: wrap; justify-content: flex-end; }
.msg { margin: 0 0 14px; font-size: 13px; }
.ok { color: var(--accent); }

.banner { margin: 0 0 16px; padding: 9px 14px; border-radius: var(--radius); font-size: 13px; }
.banner.mine { background: var(--accent-soft); color: var(--accent); }
.banner.other { background: var(--st-wait-bg); color: var(--st-wait-fg); }
.banner.free { background: var(--panel-2); color: var(--muted); border: 1px solid var(--line); }
.banner .link { margin-left: 12px; }

.card { padding: 16px 18px 18px; margin-bottom: 16px; overflow: visible; }
/* Read-only values: shown as they read in a report, not as disabled inputs. */
.roVal { font-size: 14px; color: var(--text); line-height: 1.5; min-height: 21px; word-break: break-word; }
.roVal.pre { white-space: pre-wrap; }
.layout { display: grid; grid-template-columns: minmax(0, 1.45fr) minmax(340px, .9fr); gap: 16px; align-items: start; }
.stack { min-width: 0; }
/* The right column scrolls on its own (vSideColumn); cards keep their bottom gap inside it. */
.side { overscroll-behavior: contain; scrollbar-width: thin; }
.side > .card:last-child { margin-bottom: 0; }
.secTitle { margin: 0 0 12px; font-size: 14px; font-weight: 400; color: var(--text); }
.secRow { display: flex; align-items: center; justify-content: space-between; margin-bottom: 4px; }
.hint { margin: -6px 0 12px; color: var(--muted); font-size: 12px; }
.small { font-size: 13px; }

.f { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.f label { font-size: 12px; color: var(--muted); }
.f input, .f textarea { width: 100%; }
.grid4 { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 16px 24px; align-items: start; }
.wide2 { grid-column: span 2; }
.full { grid-column: 1 / -1; }
.twoCol { display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }

.createCard { max-width: 640px; display: grid; gap: 16px; }
.createActions { display: flex; gap: 8px; justify-content: flex-end; }


.extra { margin-bottom: 18px; }
.extraHead { display: flex; gap: 12px; align-items: center; margin-bottom: 8px; }
.extraHead input { flex: 1; }
.extraActs { display: flex; flex: 0 0 auto; }
.extraActs .link { margin-left: 14px; }
.extraActs { align-items: center; }
.extraActs .link:disabled { opacity: .35; cursor: default; text-decoration: none; }
.addRef { margin: 4px 0 0; }

.vt td { cursor: pointer; }
.secActs { display: flex; gap: 8px; margin-left: auto; }
.secRow:has(.secActs) { flex-wrap: wrap; gap: 8px; }
.secRow .secTitle { white-space: nowrap; }
.actCell { text-align: right; white-space: nowrap; padding-left: 4px; }
.actCell .link { font-size: 12px; }
.linkModal { width: min(620px, 100%); }
.linkSearch { width: 100%; }
.linkList { list-style: none; margin: 0; padding: 0; max-height: 50vh; overflow: auto; border: 1px solid var(--line); border-radius: var(--radius); }
.linkList li + li { border-top: 1px solid var(--line); }
.linkList label { display: flex; align-items: center; gap: 10px; padding: 8px 12px; cursor: pointer; font-size: 13px; }
.linkList label:hover { background: var(--hover); }
.linkList .idcell { flex: 1; min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-family: var(--mono); }
.vt .idcell { font-family: var(--mono); }

@media (max-width: 1100px) { .grid4 { grid-template-columns: 1fr 1fr; } .layout { grid-template-columns: 1fr; } }
.sendBlock { margin: -8px 0 12px; font-size: 13px; color: var(--muted); }
</style>
