export const HAPTIC_STORAGE_KEY = 'campuscheck:attendance-haptics'
export const DEFAULT_HAPTIC_SETTINGS = Object.freeze({ enabled: true })
export const SUCCESS_HAPTIC_DURATION_MS = 30

export function isHapticSupported(nav = typeof navigator !== 'undefined' ? navigator : null) {
  return Boolean(nav && typeof nav.vibrate === 'function')
}

export function loadHapticSettings(storage = typeof window !== 'undefined' ? window.localStorage : null) {
  if (!storage) return { ...DEFAULT_HAPTIC_SETTINGS }
  try {
    const raw = storage.getItem(HAPTIC_STORAGE_KEY)
    if (!raw) return { ...DEFAULT_HAPTIC_SETTINGS }
    const parsed = JSON.parse(raw)
    return {
      enabled: typeof parsed?.enabled === 'boolean' ? parsed.enabled : DEFAULT_HAPTIC_SETTINGS.enabled,
    }
  } catch {
    return { ...DEFAULT_HAPTIC_SETTINGS }
  }
}

export function saveHapticSettings(settings, storage = typeof window !== 'undefined' ? window.localStorage : null) {
  const safe = { enabled: Boolean(settings?.enabled) }
  if (!storage) return safe
  try {
    storage.setItem(HAPTIC_STORAGE_KEY, JSON.stringify(safe))
  } catch {
    // Ignore storage errors in private browsing modes
  }
  return safe
}

export function triggerSuccessHaptic(
  settings = DEFAULT_HAPTIC_SETTINGS,
  nav = typeof navigator !== 'undefined' ? navigator : null,
) {
  if (!settings?.enabled || !isHapticSupported(nav)) return false
  try {
    return Boolean(nav.vibrate(SUCCESS_HAPTIC_DURATION_MS))
  } catch {
    return false
  }
}
