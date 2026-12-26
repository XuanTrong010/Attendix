import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import {
  THEME_STORAGE_KEY,
  applyThemeToDocument,
  getSystemPrefersDark,
  normalizeThemePreference,
  readStoredThemePreference,
  resolveTheme,
  writeStoredThemePreference,
} from '../utils/theme.js'

const ThemeContext = createContext({
  preference: 'light',
  resolvedTheme: 'academic-navy',
  isDark: false,
  setPreference: () => {},
})

export function ThemeProvider({ children }) {
  const [preference, setPreferenceState] = useState(() => readStoredThemePreference())
  const [systemPrefersDark, setSystemPrefersDark] = useState(() => getSystemPrefersDark())

  useEffect(() => {
    applyThemeToDocument(preference, systemPrefersDark)
  }, [preference, systemPrefersDark])

  // Listen to OS color-scheme changes for 'system' preference
  useEffect(() => {
    if (typeof window === 'undefined' || !window.matchMedia) return undefined
    const media = window.matchMedia('(prefers-color-scheme: dark)')
    const handleChange = (event) => {
      setSystemPrefersDark(Boolean(event.matches))
    }
    setSystemPrefersDark(Boolean(media.matches))
    if (media.addEventListener) {
      media.addEventListener('change', handleChange)
      return () => media.removeEventListener('change', handleChange)
    }
    media.addListener?.(handleChange)
    return () => media.removeListener?.(handleChange)
  }, [])

  // Sync theme across tabs via localStorage storage events
  useEffect(() => {
    if (typeof window === 'undefined') return undefined
    const handleStorage = (event) => {
      if (event.key === THEME_STORAGE_KEY) {
        setPreferenceState(normalizeThemePreference(event.newValue))
      }
    }
    window.addEventListener('storage', handleStorage)
    return () => window.removeEventListener('storage', handleStorage)
  }, [])

  const setPreference = useCallback((next) => {
    const normalized = writeStoredThemePreference(next)
    setPreferenceState(normalized)
  }, [])

  const resolvedTheme = resolveTheme(preference, systemPrefersDark)

  const value = useMemo(
    () => ({
      preference,
      resolvedTheme,
      isDark: resolvedTheme === 'obsidian',
      setPreference,
    }),
    [preference, resolvedTheme, setPreference],
  )

  return <ThemeContext.Provider value={value}>{children}</ThemeContext.Provider>
}

export function useTheme() {
  return useContext(ThemeContext)
}
