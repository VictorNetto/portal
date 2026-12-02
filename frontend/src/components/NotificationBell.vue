<script setup>
// The bell in the header: the user's to-dos. The count is what is unread and still to do; the
// list shows the pending ones, then those recently done (resolved by whoever took the action).
// What is notified, and to whom, is decided by the server (services/notifications.py); the
// sentence is built here from `kind` + `params`, in the reader's language.
// The count is fetched every minute while the user is active (never on its own: polling must
// not keep an idle session alive), when the tab regains focus and on every navigation.
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { listNotifications, markNotificationsRead, unreadNotifications } from '../api'
import { useAuthStore } from '../stores/auth'
import { fmtDateTime, parseUtc } from '../dates'
import { locale, t } from '../i18n'
import { lastActivity } from '../session'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()
const open = ref(false)
const unread = ref(0)
const items = ref([])
const loading = ref(false)
const isBlueTeam = computed(() => auth.user?.role === 'blue_team')

const POLL_MS = 60_000
const ACTIVE_MS = 10 * 60_000

async function refreshCount() {
  if (!auth.user || auth.user.must_change_password) return
  try { unread.value = (await unreadNotifications()).unread } catch { /* signed out, offline: try later */ }
}
async function load() {
  loading.value = true
  try {
    const out = await listNotifications(30)
    items.value = out.items
    unread.value = out.unread
  } catch { /* keep what is shown */ } finally { loading.value = false }
}
async function toggle() {
  open.value = !open.value
  if (open.value) await load()
}

// Where a notice leads. A pending one opens the list of that kind of work, filtered, so the
// user sees it with the rest of what waits for the same action (in the Hub, the vulnerability
// itself is opened in the details panel). A done one, or one about a single action of its
// own (a failed send, a correction to sent), opens the record.
const me = computed(() => auth.user?.username || '')
const hub = (q, open) => ({ path: '/hub', query: { entity: 'vulnerabilities', q, ...(open ? { open } : {}) } })
const RED_WORK = {                                   // the status the work waits in
  'vuln.retest_requested': 'retesting', 'vuln.to_complete': 'draft', 'vuln.to_send': 'ready',
}
function record(n) {
  if (n.entity_type === 'email') return null             // about no record: the line informs, nothing to open
  if (isBlueTeam.value) return n.entity_type === 'vulnerability' ? `/blue-team/vulnerabilities/${n.entity_id}` : '/blue-team/new'
  if (n.entity_type === 'batch') return hub(`batch:${n.params?.batch}`)
  return n.entity_type === 'vulnerability' ? `/vulnerabilities/${n.entity_id}` : `/reports/${n.entity_id}`
}
function work(n, { single = true } = {}) {
  const p = n.params || {}
  if (isBlueTeam.value) {
    if (n.kind === 'blue_team.new_vulns') {
      return n.entity_type === 'report' && p.internal_id ? { path: '/blue-team/new', query: { q: `report:${p.internal_id}` } } : '/blue-team/new'
    }
    if (n.kind === 'vuln.risk_undone') return '/blue-team/new'
    if (n.kind === 'vuln.retest_failed' || (n.kind === 'vuln.corrected' && p.to === 'fixing')) {
      return { path: '/blue-team/in-progress', query: { q: 'status:fixing' } }
    }
    return null
  }
  if (n.kind === 'batch.review') return hub(`batch:${p.batch} status:draft,ready`)
  const status = RED_WORK[n.kind] || (n.kind === 'vuln.corrected' ? p.to : null)
  // Sending is the administrators' (anyone's ready vuln), the rest is the operators' own work.
  const whose = status === 'ready' ? '' : ` operator:${me.value}`
  if (status && n.entity_type === 'vulnerability') return hub(`status:${status}${whose}`, single ? n.entity_id : null)
  return null
}
const target = (n) => (!n.resolved_at && work(n)) || record(n)

// The text is the fact only; the record's title goes below it, then the time.
const kindKey = (n) => (n.kind === 'blue_team.new_vulns' && n.entity_type === 'vulnerability' ? 'blue_team_new_vuln' : n.kind.replace('.', '_'))
const vars = (p) => ({ ...p, to: p.to ? t(`status.${p.to}`) : '' })
const titleOf = (n) => n.params?.identifier || n.params?.name || n.params?.internal_id || ''

