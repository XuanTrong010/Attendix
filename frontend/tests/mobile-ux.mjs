import assert from 'node:assert/strict'
import { getMobileBottomNavItems } from '../src/components/layout/navigation.js'
import {
  DEFAULT_HAPTIC_SETTINGS,
  HAPTIC_STORAGE_KEY,
  SUCCESS_HAPTIC_DURATION_MS,
  isHapticSupported,
  loadHapticSettings,
  saveHapticSettings,
  triggerSuccessHaptic,
} from '../src/utils/haptics.js'

// 1. Role-aware Mobile Bottom Navigation (real permitted routes only)
const adminItems = getMobileBottomNavItems('admin')
assert.deepEqual(
  adminItems.map((i) => i.path),
  ['/', '/diem-danh', '/sinh-vien', '/tai-khoan'],
)

const teacherItems = getMobileBottomNavItems('teacher')
assert.deepEqual(
  teacherItems.map((i) => i.path),
  ['/', '/diem-danh', '/lop-hoc', '/lich-su'],
)
assert.equal(teacherItems.some((i) => i.path === '/tai-khoan'), false)

const studentItems = getMobileBottomNavItems('student')
assert.deepEqual(
  studentItems.map((i) => i.path),
  ['/lop-cua-toi', '/khuon-mat'],
)
assert.equal(studentItems.some((i) => i.path === '/diem-danh'), false)

assert.deepEqual(getMobileBottomNavItems(null), [])

// 2. Optional Haptic Feedback (30ms, toggleable, graceful unsupported fallback)
const calls = []
const mockNav = { vibrate: (ms) => { calls.push(ms); return true } }
const unsupportedNav = {}

assert.equal(isHapticSupported(mockNav), true)
assert.equal(isHapticSupported(unsupportedNav), false)
assert.equal(triggerSuccessHaptic({ enabled: true }, mockNav), true)
assert.deepEqual(calls, [SUCCESS_HAPTIC_DURATION_MS])
assert.equal(SUCCESS_HAPTIC_DURATION_MS, 30)

// Disabled setting must never vibrate
assert.equal(triggerSuccessHaptic({ enabled: false }, mockNav), false)
assert.equal(calls.length, 1)

// Unsupported device must gracefully return false without throwing
assert.equal(triggerSuccessHaptic({ enabled: true }, unsupportedNav), false)

// Storage round-trip
const store = new Map()
const mockStorage = {
  getItem: (k) => (store.has(k) ? store.get(k) : null),
  setItem: (k, v) => store.set(k, String(v)),
}
assert.deepEqual(loadHapticSettings(mockStorage), DEFAULT_HAPTIC_SETTINGS)
saveHapticSettings({ enabled: false }, mockStorage)
assert.equal(store.has(HAPTIC_STORAGE_KEY), true)
assert.deepEqual(loadHapticSettings(mockStorage), { enabled: false })

console.log('PASS: mobile-ux unit tests (role-aware bottom nav RBAC, optional 30ms haptic feedback, storage)')
