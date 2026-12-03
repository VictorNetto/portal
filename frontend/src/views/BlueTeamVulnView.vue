<script setup>
// One vulnerability as the Blue Team sees it (D17): what the red team sent, read-only,
// plus the team's two steps: accept it, then record its RV ID.
import { ref, computed, watch, onMounted, onUnmounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  blueTeamVuln, blueTeamAttachments, blueTeamAccept, blueTeamAcceptRisk, blueTeamSetRv, blueTeamTransition, blueTeamUndoRisk,
  fetchAttachmentBlob, ApiError,
} from '../api'
import { confirmDialog, promptDialog } from '../dialog'
import { t } from '../i18n'
import { userName } from '../people'
import { fmtDateTime } from '../dates'
import AppShell from '../components/AppShell.vue'
import FlashMsg from '../components/FlashMsg.vue'
import MarkdownView from '../components/MarkdownView.vue'
import AttachmentsPanel from '../components/AttachmentsPanel.vue'
import VulnTimeline from '../components/VulnTimeline.vue'
import { SECTIONS, sectionOf } from '../blueTeamSections'

const route = useRoute()
const router = useRouter()
const vuln = ref(null)
const attachments = ref([])
const loading = ref(true)
const busy = ref(false)
const error = ref('')
const notice = ref('')
const rv = ref('')

// Opened from a tab of Recebidas or Encerradas, it keeps that tab's color (style.css).
document.documentElement.setAttribute('data-entity', { new: 'bt-new', awaitingRv: 'bt-wait', fixing: 'bt-fixing', retesting: 'bt-retest', riskAccepted: 'bt-closed' }[route.query.from] || 'vulns')
onUnmounted(() => document.documentElement.removeAttribute('data-entity'))

const STEPS = [
  { key: 'sent', label: 'timeline.received', at: 'sent_at', status: 'sent' },
  { key: 'fixing', at: 'fixing_at', status: 'fixing' },
  { key: 'retesting', at: 'retesting_at', status: 'retesting' },
  { key: 'fixed', at: 'fixed_at', status: 'fixed' },
]
const mayAccept = computed(() => vuln.value?.status === 'sent' && !vuln.value.accepted_at)
const mayRecordRv = computed(() => vuln.value?.status === 'sent' && !!vuln.value.accepted_at)
// Instead of fixing it, the team may assume the risk, with a reason (accepted or not).
const mayAcceptRisk = computed(() => vuln.value?.status === 'sent')
// Once fixed: ask the red team to retest it, or close it without a retest.
const isFixing = computed(() => vuln.value?.status === 'fixing')
// The breadcrumb leads back to the section it was opened from (or the one it is in now).
const crumbSection = computed(() => SECTIONS.find((s) => s.key === route.query.from) || (vuln.value ? sectionOf(vuln.value) : SECTIONS[0]))
const sevClass = (s) => { const n = Number(s); return n >= 7 ? 'hi' : n >= 4 ? 'me' : 'lo' }

async function load() {
  loading.value = true; error.value = ''
  try {
    vuln.value = await blueTeamVuln(route.params.id)
    try { attachments.value = await blueTeamAttachments(route.params.id) } catch { /* non-fatal */ }
  } catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.load') }
  finally { loading.value = false }
}

async function accept() {
  busy.value = true; error.value = ''; notice.value = ''
  try { vuln.value = await blueTeamAccept(vuln.value.id); notice.value = t('blue_team.acceptedOk') }
  catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.update'); await load() }
  finally { busy.value = false }
}

async function acceptRisk() {
  const reason = await promptDialog(t('blue_team.riskPrompt'), { ok: t('blue_team.acceptRisk') })
  if (reason === null) return
  error.value = ''; notice.value = ''
  if (reason.trim().length < 5) { error.value = t('blue_team.riskShort'); return }
  busy.value = true
  try { vuln.value = await blueTeamAcceptRisk(vuln.value.id, reason.trim()); notice.value = t('blue_team.riskOk') }
  catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.update'); await load() }
  finally { busy.value = false }
}

async function moveOn(to) {
  const ask = to === 'fixed' ? 'blue_team.confirmFixed' : 'blue_team.confirmRetest'
  if (!(await confirmDialog(t(ask)))) return
  busy.value = true; error.value = ''; notice.value = ''
  try {
    vuln.value = await blueTeamTransition(vuln.value.id, to)
    notice.value = t(to === 'fixed' ? 'blue_team.fixedOk' : 'blue_team.retestOk')
  } catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.update'); await load() }
  finally { busy.value = false }
}