// Notices of the same kind about single vulnerabilities are one line ("3 retestes
// solicitados"); a correction groups by where it landed. A pending group opens the list of that
// work, a done one its newest record. Batches and reports keep a line each: each has its own
// target.
const GROUPED = new Set(['vuln.to_complete', 'vuln.to_send', 'vuln.retest_requested', 'vuln.corrected',
  'blue_team.new_vulns', 'vuln.risk_undone', 'vuln.retest_failed'])
const groupKey = (n) => (n.entity_type === 'vulnerability' && GROUPED.has(n.kind) ? `${n.kind}:${n.params?.to || ''}` : null)
function grouped(list) {
  const out = []
  const byKey = new Map()
  for (const n of list) {                              // newest first: a group shows its newest time
    const k = groupKey(n)
    if (k && byKey.has(k)) { byKey.get(k).items.push(n); continue }
    const row = { key: n.id, first: n, items: [n] }
    if (k) byKey.set(k, row)
    out.push(row)
  }
  return out
}
const todo = computed(() => grouped(items.value.filter((n) => !n.resolved_at)))
const done = computed(() => grouped(items.value.filter((n) => n.resolved_at)))

function text(row) {
  const n = row.first
  if (n.kind === 'email.failed' && n.params?.count > 1) return t('notif.groups.email_failed', { n: n.params.count })
  if (row.items.length > 1) return t(`notif.groups.${kindKey(n)}`, { ...vars(n.params || {}), n: row.items.length })
  return t(`notif.kinds.${kindKey(n)}`, vars(n.params || {}))
}
// Below the fact: the title, one per line (a group shows the first two, then how many more).
function subtitles(row) {
  const names = row.items.map(titleOf).filter(Boolean)
  return names.length <= 2 ? names : [...names.slice(0, 2), t('notif.more', { n: names.length - 2 })]
}
const isUnread = (row) => row.items.some((n) => !n.read_at)

async function follow(row) {
  open.value = false
  const ids = row.items.filter((n) => !n.read_at).map((n) => n.id)
  if (ids.length) {
    const now = new Date().toISOString()
    row.items.forEach((n) => { n.read_at = n.read_at || now })
    try { unread.value = (await markNotificationsRead({ ids })).unread } catch { /* shown as read anyway */ }
  }
  const n = row.first
  const to = row.items.length > 1 && !n.resolved_at ? (work(n, { single: false }) || record(n)) : target(n)
  if (to) router.push(to)
}
async function readAll() {
  try { unread.value = (await markNotificationsRead({ all: true })).unread } catch { return }
  const now = new Date().toISOString()
  items.value.forEach((n) => { n.read_at = n.read_at || now })
}

function ago(iso) {
  const d = parseUtc(iso)
  if (!d) return ''
  const s = Math.round((Date.now() - d.getTime()) / 1000)
  if (s > 7 * 86400) return fmtDateTime(iso)
  const rtf = new Intl.RelativeTimeFormat(locale.value === 'en' ? 'en' : 'pt-BR', { numeric: 'auto' })
  if (s < 60) return rtf.format(0, 'second')
  if (s < 3600) return rtf.format(-Math.floor(s / 60), 'minute')
  if (s < 86400) return rtf.format(-Math.floor(s / 3600), 'hour')
  return rtf.format(-Math.floor(s / 86400), 'day')
}

let timer = null
const tick = () => { if (Date.now() - lastActivity() < ACTIVE_MS && !document.hidden) refreshCount() }
const onFocus = () => refreshCount()
const onDocClick = (e) => { if (open.value && !e.target.closest('.bellWrap')) open.value = false }
onMounted(() => {
  refreshCount()
  timer = setInterval(tick, POLL_MS)
  window.addEventListener('focus', onFocus)
  document.addEventListener('click', onDocClick)
})
onUnmounted(() => {
  clearInterval(timer)
  window.removeEventListener('focus', onFocus)
  document.removeEventListener('click', onDocClick)
})
watch(() => route.fullPath, refreshCount)
</script>

