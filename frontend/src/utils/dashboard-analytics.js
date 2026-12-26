const viNumber = new Intl.NumberFormat('vi-VN')
const viDecimal = new Intl.NumberFormat('vi-VN', { minimumFractionDigits: 1, maximumFractionDigits: 1 })

export const DASHBOARD_RANGES = [
  { value: '7d', label: '7 ngày' },
  { value: '30d', label: '30 ngày' },
  { value: '6m', label: '6 tháng' },
]

export const DISTRIBUTION_SERIES = [
  { key: 'present', label: 'Có mặt', color: 'var(--color-success)', tone: 'success' },
  { key: 'late', label: 'Đi muộn', color: 'var(--color-warning)', tone: 'warning' },
  { key: 'absent', label: 'Vắng mặt', color: 'var(--color-danger)', tone: 'danger' },
  { key: 'excused', label: 'Vắng có phép', color: 'var(--color-info)', tone: 'info' },
]

export const TODAY_SESSION_STATUS_META = {
  saved: { label: 'Hoàn thành', tone: 'success' },
  running: { label: 'Đang diễn ra', tone: 'primary' },
  paused: { label: 'Tạm dừng', tone: 'warning' },
  review: { label: 'Chờ xác nhận', tone: 'warning' },
  ready: { label: 'Sắp bắt đầu', tone: 'neutral' },
}

export function formatCount(value) {
  return viNumber.format(Number(value) || 0)
}

export function formatRatePercent(value) {
  if (value === null || value === undefined || !Number.isFinite(Number(value))) {
    return '—'
  }
  return `${viDecimal.format(Number(value))}%`
}

export function formatSharePercent(part, total) {
  if (!total || total <= 0) return '0,0%'
  return `${viDecimal.format((100 * (Number(part) || 0)) / total)}%`
}

/**
 * Compute SVG coordinates, segmented line paths (breaking across null/no-data days
 * while accurately plotting 0% attendance days), and area fill paths.
 */
export function buildAreaChartGeometry(points = [], { width = 560, height = 200, pad = { top: 14, right: 16, bottom: 28, left: 38 } } = {}) {
  const plotW = Math.max(1, width - pad.left - pad.right)
  const plotH = Math.max(1, height - pad.top - pad.bottom)
  const count = points.length
  const stepX = count > 1 ? plotW / (count - 1) : 0

  const mapped = points.map((pt, index) => {
    const x = count === 1 ? pad.left + plotW / 2 : pad.left + index * stepX
    const hasValue = pt.rate !== null && pt.rate !== undefined && Number.isFinite(Number(pt.rate))
    const clamped = hasValue ? Math.max(0, Math.min(100, Number(pt.rate))) : null
    const y = hasValue ? pad.top + plotH * (1 - clamped / 100) : null
    return { ...pt, index, x, y, hasValue, clamped }
  })

  // Group consecutive points that have valid data into contiguous line/area segments
  const segments = []
  let current = []
  for (const pt of mapped) {
    if (pt.hasValue) {
      current.push(pt)
    } else if (current.length) {
      segments.push(current)
      current = []
    }
  }
  if (current.length) segments.push(current)

  const baselineY = pad.top + plotH
  const linePaths = []
  const areaPaths = []

  for (const seg of segments) {
    if (seg.length === 1) {
      // Single isolated data point: marker renders it cleanly without fake interpolation
      continue
    }
    const lineD = seg
      .map((pt, idx) => `${idx === 0 ? 'M' : 'L'} ${pt.x.toFixed(1)} ${pt.y.toFixed(1)}`)
      .join(' ')
    const first = seg[0]
    const last = seg[seg.length - 1]
    const areaD = `${lineD} L ${last.x.toFixed(1)} ${baselineY.toFixed(1)} L ${first.x.toFixed(1)} ${baselineY.toFixed(1)} Z`
    linePaths.push(lineD)
    areaPaths.push(areaD)
  }

  // Decide which X-axis tick labels to show so 30d stays crisp and uncluttered
  const maxTicks = count <= 7 ? count : 6
  const tickStep = count > maxTicks ? Math.ceil((count - 1) / (maxTicks - 1)) : 1
  const xTicks = mapped.filter((_, idx) => idx === 0 || idx === count - 1 || idx % tickStep === 0)

  const yTicks = [0, 25, 50, 75, 100].map((val) => ({
    value: val,
    label: `${val}%`,
    y: pad.top + plotH * (1 - val / 100),
  }))

  return {
    width,
    height,
    pad,
    baselineY,
    points: mapped,
    dataPoints: mapped.filter((p) => p.hasValue),
    linePaths,
    areaPaths,
    xTicks,
    yTicks,
  }
}

function topRoundedBarPath(x, y, w, h, r) {
  const radius = Math.max(0, Math.min(r, w / 2, h))
  const right = x + w
  const bottom = y + h
  return [
    `M ${x.toFixed(1)} ${bottom.toFixed(1)}`,
    `L ${x.toFixed(1)} ${(y + radius).toFixed(1)}`,
    `Q ${x.toFixed(1)} ${y.toFixed(1)} ${(x + radius).toFixed(1)} ${y.toFixed(1)}`,
    `L ${(right - radius).toFixed(1)} ${y.toFixed(1)}`,
    `Q ${right.toFixed(1)} ${y.toFixed(1)} ${right.toFixed(1)} ${(y + radius).toFixed(1)}`,
    `L ${right.toFixed(1)} ${bottom.toFixed(1)}`,
    'Z',
  ].join(' ')
}

