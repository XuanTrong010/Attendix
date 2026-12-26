export const THEME_STORAGE_KEY = 'attendix_theme_preference'
export const THEME_PREFERENCES = ['light', 'dark', 'system']

export const THEME_OPTIONS = [
  { value: 'light', label: 'Giao diện sáng', subtitle: 'Academic Navy' },
  { value: 'dark', label: 'Giao diện tối', subtitle: 'Obsidian' },
  { value: 'system', label: 'Theo hệ thống', subtitle: 'Tự động theo thiết bị' },
]

export function normalizeThemePreference(value) {
  return THEME_PREFERENCES.includes(value) ? value : 'light'
}

export function readStoredThemePreference(storage = typeof window !== 'undefined' ? window.localStorage : null) {
  if (!storage) return 'light'
  try {
    return normalizeThemePreference(storage.getItem(THEME_STORAGE_KEY))
  } catch {
    return 'light'
  }
}

export function writeStoredThemePreference(
  preference,
  storage = typeof window !== 'undefined' ? window.localStorage : null,
) {
  const normalized = normalizeThemePreference(preference)
  if (!storage) return normalized
  try {
    storage.setItem(THEME_STORAGE_KEY, normalized)
  } catch {
    // Ignore restricted storage environments
  }
  return normalized
}

export function getSystemPrefersDark(matchMediaFn = typeof window !== 'undefined' ? window.matchMedia?.bind(window) : null) {
  if (!matchMediaFn) return false
  try {
    return Boolean(matchMediaFn('(prefers-color-scheme: dark)').matches)
  } catch {
    return false
  }
}

export function resolveTheme(preference, systemPrefersDark = false) {
  const normalized = normalizeThemePreference(preference)
  if (normalized === 'dark') return 'obsidian'
  if (normalized === 'light') return 'academic-navy'
  return systemPrefersDark ? 'obsidian' : 'academic-navy'
}

export function applyThemeToDocument(preference, systemPrefersDark = getSystemPrefersDark()) {
  const normalized = normalizeThemePreference(preference)
  const resolved = resolveTheme(normalized, systemPrefersDark)
  if (typeof document === 'undefined') return resolved

  const isDark = resolved === 'obsidian'
  const root = document.documentElement
  root.dataset.theme = resolved
  root.dataset.themePreference = normalized
  root.style.colorScheme = isDark ? 'dark' : 'light'
  root.style.backgroundColor = isDark ? '#101114' : '#F1F5F9'

  const metaTheme = document.querySelector('meta[name="theme-color"]')
  if (metaTheme) {
    metaTheme.setAttribute('content', isDark ? '#101114' : '#142C49')
  }
  return resolved
}
