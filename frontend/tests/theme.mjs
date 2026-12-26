import assert from 'node:assert/strict'
import {
  THEME_OPTIONS,
  THEME_STORAGE_KEY,
  normalizeThemePreference,
  readStoredThemePreference,
  resolveTheme,
  writeStoredThemePreference,
} from '../src/utils/theme.js'

// 1. Supported options: Light (Academic Navy), Dark (Obsidian), System
assert.deepEqual(
  THEME_OPTIONS.map((o) => o.value),
  ['light', 'dark', 'system'],
)
assert.equal(THEME_OPTIONS[0].label, 'Giao diện sáng')
assert.equal(THEME_OPTIONS[1].label, 'Giao diện tối')
assert.equal(THEME_OPTIONS[2].label, 'Theo hệ thống')

// 2. Default for new users (empty or invalid preference) is 'light' (Academic Navy)
assert.equal(normalizeThemePreference(null), 'light')
assert.equal(normalizeThemePreference(undefined), 'light')
assert.equal(normalizeThemePreference('oxford-dark'), 'light')
assert.equal(normalizeThemePreference('dark'), 'dark')
assert.equal(normalizeThemePreference('system'), 'system')

// 3. Resolution maps strictly to 'academic-navy' and 'obsidian' (never Oxford Dark)
assert.equal(resolveTheme('light', true), 'academic-navy')
assert.equal(resolveTheme('light', false), 'academic-navy')
assert.equal(resolveTheme('dark', false), 'obsidian')
assert.equal(resolveTheme('dark', true), 'obsidian')
assert.equal(resolveTheme('system', false), 'academic-navy')
assert.equal(resolveTheme('system', true), 'obsidian')

// 4. localStorage persistence round-trip
const mem = new Map()
const fakeStorage = {
  getItem: (k) => (mem.has(k) ? mem.get(k) : null),
  setItem: (k, v) => mem.set(k, String(v)),
}
assert.equal(readStoredThemePreference(fakeStorage), 'light')
writeStoredThemePreference('dark', fakeStorage)
assert.equal(mem.get(THEME_STORAGE_KEY), 'dark')
assert.equal(readStoredThemePreference(fakeStorage), 'dark')
writeStoredThemePreference('system', fakeStorage)
assert.equal(readStoredThemePreference(fakeStorage), 'system')
writeStoredThemePreference('invalid', fakeStorage)
assert.equal(readStoredThemePreference(fakeStorage), 'light')

console.log('PASS: theme unit tests (Academic Navy default, Obsidian dark, system mode, persistence)')
