<script setup>
// Lifecycle timeline of a vulnerability: when it was created, sent, put in fixing
// (with its RV id) and fixed. Steps not yet reached stay dimmed. "Pronta" and "Em
// reteste" are not steps of their own: a record in one of them shows the last step
// it reached as the current one. The steps spread over the whole width.
// Works with both the list row (Hub panel) and the full record (detail page).
import { computed } from 'vue'
import { t } from '../i18n'
import { fmtDate, fmtDateTime } from '../dates'

const props = defineProps({
  vuln: { type: Object, required: true },
  // Tighter layout without the RV sub-line and "last updated" footer, for
  // places that already show those elsewhere (the Hub details panel).
  compact: { type: Boolean, default: false },
  // Another record's steps (a report's), each with a `label` key for its text.
  steps: { type: Array, default: null },
})

// `status` is the vuln status that makes this step the "current" one.
const STEPS = [
  { key: 'created', at: 'created_at', status: 'draft' },
  { key: 'sent', at: 'sent_at', status: 'sent' },
  { key: 'fixing', at: 'fixing_at', status: 'fixing' },
  { key: 'fixed', at: 'fixed_at', status: 'fixed' },
]

// D17: a vuln whose risk was assumed ends there instead of going through the fix.
const RISK_STEP = { key: 'riskAccepted', at: 'risk_accepted_at', status: 'risk_accepted' }
const steps = computed(() => {
  const all = props.steps || STEPS
  if (props.vuln.status !== 'risk_accepted' && !props.vuln.risk_accepted_at) return all
  const upTo = all.slice(0, all.findIndex((s) => s.key === 'fixing'))
  return [...upTo, RISK_STEP]
})

const rows = computed(() => {
  const list = steps.value.map((s) => {
    const at = props.vuln[s.at] || null
    const current = props.vuln.status === s.status
    return { ...s, value: at, current, reached: current || !!at }
  })
  // A status with no step of its own (ready, retesting): the last step reached is current.
  if (!list.some((r) => r.current)) {
    const last = list.map((r) => r.reached).lastIndexOf(true)
    if (last >= 0) list[last].current = true
  }
  return list
})

// A connector is "done" when the step after it has been reached.
const lineDone = (i) => rows.value[i + 1]?.reached
</script>

<template>
  <div class="timeline" :class="{ compact }">
    <ol class="steps">
      <li v-for="(s, i) in rows" :key="s.key" class="step"
          :class="{ reached: s.reached, current: s.current }">
        <div class="track">
          <span class="dot"></span>
          <span v-if="i < rows.length - 1" class="line" :class="{ done: lineDone(i) }"></span>
        </div>
        <div class="label">{{ t(s.label || 'timeline.' + s.key) }}</div>
        <div v-if="s.value" class="when" :title="fmtDateTime(s.value)">
          {{ fmtDate(s.value) }}
        </div>
        <div v-else class="when none">—</div>
        <div v-if="!compact && s.key === 'fixing' && vuln.rv_id" class="rv mono">{{ vuln.rv_id }}</div>
      </li>
    </ol>
    <div v-if="!compact && vuln.updated_at" class="updated">
      {{ t('timeline.updated') }} {{ fmtDateTime(vuln.updated_at) }}
    </div>
  </div>
</template>

<style scoped>
.steps { list-style: none; margin: 0; padding: 0; display: flex; }
.step { flex: 1 1 0; min-width: 0; }
.step .label, .step .when, .step .rv { padding-right: 8px; }
/* The last step is as wide as its dot, at the right edge: every line then runs from
   one dot to the next with the same gap, across the whole width. Its texts overflow
   to the left, right-aligned under the dot. */
.step:last-child { flex: 0 0 10px; display: flex; flex-direction: column; align-items: flex-end; }
.step:last-child > * { white-space: nowrap; padding-right: 0; }
.step:last-child .track { align-self: stretch; }

.track { display: flex; align-items: center; height: 12px; margin-bottom: 8px; }
.dot { flex: 0 0 auto; width: 10px; height: 10px; border-radius: 50%; border: 1px solid var(--line-2); background: var(--panel); }
.line { flex: 1 1 auto; height: 1px; margin: 0 6px; background: var(--line-2); }
.line.done { background: var(--accent); }
.step.reached .dot { background: var(--accent); border-color: var(--accent); }

.label { font-size: 12px; color: var(--dim); }
.step.reached .label { color: var(--muted); }
.step.current .label { color: var(--text); }
.when { margin-top: 2px; font-size: 12px; color: var(--text-2); font-variant-numeric: tabular-nums; }
.when.none { color: var(--dim); }
.rv { margin-top: 3px; font-size: 12px; color: var(--accent); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.updated { margin-top: 10px; font-size: 12px; color: var(--dim); }

.compact .track { margin-bottom: 4px; }
.compact .when { margin-top: 0; }

@media (max-width: 900px) {
  .steps { flex-direction: column; gap: 10px; }
  .track { display: none; }
  .step, .step:last-child { flex: none; display: block; padding: 0 0 0 12px; border-left: 1px solid var(--line-2); }
  .step.reached { border-left-color: var(--accent); }
}
</style>