async function undoRisk() {
  if (!(await confirmDialog(t('blue_team.confirmUndoRisk')))) return
  busy.value = true; error.value = ''; notice.value = ''
  try { vuln.value = await blueTeamUndoRisk(vuln.value.id); notice.value = t('blue_team.undoRiskOk') }
  catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.update'); await load() }
  finally { busy.value = false }
}

async function recordRv() {
  const value = rv.value.trim()
  if (!value) return
  busy.value = true; error.value = ''; notice.value = ''
  try {
    vuln.value = await blueTeamSetRv(vuln.value.id, value)
    rv.value = ''
    notice.value = t('blue_team.rvOk')
  } catch (e) { error.value = e instanceof ApiError ? e.detail : t('errors.register'); await load() }
  finally { busy.value = false }
}

async function download(a) {
  try {
    const url = URL.createObjectURL(await fetchAttachmentBlob(a.id))
    const link = document.createElement('a')
    link.href = url
    link.download = a.original_filename
    link.click()
    setTimeout(() => URL.revokeObjectURL(url), 10000)
  } catch { error.value = t('errors.load') }
}

onMounted(load)
watch(() => route.params.id, (id) => { if (id) load() })
</script>

<template>
  <AppShell>
    <div class="stickyTop">
      <nav class="crumbs">
        <a @click="router.push(crumbSection.path)">{{ t('blue_team.tabs.' + crumbSection.key) }}</a>
        <span>›</span>
        <strong>{{ vuln?.identifier || vuln?.internal_id || '…' }}</strong>
      </nav>

      <div class="pageTop">
        <div class="titleBlock">
          <h1>{{ vuln?.identifier || '…' }}</h1>
          <p v-if="vuln">
            {{ t('status.' + vuln.status) }} · {{ t('cols.internalId') }} <span class="mono">{{ vuln.internal_id }}</span>
            <template v-if="vuln.accepter"> · {{ t('blue_team.acceptedBy', { user: userName(vuln.accepter), when: fmtDateTime(vuln.accepted_at) }) }}</template>
          </p>
        </div>
        <div class="pageActions">
          <button v-if="isFixing" class="btn" :disabled="busy" @click="moveOn('fixed')">{{ t('blue_team.markFixed') }}</button>
          <button v-if="isFixing" class="btn primary" :disabled="busy" @click="moveOn('retesting')">{{ t('blue_team.requestRetest') }}</button>
          <button v-if="vuln?.status === 'risk_accepted'" class="btn" :disabled="busy" @click="undoRisk">{{ t('blue_team.undoRisk') }}</button>
          <button v-if="mayAcceptRisk" class="btn" :disabled="busy" @click="acceptRisk">{{ t('blue_team.acceptRisk') }}</button>
          <button v-if="mayAccept" class="btn primary" :disabled="busy" @click="accept">{{ t('blue_team.accept') }}</button>
        </div>
      </div>

      <FlashMsg v-model="notice" />
      <FlashMsg v-model="error" kind="err" />
    </div>

    <p v-if="loading" class="muted">{{ t('vuln.loading') }}</p>
    <template v-else-if="vuln">
      <section v-if="mayRecordRv" class="panel card">
        <h2 class="secTitle">{{ t('rv.rvId') }}</h2>
        <p class="hint">{{ t('blue_team.rvHint') }}</p>
        <form class="rvForm" @submit.prevent="recordRv">
          <input v-model="rv" :placeholder="t('rv.placeholder')" maxlength="200" />
          <button class="btn primary" :disabled="busy || !rv.trim()">{{ t('rv.enter') }}</button>
        </form>
      </section>

      <section class="panel card">
        <h2 class="secTitle">{{ t('timeline.title') }}</h2>
        <VulnTimeline :vuln="vuln" :steps="STEPS" />
        <p v-if="vuln.risk_reason" class="riskReason">
          <span class="k">{{ t('blue_team.riskBy', { user: userName(vuln.risk_accepter) || '—' }) }}</span><span>{{ vuln.risk_reason }}</span>
        </p>
      </section>

      <section class="panel card">
        <h2 class="secTitle">{{ t('vform.general') }}</h2>
        <div class="infoGrid">
          <div class="f"><label>{{ t('vform.cwe') }}</label><div class="roVal">{{ vuln.cwe || '—' }}</div></div>
          <div class="f">
            <label>{{ t('vform.cvss') }}</label>
            <div class="roVal">
              <span v-if="vuln.cvss_score != null" class="cvss" :class="sevClass(vuln.cvss_score)">{{ Number(vuln.cvss_score).toFixed(1) }}</span>
              <template v-else>—</template>
            </div>
          </div>
          <div class="f"><label>{{ t('vform.cvssVector') }}</label><div class="roVal mono">{{ vuln.cvss_vector || '—' }}</div></div>
          <div class="f"><label>{{ t('blue_team.report') }}</label><div class="roVal">{{ vuln.report?.name || '—' }}</div></div>
        </div>
      </section>

      <div class="layout">
        <div class="stack">
          <section class="panel card">
            <h2 class="secTitle">{{ t('vform.description') }}</h2>
            <MarkdownView :source="vuln.description || '—'" />
          </section>
          <section class="panel card">
            <h2 class="secTitle">{{ t('vform.finding') }}</h2>
            <MarkdownView :source="vuln.finding_detail || '—'" />
          </section>
          <section class="panel card">
            <h2 class="secTitle">{{ t('vform.mitigation') }}</h2>
            <MarkdownView :source="vuln.mitigation || '—'" />
          </section>
          <section class="panel card">
            <h2 class="secTitle">{{ t('vform.references') }}</h2>
            <ul v-if="vuln.references.length" class="refList">
              <li v-for="r in vuln.references" :key="r"><a :href="r" target="_blank" rel="noopener noreferrer">{{ r }}</a></li>
            </ul>
            <p v-else class="roVal">—</p>
          </section>
        </div>
        <div class="stack">
          <section class="panel card targetsCard">
            <h2 class="secTitle">{{ t('vform.targets') }}</h2>
            <ul v-if="vuln.targets?.length" class="targetList">
              <li v-for="x in vuln.targets" :key="x" class="mono">{{ x }}</li>
            </ul>
            <p v-else class="roVal">—</p>
          </section>
          <section class="panel card">
            <h2 class="secTitle">{{ t('attach.title') }}</h2>
            <AttachmentsPanel :attachments="attachments" disabled :copyable="false" @download="download" />
          </section>
        </div>
      </div>
    </template>
  </AppShell>
