export const REMOTE_STATUS_META = Object.freeze({
  idle: { label: 'Chưa kết nối', tone: 'neutral' },
  pending: { label: 'Đang chờ thiết bị', tone: 'info' },
  requested: { label: 'Đang chờ phê duyệt', tone: 'warning' },
  approved: { label: 'Đã phê duyệt · Chờ bật camera', tone: 'info' },
  connecting: { label: 'Đang thiết lập kết nối', tone: 'info' },
  connected: { label: 'Đã kết nối', tone: 'success' },
  reconnecting: { label: 'Đang kết nối lại', tone: 'warning' },
  disconnected: { label: 'Đã ngắt kết nối', tone: 'neutral' },
  rejected: { label: 'Đã từ chối thiết bị', tone: 'danger' },
  expired: { label: 'Mã ghép nối đã hết hạn', tone: 'warning' },
  revoked: { label: 'Đã thu hồi kết nối', tone: 'danger' },
  failed: { label: 'Kết nối thất bại', tone: 'danger' },
})

export const DEVICE_CATEGORY_LABELS = Object.freeze({
  phone: 'Điện thoại',
  tablet: 'Máy tính bảng',
  desktop: 'Máy tính / Laptop',
  unknown: 'Thiết bị camera',
})

const BACKOFF_STEPS_MS = [1000, 2000, 4000, 8000, 15000]

export function computeReconnectDelayMs(attempt = 0, randomFn = Math.random) {
  const index = Math.max(0, Math.min(BACKOFF_STEPS_MS.length - 1, Math.floor(attempt)))
  const base = BACKOFF_STEPS_MS[index]
  const jitter = (randomFn() * 0.4 - 0.2) * base
  return Math.max(500, Math.round(base + jitter))
}

export function buildRemoteWsUrl(loc = typeof window !== 'undefined' ? window.location : null) {
  if (!loc) return '/api/remote-vision/ws'
  const protocol = loc.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${loc.host}/api/remote-vision/ws`
}

export function buildPairingJoinUrl(qrToken, loc = typeof window !== 'undefined' ? window.location : null) {
  const origin = loc?.origin || ''
  return `${origin}/remote-camera/join#token=${encodeURIComponent(qrToken)}`
}

export function extractPairingTokenFromHash(hash = typeof window !== 'undefined' ? window.location.hash : '') {
  const raw = String(hash || '').replace(/^#/, '')
  if (!raw) return ''
  const params = new URLSearchParams(raw)
  const token = (params.get('token') || '').trim()
  return /^[A-Za-z0-9_-]{20,128}$/.test(token) ? token : ''
}

export function clearUrlHash() {
  if (typeof window === 'undefined' || !window.history?.replaceState) return
  if (!window.location.hash) return
  try {
    window.history.replaceState(null, '', `${window.location.pathname}${window.location.search}`)
  } catch {
    // Ignore restricted history state
  }
}

export function normalizePairingCode(value) {
  return String(value ?? '').replace(/[^0-9]/g, '').slice(0, 6)
}

export function formatPairingCode(code) {
  const digits = normalizePairingCode(code)
  if (digits.length !== 6) return digits
  return `${digits.slice(0, 3)} ${digits.slice(3)}`
}

export function detectDeviceInfo(nav = typeof navigator !== 'undefined' ? navigator : null) {
  const ua = String(nav?.userAgent || '')
  if (/iPhone/i.test(ua)) return { label: 'iPhone', category: 'phone' }
  if (/iPad/i.test(ua)) return { label: 'iPad', category: 'tablet' }
  if (/Android/i.test(ua)) {
    const isMobile = /Mobile/i.test(ua)
    return {
      label: isMobile ? 'Điện thoại Android' : 'Máy tính bảng Android',
      category: isMobile ? 'phone' : 'tablet',
    }
  }
  if (/Windows|Macintosh|Linux/i.test(ua)) {
    return { label: 'Máy tính / Laptop', category: 'desktop' }
  }
  return { label: 'Thiết bị camera', category: 'unknown' }
}

export function createRequestId(prefix = 'rv') {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `${prefix}-${crypto.randomUUID()}`
  }
  return `${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`
}

export async function remoteApi(path, { method = 'GET', body, credential, signal } = {}) {
  const headers = {}
  if (body !== undefined) headers['Content-Type'] = 'application/json'
  if (credential) headers['X-Remote-Vision-Credential'] = credential

  let response
  try {
    response = await fetch(`/api/remote-vision${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      credentials: 'same-origin',
      signal,
    })
  } catch (failure) {
    if (failure?.name === 'AbortError') throw failure
    const err = new Error('Không thể kết nối máy chủ Remote Vision.')
    err.code = 'network_error'
    throw err
  }

  const data = await response.json().catch(() => null)
  if (!response.ok) {
    const err = new Error(data?.error?.message || 'Thao tác Remote Vision thất bại.')
    err.status = response.status
    err.code = data?.error?.code || 'request_failed'
    throw err
  }
  return data
}
