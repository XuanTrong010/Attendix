export const FACE_UPLOAD_MAX_FILES = 5
export const FACE_UPLOAD_MAX_BYTES = 5 * 1024 * 1024
export const FACE_UPLOAD_MAX_LONG_SIDE = 1600
export const FACE_UPLOAD_JPEG_QUALITY = 0.9
export const FACE_UPLOAD_FALLBACK_QUALITY = 0.85

export const FACE_UPLOAD_ACCEPT =
  'image/jpeg,image/png,image/webp,image/heic,image/heif,.jpg,.jpeg,.png,.webp,.heic,.heif'

const ALLOWED_DIRECT_MIMES = new Set(['image/jpeg', 'image/png', 'image/webp'])
const HEIF_BRANDS = new Set(['heic', 'heix', 'hevc', 'hevx', 'heim', 'heis', 'mif1', 'msf1'])

/**
 * Inspect magic bytes of an image buffer to prevent spoofed file extensions
 * and accurately detect JPEG, PNG, WEBP, or iPhone HEIC/HEIF.
 */
export function sniffImageSignature(bytes) {
  if (!bytes || bytes.length < 12) return null
  if (bytes[0] === 0xff && bytes[1] === 0xd8 && bytes[2] === 0xff) {
    return 'image/jpeg'
  }
  if (
    bytes[0] === 0x89 &&
    bytes[1] === 0x50 &&
    bytes[2] === 0x4e &&
    bytes[3] === 0x47 &&
    bytes[4] === 0x0d &&
    bytes[5] === 0x0a &&
    bytes[6] === 0x1a &&
    bytes[7] === 0x0a
  ) {
    return 'image/png'
  }
  if (
    bytes[0] === 0x52 &&
    bytes[1] === 0x49 &&
    bytes[2] === 0x46 &&
    bytes[3] === 0x46 &&
    bytes[8] === 0x57 &&
    bytes[9] === 0x45 &&
    bytes[10] === 0x42 &&
    bytes[11] === 0x50
  ) {
    return 'image/webp'
  }
  // ISO Base Media File Format (HEIC/HEIF): bytes 4..7 == 'ftyp', bytes 8..11 == brand
  if (
    bytes[4] === 0x66 &&
    bytes[5] === 0x74 &&
    bytes[6] === 0x79 &&
    bytes[7] === 0x70
  ) {
    const brand = String.fromCharCode(bytes[8], bytes[9], bytes[10], bytes[11]).toLowerCase()
    if (HEIF_BRANDS.has(brand)) return 'image/heic'
  }
  return null
}

/**
 * Compute proportional target dimensions capped at maxLongSide without cropping.
 */
export function computeResizedDimensions(width, height, maxLongSide = FACE_UPLOAD_MAX_LONG_SIDE) {
  const w = Math.max(1, Math.round(Number(width) || 0))
  const h = Math.max(1, Math.round(Number(height) || 0))
  const longest = Math.max(w, h)
  if (longest <= maxLongSide) {
    return { width: w, height: h, resized: false }
  }
  const scale = maxLongSide / longest
  return {
    width: Math.max(1, Math.round(w * scale)),
    height: Math.max(1, Math.round(h * scale)),
    resized: true,
  }
}