</template>

<style scoped>
.crumbs { display: flex; gap: 10px; align-items: center; color: var(--muted); font-size: 13px; margin-bottom: 14px; }
.crumbs a { cursor: pointer; }
.crumbs a:hover { color: var(--text); }
.crumbs strong { color: var(--accent); font-weight: 400; }
.pageActions { display: flex; gap: 8px; }
.msg { margin: 0 0 14px; font-size: 13px; }
.ok { color: var(--accent); }
.card { padding: 16px 18px 18px; margin-bottom: 16px; overflow: visible; }
.secTitle { margin: 0 0 12px; font-size: 14px; font-weight: 400; color: var(--text); }
.hint { margin: -6px 0 12px; color: var(--muted); font-size: 12px; }
.f { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.f label { font-size: 12px; color: var(--muted); }
.roVal { font-size: 14px; color: var(--text); line-height: 1.5; min-height: 21px; word-break: break-word; }
.roVal.mono, .mono { font-family: var(--mono); font-size: 13px; }
.roVal .cvss.hi { color: var(--danger); } .roVal .cvss.me { color: var(--st-wait-fg); } .roVal .cvss.lo { color: var(--muted); }
.infoGrid { display: grid; grid-template-columns: .8fr .6fr 1.4fr 1.2fr; gap: 16px 24px; align-items: start; }
.layout { display: grid; grid-template-columns: minmax(0, 1.45fr) minmax(340px, .9fr); gap: 16px; align-items: start; }
.stack { min-width: 0; }
.refList { margin: 0; padding-left: 18px; display: grid; gap: 4px; font-size: 13px; }
.refList a { color: var(--accent); word-break: break-all; }
.targetList { margin: 0; padding-left: 18px; display: grid; gap: 4px; font-size: 13px; word-break: break-all; }
.rvForm { display: flex; gap: 8px; max-width: 520px; }
.riskReason { margin: 14px 0 0; padding-top: 12px; border-top: 1px solid var(--line); font-size: 13px; color: var(--text-2); }
.riskReason > span:last-child { white-space: pre-wrap; }
.riskReason .k { display: block; margin-bottom: 4px; font-size: 12px; color: var(--muted); }
.rvForm input { flex: 1; font-family: var(--mono); font-size: 13px; }
@media (max-width: 1100px) { .infoGrid, .layout { grid-template-columns: 1fr; } }
</style>
