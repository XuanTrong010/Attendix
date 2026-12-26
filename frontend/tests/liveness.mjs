import assert from 'node:assert/strict'
import {
  CHALLENGE_ACTION_OPTIONS,
  LIVENESS_MODE_OPTIONS,
  LIVENESS_STATUS_META,
  SPOOF_ALERT_MESSAGE,
  formatReasonCode,
  getLivenessMeta,
  summarizeFrameLiveness,
} from '../src/utils/liveness.js'

// 1. All 7 Strict Liveness V2 states are defined cleanly and never accuse "Gian lận"
for (const key of [
  'LIVE_VERIFIED',
  'CHECKING',
  'CHALLENGE_REQUIRED',
  'SUSPECTED_SPOOF',
  'INCONCLUSIVE',
  'EXPIRED',
  'UNVERIFIED',
]) {
  const meta = getLivenessMeta(key)
  assert.ok(meta.label.length > 0)
  assert.ok(!meta.label.toLowerCase().includes('gian lận'), `Status ${key} must not accuse student of fraud`)
}
assert.deepEqual(LIVENESS_MODE_OPTIONS.map((m) => m.value), ['off', 'advisory', 'enforced'])
assert.equal(CHALLENGE_ACTION_OPTIONS.length, 5)
assert.equal(LIVENESS_STATUS_META.LIVE_VERIFIED.tone, 'success')
assert.equal(LIVENESS_STATUS_META.CHALLENGE_REQUIRED.tone, 'warning')
assert.equal(LIVENESS_STATUS_META.SUSPECTED_SPOOF.tone, 'danger')
assert.equal(SPOOF_ALERT_MESSAGE, 'Nghi ngờ giả mạo khuôn mặt — cần xác minh trực tiếp.')

// 2. Reason formatting (MiniFASNet + anti-replay + active challenges)
assert.match(formatReasonCode('minifasnet_spoof'), /MiniFASNet/i)
assert.match(formatReasonCode('duplicate_frame_replay'), /trùng lặp/i)
assert.match(formatReasonCode('screen_moire_detected'), /moiré|màn hình/i)
assert.match(formatReasonCode('challenge_passed:blink'), /thử thách chủ động/i)

// 3. Frame liveness summarization prioritizes SUSPECTED_SPOOF over everything, then CHALLENGE_REQUIRED
const spoofSummary = summarizeFrameLiveness({
  faces: [
    { liveness: { status: 'LIVE_VERIFIED', needs_review: false, guidance: 'Đã xác minh Liveness.' } },
    { liveness: { status: 'SUSPECTED_SPOOF', needs_review: true, guidance: SPOOF_ALERT_MESSAGE } },
  ],
})
assert.equal(spoofSummary.status, 'SUSPECTED_SPOOF')
assert.equal(spoofSummary.guidance, SPOOF_ALERT_MESSAGE)
assert.equal(spoofSummary.needsReview, true)
assert.equal(spoofSummary.verifiedCount, 1)
assert.equal(spoofSummary.reviewCount, 1)

const challengeSummary = summarizeFrameLiveness({
  faces: [
    {
      liveness: {
        status: 'CHALLENGE_REQUIRED',
        needs_review: true,
        guidance: 'Yêu cầu xác minh: Quay đầu nhẹ sang trái.',
        challenge: { status: 'pending', prompt: 'Quay đầu nhẹ sang trái', remaining_seconds: 18 },
      },
    },
  ],
})
assert.equal(challengeSummary.status, 'CHALLENGE_REQUIRED')
assert.equal(challengeSummary.activeChallenge.remaining_seconds, 18)

const verifiedSummary = summarizeFrameLiveness({
  faces: [{ liveness: { status: 'LIVE_VERIFIED', needs_review: false, guidance: 'Đã xác minh Liveness.' } }],
})
assert.equal(verifiedSummary.status, 'LIVE_VERIFIED')
assert.equal(verifiedSummary.needsReview, false)

console.log('PASS: strict liveness V2 unit tests (7 states, MiniFASNet reasons, spoof priority, non-accusatory labels)')