<template>
  <div class="bellWrap">
    <button class="bell" :class="{ open }" :title="t('notif.title')" :aria-label="t('notif.title')" @click="toggle">
      <svg viewBox="0 0 24 24" class="ico" aria-hidden="true">
        <path d="M6 16V11a6 6 0 1 1 12 0v5l1.5 2h-15zM10 20.5a2 2 0 0 0 4 0" />
      </svg>
      <span v-if="unread" class="badge">{{ unread > 99 ? '99+' : unread }}</span>
    </button>
    <div v-if="open" class="panel" role="dialog" :aria-label="t('notif.title')">
      <div class="head">
        <span class="title">{{ t('notif.title') }}</span>
        <button v-if="unread" class="link" @click="readAll">{{ t('notif.markAll') }}</button>
      </div>
      <p v-if="!todo.length" class="empty">{{ loading ? t('notif.loading') : t('notif.empty') }}</p>
      <template v-for="group in [{ key: 'pending', list: todo }, { key: 'recent', list: done }]" :key="group.key">
        <div v-if="group.list.length" class="group">{{ t('notif.' + group.key) }}</div>
        <ul v-if="group.list.length" class="list">
          <li v-for="row in group.list" :key="row.key">
            <button class="item" :class="{ unread: isUnread(row), resolved: row.first.resolved_at }"
                    :title="row.first.params?.reason || undefined" @click="follow(row)">
              <span class="dot" aria-hidden="true"></span>
              <span class="body">
                <span class="text">{{ text(row) }}</span>
                <span v-for="(s, i) in subtitles(row)" :key="i" class="sub">{{ s }}</span>
                <span class="when">
                  {{ ago(row.first.created_at) }}<template v-if="row.first.resolved_at"> · <span class="doneTag">{{ t('notif.done') }}</span></template>
                </span>
              </span>
            </button>
          </li>
        </ul>
      </template>
    </div>
  </div>
</template>

<style scoped>
.bellWrap { position: relative; margin-right: 10px; }
.bell {
  position: relative; height: 32px; width: 36px; display: grid; place-items: center;
  border: 1px solid var(--line-2); border-radius: var(--radius); background: var(--panel); color: var(--text-2);
}
.bell:hover, .bell.open { background: var(--hover); }
.ico { width: 18px; height: 18px; fill: none; stroke: currentColor; stroke-width: 1.4; stroke-linecap: round; stroke-linejoin: round; }
.badge {
  position: absolute; top: -6px; right: -6px; min-width: 17px; height: 17px; padding: 0 4px; border-radius: 9px;
  background: var(--badge); color: #fff; font-size: 10px; line-height: 17px; font-weight: 600; text-align: center;
}
.panel {
  position: absolute; right: 0; top: 38px; width: 380px; max-height: 70vh; overflow-y: auto; z-index: 60;
  background: var(--panel); border: 1px solid var(--line); border-radius: var(--radius); box-shadow: var(--shadow-pop);
}
.head {
  position: sticky; top: 0; display: flex; align-items: center; justify-content: space-between;
  padding: 10px 12px; background: var(--panel); border-bottom: 1px solid var(--line);
}
.title { font-size: 13px; font-weight: 500; color: var(--text); }
.link { border: 0; background: none; color: var(--accent); font-size: 12px; padding: 0; }
.link:hover { text-decoration: underline; }
.empty { margin: 0; padding: 18px 12px; font-size: 13px; color: var(--dim); }
.list { list-style: none; margin: 0; padding: 4px; }
.item {
  display: flex; gap: 10px; width: 100%; padding: 9px 8px; border: 0; background: none; text-align: left;
  border-radius: var(--radius-sm); color: var(--text-2);
}
.item:hover { background: var(--hover); }
.dot { flex: none; width: 7px; height: 7px; margin-top: 6px; border-radius: 50%; background: transparent; }
.item.unread .dot { background: var(--accent); }
.item.unread .text { color: var(--text); }
.body { display: grid; gap: 2px; min-width: 0; }
.text { font-size: 13px; line-height: 1.45; }
.sub { font-size: 12px; color: var(--dim); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.when { font-size: 11px; color: var(--dim); }
.group { padding: 10px 12px 2px; font-size: 11px; letter-spacing: .02em; color: var(--dim); }
.item.resolved .text { color: var(--dim); text-decoration: line-through; text-decoration-color: var(--line-2); }
.doneTag { color: var(--accent); }
</style>