export function formatFileSize(bytes) {
  if (!Number.isFinite(bytes) || bytes < 0) return '0 KB'
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MiB`
}

function replaceExtensionWithJpg(filename) {
  const base = (filename || `photo-${Date.now()}`).replace(/\.[^/.]+$/, '')
  return `${base || 'photo'}.jpg`
}

async function decodeImageSource(blob) {
  if (typeof createImageBitmap === 'function') {
    try {
      const bitmap = await createImageBitmap(blob, { imageOrientation: 'from-image' })
      return {
        source: bitmap,
        width: bitmap.width,
        height: bitmap.height,
        close: () => {
          try {
            bitmap.close()
          } catch {
            // Ignore already-closed bitmap
          }
        },
      }
    } catch {
      // Fall back to HTMLImageElement (older Safari / HEIC path)
    }
  }

  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(blob)
    const img = new Image()
    img.decoding = 'async'
    img.onload = () => {
      const width = img.naturalWidth || img.width
      const height = img.naturalHeight || img.height
      if (!width || !height) {
        URL.revokeObjectURL(url)
        reject(new Error('Image has zero dimensions'))
        return
      }
      resolve({
        source: img,
        width,
        height,
        close: () => URL.revokeObjectURL(url),
      })
    }
    img.onerror = () => {
      URL.revokeObjectURL(url)
      reject(new Error('Image decode failed'))
    }
    img.src = url
  })
}

function canvasToBlob(canvas, mimeType, quality) {
  return new Promise((resolve, reject) => {
    canvas.toBlob(
      (blob) => {
        if (blob) resolve(blob)
        else reject(new Error('Canvas encoding failed'))
      },
      mimeType,
      quality,
    )
  })
}

/**
 * Prepare a selected mobile/desktop photo locally in memory:
 * - Reads raw bytes immediately so iOS Safari cannot invalidate temporary Photos/Camera File handles
 * - Validates actual magic bytes (prevents spoofed extensions)
 * - Decodes with EXIF orientation applied (including iPhone HEIC when Safari supports it)
 * - Proportionally downscales oversized images (<= 1600px long side) without cropping
 * - Strips heavy EXIF/MPF metadata by re-encoding clean JPEG (0.90 -> 0.85 fallback)
 * - Never sends images to any third-party service
 */
export async function prepareFaceUploadFile(file) {
  if (!file || typeof file.arrayBuffer !== 'function') {
    throw new Error('Không đọc được tệp ảnh đã chọn. Hãy chọn lại ảnh.')
  }

  let buffer
  try {
    buffer = await file.arrayBuffer()
  } catch {
    throw new Error(`Không đọc được tệp ${file.name || 'ảnh'}. Hãy chọn lại từ thư viện ảnh.`)
  }

  if (!buffer || buffer.byteLength === 0) {
    throw new Error(`${file.name || 'Tệp ảnh'} là tệp rỗng.`)
  }

  const bytes = new Uint8Array(buffer)
  const detectedMime = sniffImageSignature(bytes)
  const isHeicName = /\.(heic|heif)$/i.test(file.name || '') || /^image\/hei[cf]$/i.test(file.type || '')

  if (!detectedMime) {
    if (isHeicName) {
      throw new Error(
        `${file.name} ở định dạng HEIC/HEIF chưa thể giải mã. Hãy chọn ảnh JPEG/PNG/WEBP hoặc đổi Camera iPhone sang Tương thích nhất.`,
      )
    }
    throw new Error(
      `Định dạng ảnh không được hỗ trợ (${file.name}). Hãy chọn ảnh JPEG, PNG hoặc WEBP.`,
    )
  }

  const isHeic = detectedMime === 'image/heic'
  const memoryBlob = new Blob([buffer], { type: detectedMime })

  let decoded
  try {
    decoded = await decodeImageSource(memoryBlob)
  } catch {
    if (isHeic) {
      throw new Error(
        `Trình duyệt này chưa hỗ trợ chuyển đổi ảnh HEIC/HEIF (${file.name}). Hãy dùng Safari trên iPhone hoặc chọn ảnh JPEG/PNG/WEBP.`,
      )
    }
    throw new Error(`Không thể xử lý ảnh ${file.name}. Tệp ảnh có thể bị hỏng.`)
  }

  try {
    const target = computeResizedDimensions(decoded.width, decoded.height, FACE_UPLOAD_MAX_LONG_SIDE)
    const shouldKeepOriginal =
      !isHeic &&
      ALLOWED_DIRECT_MIMES.has(detectedMime) &&
      detectedMime !== 'image/jpeg' &&
      !target.resized &&
      buffer.byteLength <= 1.5 * 1024 * 1024

    if (shouldKeepOriginal) {
      const safeFile = new File([buffer], file.name || `photo-${Date.now()}.png`, {
        type: detectedMime,
        lastModified: Date.now(),
      })
      return {
        file: safeFile,
        originalSize: buffer.byteLength,
        optimizedSize: safeFile.size,
        width: decoded.width,
        height: decoded.height,
        convertedFromHeic: false,
        resized: false,
      }
    }

    const canvas = document.createElement('canvas')
    canvas.width = target.width
    canvas.height = target.height
    const ctx = canvas.getContext('2d')
    if (!ctx) {
      throw new Error('Trình duyệt không hỗ trợ xử lý ảnh cục bộ.')
    }
    ctx.fillStyle = '#ffffff'
    ctx.fillRect(0, 0, target.width, target.height)
    ctx.drawImage(decoded.source, 0, 0, target.width, target.height)

    let outBlob = await canvasToBlob(canvas, 'image/jpeg', FACE_UPLOAD_JPEG_QUALITY)
    if (outBlob.size > FACE_UPLOAD_MAX_BYTES) {
      outBlob = await canvasToBlob(canvas, 'image/jpeg', FACE_UPLOAD_FALLBACK_QUALITY)
    }
    canvas.width = 0
    canvas.height = 0

    if (!outBlob || outBlob.size === 0) {
      throw new Error(`Không thể tối ưu ảnh ${file.name}. Hãy thử ảnh khác.`)
    }
    if (outBlob.size > FACE_UPLOAD_MAX_BYTES) {
      throw new Error(`Ảnh ${file.name} vượt quá 5 MiB ngay cả sau khi tối ưu. Hãy chọn ảnh nhẹ hơn.`)
    }

    const cleanName = replaceExtensionWithJpg(file.name)
    const optimizedFile = new File([outBlob], cleanName, {
      type: 'image/jpeg',
      lastModified: Date.now(),
    })

    return {
      file: optimizedFile,
      originalSize: buffer.byteLength,
      optimizedSize: optimizedFile.size,
      width: target.width,
      height: target.height,
      convertedFromHeic: isHeic,
      resized: target.resized,
    }
  } finally {
    decoded.close()
  }
}
