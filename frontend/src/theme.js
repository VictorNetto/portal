// The portal's theme: light (the default), dark, or the operating system's. The choice is made on
// the profile page and kept in this browser, like the language. `data-theme` on <html> holds what
// is shown (light | dark); style.css swaps the colour tokens on it.
import { computed, ref } from 'vue'

export const THEMES = ['light', 'dark', 'system']
const KEY = 'theme'

function stored() {
  try {
    const v = localStorage.getItem(KEY)
    return THEMES.includes(v) ? v : 'light'
  } catch { return 'light' }
}

const media = typeof window !== 'undefined' && window.matchMedia ? window.matchMedia('(prefers-color-scheme: dark)') : null
const systemDark = ref(!!media?.matches)
media?.addEventListener?.('change', (e) => { systemDark.value = e.matches; apply() })

export const theme = ref(stored())
// What is on screen now, whatever the choice: charts read it to pick their palette.
export const isDark = computed(() => theme.value === 'dark' || (theme.value === 'system' && systemDark.value))

function apply() {
  document.documentElement.setAttribute('data-theme', isDark.value ? 'dark' : 'light')
}

export function setTheme(value) {
  if (!THEMES.includes(value)) return
  theme.value = value
  try { localStorage.setItem(KEY, value) } catch { /* private window: this session only */ }
  apply()
}

apply()
