import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import {
  applyUiPreferences,
  getSystemDark,
  loadUiPreferences,
  resolveAppearance,
  saveUiPreferences,
  type Appearance,
  type UiPreferences,
} from '@/utils/appearance'

export const useUiStore = defineStore('ui', () => {
  const preferences = ref<UiPreferences>(loadUiPreferences())
  const systemDark = ref(getSystemDark())
  let mediaQuery: MediaQueryList | null = null

  const appearance = computed(() => preferences.value.appearance)
  const fontSize = computed(() => preferences.value.fontSize)
  const language = computed(() => preferences.value.language)
  // 跟随系统时必须显式依赖 systemDark，系统切换后 isDark 才会重新计算。
  const isDark = computed(() =>
    appearance.value === 'system' ? systemDark.value : appearance.value === 'dark'
  )
  const resolvedTheme = computed(() => resolveAppearance(appearance.value, systemDark.value))

  function apply() {
    applyUiPreferences(preferences.value)
    saveUiPreferences(preferences.value)
  }

  function setAppearance(value: Appearance) {
    preferences.value.appearance = value
    apply()
  }

  function setFontSize(value: number) {
    const size = Math.min(20, Math.max(12, Math.round(Number(value) || 14)))
    preferences.value.fontSize = size
    apply()
  }

  function setLanguage(value: string) {
    preferences.value.language = value
    apply()
  }

  function onSystemChange(event: MediaQueryListEvent) {
    systemDark.value = event.matches
    if (preferences.value.appearance === 'system') apply()
  }

  function init() {
    systemDark.value = getSystemDark()
    apply()
    if (typeof window !== 'undefined' && window.matchMedia) {
      mediaQuery = window.matchMedia('(prefers-color-scheme: dark)')
      mediaQuery.addEventListener('change', onSystemChange)
    }
  }

  function dispose() {
    mediaQuery?.removeEventListener('change', onSystemChange)
    mediaQuery = null
  }

  return {
    appearance,
    fontSize,
    language,
    isDark,
    resolvedTheme,
    init,
    dispose,
    setAppearance,
    setFontSize,
    setLanguage,
  }
})
