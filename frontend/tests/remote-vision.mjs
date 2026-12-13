import assert from 'node:assert/strict'
import {
  REMOTE_STATUS_META,
  buildPairingJoinUrl,
  buildRemoteWsUrl,
  computeReconnectDelayMs,
  detectDeviceInfo,
  extractPairingTokenFromHash,
  formatPairingCode,
  normalizePairingCode,
} from '../src/utils/remote-vision.js'

// 1. WSS URL builder respects https -> wss and http -> ws (never hardcoded)
assert.equal(
  buildRemoteWsUrl({ protocol: 'https:', host: 'campuscheck-production.up.railway.app' }),
  'wss://campuscheck-production.up.railway.app/api/remote-vision/ws',
)
assert.equal(
  buildRemoteWsUrl({ protocol: 'http:', host: '127.0.0.1:5173' }),
  'ws://127.0.0.1:5173/api/remote-vision/ws',
)

// 2. QR Join URL puts token strictly in URL fragment (#), never query string (?)
const sampleToken = 'AbCdEfGhIjKlMnOpQrStUvWxYz0123456789'
const joinUrl = buildPairingJoinUrl(sampleToken, { origin: 'https://campuscheck-production.up.railway.app' })
assert.equal(joinUrl.includes('?token='), false)
assert.equal(joinUrl, `https://campuscheck-production.up.railway.app/remote-camera/join#token=${sampleToken}`)
assert.equal(extractPairingTokenFromHash(`#token=${sampleToken}`), sampleToken)
assert.equal(extractPairingTokenFromHash('#token=short'), '')
assert.equal(extractPairingTokenFromHash('#token=bad!chars@here123456789012345'), '')

// 3. 6-digit pairing code normalization & formatting
assert.equal(normalizePairingCode('482-910'), '482910')
assert.equal(normalizePairingCode('12 34 56 78'), '123456')
assert.equal(formatPairingCode('482910'), '482 910')

// 4. Exponential backoff with jitter (1s -> 2s -> 4s -> 8s -> 15s max)
assert.equal(computeReconnectDelayMs(0, () => 0.5), 1000)
assert.equal(computeReconnectDelayMs(1, () => 0.5), 2000)
assert.equal(computeReconnectDelayMs(2, () => 0.5), 4000)
assert.equal(computeReconnectDelayMs(3, () => 0.5), 8000)
assert.equal(computeReconnectDelayMs(4, () => 0.5), 15000)
assert.equal(computeReconnectDelayMs(9, () => 0.5), 15000)
const minJitter = computeReconnectDelayMs(2, () => 0)
const maxJitter = computeReconnectDelayMs(2, () => 1)
assert.ok(minJitter >= 3200 && maxJitter <= 4800)

// 5. Device detection & status metadata
assert.equal(detectDeviceInfo({ userAgent: 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0)' }).category, 'phone')
assert.equal(detectDeviceInfo({ userAgent: 'Mozilla/5.0 (iPad; CPU OS 17_0)' }).category, 'tablet')
assert.equal(detectDeviceInfo({ userAgent: 'Mozilla/5.0 (Windows NT 10.0; Win64; x64)' }).category, 'desktop')
assert.ok(REMOTE_STATUS_META.connected && REMOTE_STATUS_META.revoked && REMOTE_STATUS_META.requested)

console.log('PASS: remote-vision unit tests (WSS builder, fragment QR token, 6-digit code, backoff, status map)')
