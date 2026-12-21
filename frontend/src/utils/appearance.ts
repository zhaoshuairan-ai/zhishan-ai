/** 外观与字号偏好：本地持久化，启动时立即应用，避免闪烁。 */
export type Appearance = 'light' | 'dark' | 'system'

export interface UiPreferences {
  appearance: Appearance
  fontSize: number
  language: string
}

const STORAGE_KEY = 'fsai_ui_preferences'
const DEFAULT_PREFERENCES: UiPreferences = { appearance: 'light', fontSize: 14, language: 'zh-CN' }

export function loadUiPreferences(): UiPreferences {
  try {
    const raw = localStorage.getItem(STORAGE_KEY)
    if (!raw) return { ...DEFAULT_PREFERENCES }
    const parsed = JSON.parse(raw) as Partial<UiPreferences>
    const appearance = ['light', 'dark', 'system'].includes(String(parsed.appearance))
      ? (parsed.appearance as Appearance)
      : DEFAULT_PREFERENCES.appearance
    const fontSize = Number(parsed.fontSize)
    return {
      appearance,
      fontSize: Number.isFinite(fontSize) && fontSize >= 12 && fontSize <= 20 ? Math.round(fontSize) : 14,
      language: typeof parsed.language === 'string' ? parsed.language : 'zh-CN',
    }
  } catch {
    return { ...DEFAULT_PREFERENCES }
  }
}

export function saveUiPreferences(preferences: UiPreferences): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(preferences))
  } catch {
    /* 隐私模式忽略 */
  }
}

export type ResolvedAppearance = 'light' | 'dark'

export function getSystemDark(): boolean {
  if (typeof window === 'undefined') return false
  return Boolean(window.matchMedia?.('(prefers-color-scheme: dark)').matches)
}

export function resolveAppearance(
  appearance: Appearance,
  systemDark = getSystemDark()
): ResolvedAppearance {
  if (appearance === 'system') return systemDark ? 'dark' : 'light'
  return appearance
}

/** 把解析后的主题同步到 html / body / #app，并更新浏览器状态栏颜色。 */
export function applyUiPreferences(preferences: UiPreferences): void {
  if (typeof document === 'undefined') return
  const resolved = resolveAppearance(preferences.appearance)
  const isDark = resolved === 'dark'
  const root = document.documentElement
  const themeColor = isDark ? '#071a1b' : '#f2fbf7'

  root.classList.toggle('dark', isDark)
  root.dataset.theme = resolved
  root.dataset.appearance = preferences.appearance
  root.dataset.resolvedTheme = resolved
  root.style.colorScheme = isDark ? 'dark' : 'light'
  root.style.setProperty('--chat-font-size', `${preferences.fontSize}px`)
  root.style.setProperty('--app-font-size', `${preferences.fontSize}px`)
  root.lang = preferences.language || 'zh-CN'

  for (const node of [document.body, document.getElementById('app')]) {
    if (!node) continue
    node.dataset.theme = resolved
    node.dataset.appearance = preferences.appearance
    node.classList.toggle('dark', isDark)
  }

  const meta = document.querySelector<HTMLMetaElement>('meta[name="theme-color"]')
  if (meta) meta.content = themeColor
  const statusBar = document.querySelector<HTMLMetaElement>(
    'meta[name="apple-mobile-web-app-status-bar-style"]'
  )
  if (statusBar) statusBar.content = isDark ? 'black-translucent' : 'default'
}
