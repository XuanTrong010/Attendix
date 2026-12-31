export const sessionExpiredEvent = 'campuscheck:session-expired'

export function fallbackErrorMessage(status, { offline = false, timedOut = false } = {}) {
  if (timedOut) {
    return 'Quá thời gian xử lý. Kết nối mạng chậm hoặc máy chủ đang bận; hãy thử lại.'
  }
  if (offline) {
    return 'Không có kết nối Internet. Hãy kiểm tra Wi-Fi hoặc 4G/5G rồi thử lại.'
  }
  switch (status) {
    case 0:
      return 'Lỗi kết nối máy chủ. Hãy kiểm tra kết nối mạng và thử lại.'
    case 401:
      return 'Phiên đăng nhập đã hết hạn. Hãy đăng nhập lại.'
    case 403:
      return 'Bạn không có quyền thực hiện thao tác này.'
    case 404:
      return 'Không tìm thấy dữ liệu yêu cầu trên máy chủ.'
    case 409:
      return 'Dữ liệu đã thay đổi. Hãy tải lại trang rồi thử lại.'
    case 413:
      return 'Ảnh vượt quá 5 MiB hoặc tổng dung lượng tải lên vượt giới hạn cho phép.'
    case 415:
      return 'Định dạng ảnh không được hỗ trợ. Hãy dùng ảnh JPEG, PNG hoặc WEBP.'
    case 422:
      return 'Không thể xử lý ảnh. Hãy kiểm tra định dạng, ánh sáng và số lượng khuôn mặt.'
    case 429:
      return 'Máy chủ đang bận xử lý yêu cầu khác. Hãy đợi vài giây rồi thử lại.'
    case 500:
      return 'Không thể xử lý yêu cầu trên máy chủ. Hãy thử lại.'
    case 502:
    case 503:
      return 'Máy chủ đang bận hoặc tạm thời không phản hồi. Hãy thử lại sau ít giây.'
    case 504:
      return 'Quá thời gian xử lý trên máy chủ. Hãy thử tải ít ảnh hơn hoặc thử lại.'
    default:
      return status >= 500
        ? 'Máy chủ gặp lỗi tạm thời. Hãy thử lại sau ít giây.'
        : 'Không thể hoàn tất yêu cầu. Hãy thử lại.'
  }
}

export class ApiError extends Error {
  constructor(status, detail, options = {}) {
    const message =
      (typeof detail?.message === 'string' && detail.message.trim()) ||
      fallbackErrorMessage(status, options)
    super(message)
    this.status = status
    this.code = detail?.code || (options.timedOut ? 'request_timeout' : options.offline ? 'offline' : undefined)
    this.fields = detail?.fields ?? {}
  }
}

export function apiPath(path, parameters = {}) {
  const query = new URLSearchParams()
  for (const [name, value] of Object.entries(parameters)) {
    if (value !== '' && value != null) query.set(name, value)
  }
  return query.size ? `${path}?${query}` : path
}

function isOffline() {
  return typeof navigator !== 'undefined' && navigator.onLine === false
}

function handleUnauthorized(status, payload, path) {
  if (
    status === 401 &&
    path !== '/auth/session' &&
    (!payload?.error?.code || payload.error.code === 'authentication_required')
  ) {
    if (typeof window !== 'undefined') {
      window.dispatchEvent(new Event(sessionExpiredEvent))
    }
  }
}

function parseDownloadFilename(header) {
  if (!header) return null
  const utf8Match = /filename\*\s*=\s*UTF-8''([^;\n]+)/i.exec(header)
  if (utf8Match?.[1]) {
    try {
      return decodeURIComponent(utf8Match[1].trim())
    } catch {
      return utf8Match[1].trim()
    }
  }
  const plainMatch = /filename\s*=\s*"([^"]+)"|filename\s*=\s*([^;\n]+)/i.exec(header)
  const raw = plainMatch?.[1] || plainMatch?.[2]
  return raw ? raw.trim() : null
}

export async function api(path, { method = 'GET', body, signal, blob = false, blobWithMeta = false, timeoutMs = 0 } = {}) {
  const headers = new Headers()
  let payload = body
  if (body && !(body instanceof FormData)) {
    headers.set('Content-Type', 'application/json')
    payload = JSON.stringify(body)
  }

  let controller = null
  let timer = null
  let timedOut = false
  let fetchSignal = signal

  if (timeoutMs > 0) {
    controller = new AbortController()
    fetchSignal = controller.signal
    if (signal) {
      if (signal.aborted) controller.abort()
      else signal.addEventListener('abort', () => controller.abort(), { once: true })
    }
    timer = setTimeout(() => {
      timedOut = true
      controller.abort()
    }, timeoutMs)
  }

  let response
  try {
    response = await fetch(`/api${path}`, {
      method,
      headers,
      body: payload,
      signal: fetchSignal,
      credentials: 'same-origin',
    })
  } catch (error) {
    if (timedOut) {
      throw new ApiError(504, null, { timedOut: true })
    }
    if (error?.name === 'AbortError') throw error
    throw new ApiError(0, null, { offline: isOffline() })
  } finally {
    if (timer) clearTimeout(timer)
  }

  if (!response.ok) {
    const errorPayload = await response.json().catch(() => null)
    handleUnauthorized(response.status, errorPayload, path)
    throw new ApiError(response.status, errorPayload?.error)
  }
  if (response.status === 204) return null
  if (blobWithMeta) {
    return {
      blob: await response.blob(),
      filename: parseDownloadFilename(response.headers.get('Content-Disposition')),
    }
  }
  if (blob) return response.blob()
  return response.json()
}

/**
 * Multipart FormData uploader using XMLHttpRequest so mobile browsers (including iOS Safari)
 * get measured upload progress, explicit timeout, same-origin credentials, and browser-generated
 * multipart boundary (Content-Type is intentionally NEVER set manually).
 */
export function uploadFormData(
  path,
  { method = 'POST', body, timeoutMs = 65000, onProgress, onUploadComplete } = {},
) {
  return new Promise((resolve, reject) => {
    if (isOffline()) {
      reject(new ApiError(0, null, { offline: true }))
      return
    }
    const xhr = new XMLHttpRequest()
    xhr.open(method, `/api${path}`, true)
    xhr.withCredentials = true
    xhr.timeout = timeoutMs
    xhr.setRequestHeader('Accept', 'application/json')

    if (xhr.upload && typeof onProgress === 'function') {
      xhr.upload.onprogress = (event) => {
        if (event.lengthComputable && event.total > 0) {
          const percent = Math.min(100, Math.max(0, Math.round((event.loaded / event.total) * 100)))
          onProgress({ loaded: event.loaded, total: event.total, percent })
        }
      }
    }
    if (xhr.upload && typeof onUploadComplete === 'function') {
      xhr.upload.onload = () => onUploadComplete()
    }

    xhr.onload = () => {
      let parsed = null
      if (xhr.responseText) {
        try {
          parsed = JSON.parse(xhr.responseText)
        } catch {
          parsed = null
        }
      }
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(xhr.status === 204 ? null : parsed)
        return
      }
      handleUnauthorized(xhr.status, parsed, path)
      reject(new ApiError(xhr.status, parsed?.error))
    }

    xhr.onerror = () => {
      reject(new ApiError(0, null, { offline: isOffline() }))
    }

    xhr.ontimeout = () => {
      reject(new ApiError(504, null, { timedOut: true }))
    }

    xhr.onabort = () => {
      const abortErr = new Error('Upload aborted')
      abortErr.name = 'AbortError'
      reject(abortErr)
    }

    xhr.send(body)
  })
}