/**
 * Compute SVG vertical bar chart geometry (0%–100%).
 * Clearly separates missing-data buckets (rate === null -> no bar rendered)
 * from genuine 0% attendance buckets (rate === 0 -> crisp 3px baseline cap with tooltip).
 */
export function buildBarChartGeometry(
  points = [],
  { width = 560, height = 200, pad = { top: 14, right: 12, bottom: 28, left: 38 } } = {},
) {
  const plotW = Math.max(1, width - pad.left - pad.right)
  const plotH = Math.max(1, height - pad.top - pad.bottom)
  const baselineY = pad.top + plotH
  const count = points.length
  const slotW = count > 0 ? plotW / count : plotW
  const barWidth =
    count <= 7
      ? Math.min(34, Math.max(14, slotW * 0.48))
      : Math.min(12, Math.max(5, slotW * 0.62))
  const topRadius = Math.min(5, barWidth / 2.2)

  const bars = points.map((pt, index) => {
    const slotX = pad.left + index * slotW
    const cx = slotX + slotW / 2
    const x = cx - barWidth / 2
    const hasValue = pt.rate !== null && pt.rate !== undefined && Number.isFinite(Number(pt.rate))
    const clamped = hasValue ? Math.max(0, Math.min(100, Number(pt.rate))) : null
    const isZero = hasValue && clamped === 0

    let barHeight = 0
    let y = baselineY
    let barPath = null

    if (hasValue) {
      if (isZero) {
        barHeight = 3
        y = baselineY - barHeight
        barPath = topRoundedBarPath(x, y, barWidth, barHeight, 1.5)
      } else {
        barHeight = Math.max(4, (plotH * clamped) / 100)
        y = baselineY - barHeight
        barPath = topRoundedBarPath(x, y, barWidth, barHeight, topRadius)
      }
    }

    return {
      ...pt,
      index,
      slotX,
      slotW,
      cx,
      x,
      y,
      barWidth,
      barHeight,
      hasValue,
      isZero,
      clamped,
      barPath,
    }
  })

  const maxTicks = count <= 7 ? count : 6
  const tickStep = count > maxTicks ? Math.ceil((count - 1) / (maxTicks - 1)) : 1
  const xTicks = bars.filter((_, idx) => idx === 0 || idx === count - 1 || idx % tickStep === 0)

  const yTicks = [0, 25, 50, 75, 100].map((val) => ({
    value: val,
    label: `${val}%`,
    y: pad.top + plotH * (1 - val / 100),
  }))

  return {
    width,
    height,
    pad,
    plotW,
    plotH,
    baselineY,
    barWidth,
    bars,
    dataPoints: bars.filter((b) => b.hasValue),
    xTicks,
    yTicks,
  }
}

/**
 * Compute stroke-dasharray segments for a clean SVG Donut Chart.
 */
export function buildDonutSegments(distribution = {}, { radius = 58 } = {}) {
  const total = Number(distribution.total) || 0
  const circumference = 2 * Math.PI * radius
  let cumulative = 0

  const segments = DISTRIBUTION_SERIES.map((meta) => {
    const count = Math.max(0, Number(distribution[meta.key]) || 0)
    const ratio = total > 0 ? count / total : 0
    const length = ratio * circumference
    const offset = -cumulative
    cumulative += length
    return {
      ...meta,
      count,
      ratio,
      percentLabel: formatSharePercent(count, total),
      dashArray: `${length.toFixed(2)} ${Math.max(0, circumference - length).toFixed(2)}`,
      dashOffset: offset.toFixed(2),
    }
  })

  return { total, circumference, segments }
}

/**
 * Format an ISO timestamp as relative Vietnamese time ("Vừa xong", "5 phút trước", "2 giờ trước", ...).
 */
export function formatRelativeTime(isoValue, nowMs = Date.now()) {
  if (!isoValue) return '—'
  const normalized = /[Z+]|-\d\d:\d\d$/.test(isoValue) ? isoValue : `${isoValue}Z`
  const ts = Date.parse(normalized)
  if (!Number.isFinite(ts)) return isoValue
  const diffSec = Math.max(0, Math.round((nowMs - ts) / 1000))
  if (diffSec < 60) return 'Vừa xong'
  const diffMin = Math.floor(diffSec / 60)
  if (diffMin < 60) return `${diffMin} phút trước`
  const diffHr = Math.floor(diffMin / 60)
  if (diffHr < 24) return `${diffHr} giờ trước`
  const diffDay = Math.floor(diffHr / 24)
  if (diffDay === 1) return 'Hôm qua'
  if (diffDay < 7) return `${diffDay} ngày trước`
  return new Date(ts).toLocaleDateString('vi-VN', { day: '2-digit', month: '2-digit', year: 'numeric' })
}

export function formatTimeOnly(isoValue, offsetMinutes = 420) {
  if (!isoValue) return '—'
  const normalized = /[Z+]|-\d\d:\d\d$/.test(isoValue) ? isoValue : `${isoValue}Z`
  const ts = Date.parse(normalized)
  if (!Number.isFinite(ts)) return '—'
  const shifted = new Date(ts + offsetMinutes * 60 * 1000)
  const hh = String(shifted.getUTCHours()).padStart(2, '0')
  const mm = String(shifted.getUTCMinutes()).padStart(2, '0')
  return `${hh}:${mm}`
}
