<script setup>
// A temporary message: it shows the text, a close button and a bar that empties until it goes
// away by itself (6 s for a confirmation, 15 s for an error, so there is time to read it). The
// countdown pauses while the pointer is over it. v-model is the text; '' hides it.
//   <FlashMsg v-model="notice" />            <FlashMsg v-model="error" kind="err" />
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { t } from '../i18n'

const props = defineProps({
  modelValue: { type: String, default: '' },
  kind: { type: String, default: 'ok' },           // ok | err
  timeout: { type: Number, default: 0 },           // ms; 0: by kind
})
const emit = defineEmits(['update:modelValue'])

const duration = computed(() => props.timeout || (props.kind === 'err' ? 15000 : 6000))
const run = ref(0)            // restarts the bar's animation for each new message
const paused = ref(false)
let timer = null
let startedAt = 0
let left = 0

function close() {
  clearTimeout(timer)
  timer = null
  if (props.modelValue) emit('update:modelValue', '')
}
function start(ms) {
  clearTimeout(timer)
  startedAt = Date.now()
  left = ms
  timer = setTimeout(close, ms)
}
function pause() {
  if (!timer) return
  clearTimeout(timer)
  timer = null
  left -= Date.now() - startedAt
  paused.value = true
}
function resume() {
  if (!paused.value || !props.modelValue) return
  paused.value = false
  start(Math.max(left, 800))
}

watch(() => props.modelValue, (text) => {
  paused.value = false
  if (text) { run.value++; start(duration.value) } else { clearTimeout(timer); timer = null }
}, { immediate: true })
onBeforeUnmount(() => clearTimeout(timer))
</script>

<template>
  <div v-if="modelValue" class="flash" :class="kind" :role="kind === 'err' ? 'alert' : 'status'"
       @mouseenter="pause" @mouseleave="resume">
    <span class="text">{{ modelValue }}</span>
    <button type="button" class="x" :aria-label="t('common.close')" :title="t('common.close')" @click="close">×</button>
    <span :key="run" class="bar" :class="{ paused }" :style="{ animationDuration: duration + 'ms' }" aria-hidden="true"></span>
  </div>
</template>

<style scoped>
.flash {
  position: relative; display: flex; align-items: flex-start; gap: 12px; overflow: hidden;
  margin: 0 0 14px; padding: 9px 10px 11px 14px; border: 1px solid; border-radius: var(--radius);
  font-size: 13px; line-height: 1.45;
}
.flash.ok { color: var(--accent); background: var(--accent-soft); border-color: color-mix(in srgb, var(--accent) 35%, transparent); }
.flash.err { color: var(--danger); background: var(--danger-soft); border-color: color-mix(in srgb, var(--danger) 35%, transparent); }
.text { flex: 1; min-width: 0; overflow-wrap: anywhere; }
.x {
  flex: none; width: 22px; height: 22px; margin: -2px -2px 0 0; border: 0; border-radius: var(--radius-sm);
  background: none; color: inherit; font-size: 17px; line-height: 1; opacity: .7;
}
.x:hover { opacity: 1; background: color-mix(in srgb, currentColor 12%, transparent); }
/* Time left: the bar empties from right to left, then the message goes. */
.bar {
  position: absolute; left: 0; bottom: 0; height: 2px; width: 100%; background: currentColor; opacity: .45;
  transform-origin: left; animation-name: drain; animation-timing-function: linear; animation-fill-mode: forwards;
}
.bar.paused { animation-play-state: paused; }
@keyframes drain { from { transform: scaleX(1); } to { transform: scaleX(0); } }
</style>
