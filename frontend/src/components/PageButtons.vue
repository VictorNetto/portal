<script setup>
// Page buttons for long lists: the first, the last and two on each side of the current page,
// with "…" for the gaps (1 … 4 5 [6] 7 8 … 101), so a list with hundreds of pages stays one line.
import { computed } from 'vue'
import { t } from '../i18n'

const props = defineProps({
  page: { type: Number, required: true },
  pageCount: { type: Number, required: true },
})
const emit = defineEmits(['go'])

const buttons = computed(() => {
  const last = Math.max(1, props.pageCount)
  const want = new Set([1, last])
  for (let n = props.page - 2; n <= props.page + 2; n++) if (n >= 1 && n <= last) want.add(n)
  const out = []
  let prev = 0
  for (const n of [...want].sort((a, b) => a - b)) {
    if (n - prev > 1) out.push({ gap: true, key: `gap${n}` })
    out.push({ n, key: n })
    prev = n
  }
  return out
})
</script>

<template>
  <button class="pageBtn" :disabled="page <= 1" @click="emit('go', page - 1)">{{ t('common.prev') }}</button>
  <template v-for="b in buttons" :key="b.key">
    <span v-if="b.gap" class="pageGap">…</span>
    <button v-else class="pageBtn" :class="{ active: b.n === page }" @click="emit('go', b.n)">{{ b.n }}</button>
  </template>
  <button class="pageBtn" :disabled="page >= pageCount" @click="emit('go', page + 1)">{{ t('common.next') }}</button>
</template>
