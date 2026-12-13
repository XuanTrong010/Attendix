import assert from 'node:assert/strict'
import {
  classifyFaceOverlay,
  deoverlapLabelBoxes,
  filterRosterEntries,
  formatElapsedSeconds,
  isRecordedAttended,
  partitionRoster,
} from '../src/utils/command-center.js'

// 1. Live Progress & 0-student edge case
const emptyPartition = partitionRoster([])
assert.equal(emptyPartition.total, 0)
assert.equal(emptyPartition.attendedCount, 0)
assert.equal(emptyPartition.pendingCount, 0)
assert.equal(emptyPartition.percent, 0)

// 2. Authoritative partitioning (official overrides proposal; latest stable_at pinned first)
const roster = [
  { student_id: 1, student_code: 'SV001', full_name: 'Nguyễn Minh An', proposal: 'present', stable_at: '2026-12-04T08:01:00Z', official: null },
  { student_id: 2, student_code: 'SV002', full_name: 'Trần Gia Bảo', proposal: 'late', stable_at: '2026-12-04T08:05:00Z', official: null },
  { student_id: 3, student_code: 'SV003', full_name: 'Lê Thu Hà', proposal: 'pending', stable_at: null, official: null },
  { student_id: 4, student_code: 'SV004', full_name: 'Phạm Quốc Huy', proposal: 'present', stable_at: '2026-12-04T08:00:00Z', official: 'absent' },
]
assert.equal(isRecordedAttended(roster[0]), true)
assert.equal(isRecordedAttended(roster[2]), false)
assert.equal(isRecordedAttended(roster[3]), false) // official absent overrides proposal

const part = partitionRoster(roster)
assert.equal(part.total, 4)
assert.equal(part.attendedCount, 2)
assert.equal(part.pendingCount, 2)
assert.equal(part.percent, 50)
assert.equal(part.attended[0].student_id, 2) // latest stable_at first

// 3. Search & segmented filters
const onlyPending = filterRosterEntries(part, 'pending', '')
assert.equal(onlyPending.attended.length, 0)
assert.equal(onlyPending.pending.length, 2)

const searchVietnamese = filterRosterEntries(part, 'all', 'gia bao')
assert.equal(searchVietnamese.attended.length, 1)
assert.equal(searchVietnamese.attended[0].student_code, 'SV002')
assert.equal(searchVietnamese.pending.length, 0)

// 4. Session Timer formatting
assert.equal(formatElapsedSeconds(0), '00:00:00')
assert.equal(formatElapsedSeconds(-15), '00:00:00')
assert.equal(formatElapsedSeconds(3661), '01:01:01')

// 5. Smart Bounding Box 4-state classification
const byId = new Map([
  [1, { student_id: 1, official: 'present', proposal: 'present' }],
  [2, { student_id: 2, official: null, proposal: 'late' }],
  [3, { student_id: 3, official: null, proposal: 'pending' }],
])
assert.equal(classifyFaceOverlay({ status: 'matched', student_id: 1, full_name: 'An', student_code: 'SV001' }, byId).kind, 'confirmed')
assert.equal(classifyFaceOverlay({ status: 'matched', student_id: 2, full_name: 'Bảo', student_code: 'SV002' }, byId).kind, 'recorded')
assert.equal(classifyFaceOverlay({ status: 'matched', student_id: 3, full_name: 'Hà', student_code: 'SV003' }, byId).kind, 'pending')
assert.equal(classifyFaceOverlay({ status: 'unknown' }, byId).kind, 'unknown')

// 6. Multi-face label de-overlap
const overlapping = [
  { left: 100, top: 120, width: 160, height: 36 },
  { left: 110, top: 120, width: 160, height: 36 },
]
const placed = deoverlapLabelBoxes(overlapping, 480, 4)
assert.notEqual(placed[0].top, placed[1].top)

console.log('PASS: command-center unit tests (progress, roster filters, timer, smart bounding box states, label de-overlap)')
