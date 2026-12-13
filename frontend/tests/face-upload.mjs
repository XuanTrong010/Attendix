import assert from 'node:assert/strict'
import {
  FACE_UPLOAD_MAX_LONG_SIDE,
  computeResizedDimensions,
  formatFileSize,
  sniffImageSignature,
} from '../src/utils/face-upload.js'
import { ApiError, fallbackErrorMessage } from '../src/api.js'

// 1. Magic-byte detection (JPEG, PNG, WEBP, iPhone HEIC/HEIF, spoofed HTML)
assert.equal(sniffImageSignature(new Uint8Array([0xff, 0xd8, 0xff, 0xe0, 0, 0, 0, 0, 0, 0, 0, 0])), 'image/jpeg')
assert.equal(
  sniffImageSignature(new Uint8Array([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 0])),
  'image/png',
)
assert.equal(
  sniffImageSignature(new Uint8Array([0x52, 0x49, 0x46, 0x46, 0x12, 0x34, 0x00, 0x00, 0x57, 0x45, 0x42, 0x50])),
  'image/webp',
)
// HEIC ftypheic / ftypmif1
assert.equal(
  sniffImageSignature(new Uint8Array([0, 0, 0, 24, 0x66, 0x74, 0x79, 0x70, 0x68, 0x65, 0x69, 0x63])),
  'image/heic',
)
assert.equal(
  sniffImageSignature(new Uint8Array([0, 0, 0, 24, 0x66, 0x74, 0x79, 0x70, 0x6d, 0x69, 0x66, 0x31])),
  'image/heic',
)
// Spoofed HTML renamed .jpg must be rejected
assert.equal(sniffImageSignature(new TextEncoder().encode('<html>not an image</html>')), null)

// 2. Proportional downscaling preserves aspect ratio without cropping
const small = computeResizedDimensions(800, 600, FACE_UPLOAD_MAX_LONG_SIDE)
assert.deepEqual(small, { width: 800, height: 600, resized: false })

const iphone12mp = computeResizedDimensions(4032, 3024, 1600)
assert.equal(iphone12mp.width, 1600)
assert.equal(iphone12mp.height, 1200)
assert.equal(iphone12mp.resized, true)

const iphonePortrait48mp = computeResizedDimensions(6048, 8064, 1600)
assert.equal(iphonePortrait48mp.width, 1200)
assert.equal(iphonePortrait48mp.height, 1600)
assert.equal(iphonePortrait48mp.resized, true)

// 3. Size formatting
assert.equal(formatFileSize(256 * 1024), '256 KB')
assert.equal(formatFileSize(2.5 * 1024 * 1024), '2.50 MiB')

// 4. Specific error messages (never collapses 401/413/415/504/offline into generic server error)
assert.match(fallbackErrorMessage(0, { offline: true }), /Internet/i)
assert.match(fallbackErrorMessage(504, { timedOut: true }), /Quá thời gian/i)
assert.match(fallbackErrorMessage(401), /hết hạn/i)
assert.match(fallbackErrorMessage(413), /5 MiB/i)
assert.match(fallbackErrorMessage(415), /Định dạng ảnh/i)
assert.match(fallbackErrorMessage(429), /đang bận/i)
assert.match(fallbackErrorMessage(502), /đang bận/i)
assert.match(fallbackErrorMessage(504), /Quá thời gian/i)

const serverSpecific = new ApiError(422, { code: 'NO_FACE', message: 'Ảnh 1. Không phát hiện khuôn mặt.' })
assert.equal(serverSpecific.message, 'Ảnh 1. Không phát hiện khuôn mặt.')
assert.equal(serverSpecific.code, 'NO_FACE')

const proxy502 = new ApiError(502, null)
assert.match(proxy502.message, /Máy chủ đang bận/i)

console.log('PASS: face-upload unit tests (magic bytes, HEIC detection, proportional resize, exact error mapping)')
