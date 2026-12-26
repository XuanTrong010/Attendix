import assert from 'node:assert/strict'
import {
  DASHBOARD_RANGES,
  DISTRIBUTION_SERIES,
  TODAY_SESSION_STATUS_META,
  buildAreaChartGeometry,
  buildBarChartGeometry,
  buildDonutSegments,
  formatCount,
  formatRatePercent,
  formatRelativeTime,
  formatSharePercent,
  formatTimeOnly,
} from '../src/utils/dashboard-analytics.js'

// 1. Constants integrity
assert.deepEqual(
  DASHBOARD_RANGES.map((r) => r.value),
  ['7d', '30d', '6m'],
)
assert.deepEqual(
  DISTRIBUTION_SERIES.map((s) => s.key),
  ['present', 'late', 'absent', 'excused'],
)
assert.equal(TODAY_SESSION_STATUS_META.saved.label, 'Hoàn thành')
assert.equal(TODAY_SESSION_STATUS_META.running.label, 'Đang diễn ra')

// 2. Area chart geometry distinguishes null (no data) from genuine 0% attendance
const sample7d = [
  { key: '2026-12-01', label: '01/12', full_label: '01/12/2026', rate: 90.0, attended: 9, eligible: 10, sessions_count: 1 },
  { key: '2026-12-02', label: '02/12', full_label: '02/12/2026', rate: 0.0, attended: 0, eligible: 10, sessions_count: 1 },
  { key: '2026-12-03', label: '03/12', full_label: '03/12/2026', rate: null, attended: 0, eligible: 0, sessions_count: 0 },
  { key: '2026-12-04', label: '04/12', full_label: '04/12/2026', rate: 80.0, attended: 8, eligible: 10, sessions_count: 1 },
  { key: '2026-12-05', label: '05/12', full_label: '05/12/2026', rate: 100.0, attended: 10, eligible: 10, sessions_count: 1 },
  { key: '2026-12-06', label: '06/12', full_label: '06/12/2026', rate: null, attended: 0, eligible: 0, sessions_count: 0 },
  { key: '2026-12-07', label: '07/12', full_label: '07/12/2026', rate: 85.0, attended: 17, eligible: 20, sessions_count: 2 },
]
const geo7 = buildAreaChartGeometry(sample7d)
assert.equal(geo7.points.length, 7)
assert.equal(geo7.dataPoints.length, 5, 'Null days excluded; genuine 0% day included')
assert.equal(geo7.points[1].hasValue, true)
assert.equal(geo7.points[1].y, geo7.baselineY, '0% plots cleanly on baseline')
assert.equal(geo7.points[2].hasValue, false)
assert.equal(geo7.points[2].y, null)
// Segments: [day0, day1], [day3, day4], isolated [day6] -> 2 linePaths & 2 areaPaths
assert.equal(geo7.linePaths.length, 2)
assert.equal(geo7.areaPaths.length, 2)
assert.equal(geo7.xTicks.length, 7)

// 3. 30-day series compresses X-axis ticks cleanly without overcrowding
const sample30d = Array.from({ length: 30 }, (_, idx) => ({
  key: `2026-11-${String(idx + 1).padStart(2, '0')}`,
  label: `${String(idx + 1).padStart(2, '0')}/11`,
  full_label: `${String(idx + 1).padStart(2, '0')}/11/2026`,
  rate: idx % 3 === 0 ? 88.5 : null,
  attended: 8,
  eligible: 9,
  sessions_count: 1,
}))
const geo30 = buildAreaChartGeometry(sample30d)
assert.ok(geo30.xTicks.length <= 7, `Expected <= 7 xTicks for 30d, got ${geo30.xTicks.length}`)
assert.equal(geo30.xTicks[0].index, 0)
assert.equal(geo30.xTicks[geo30.xTicks.length - 1].index, 29)

// 4. Single isolated point produces 1 marker and 0 interpolated segments
const geoSingle = buildAreaChartGeometry([
  { key: '2026-12-07', label: '07/12', full_label: '07/12/2026', rate: 75, attended: 3, eligible: 4, sessions_count: 1 },
])
assert.equal(geoSingle.dataPoints.length, 1)
assert.equal(geoSingle.linePaths.length, 0)

// 4b. Vertical Bar Chart geometry (7d, 30d, 6m) cleanly separates null vs 0%
const barGeo7 = buildBarChartGeometry(sample7d)
assert.equal(barGeo7.bars.length, 7)
assert.equal(barGeo7.dataPoints.length, 5, 'Bar chart excludes null days and keeps 0% day')
assert.equal(barGeo7.bars[1].hasValue, true)
assert.equal(barGeo7.bars[1].isZero, true, '0% day marked as isZero')
assert.equal(barGeo7.bars[1].barHeight, 3, '0% day renders crisp 3px baseline cap')
assert.ok(barGeo7.bars[1].barPath && barGeo7.bars[1].barPath.includes('Q '), '0% bar has top-rounded SVG path')
assert.equal(barGeo7.bars[2].hasValue, false)
assert.equal(barGeo7.bars[2].barPath, null, 'Missing-data day renders NO bar')
assert.ok(barGeo7.bars[4].barHeight > barGeo7.bars[0].barHeight, '100% bar taller than 90% bar')
assert.ok(barGeo7.barWidth >= 14 && barGeo7.barWidth <= 34, `Expected balanced 7d barWidth, got ${barGeo7.barWidth}`)
assert.equal(barGeo7.xTicks.length, 7)

const barGeo30 = buildBarChartGeometry(sample30d)
assert.equal(barGeo30.bars.length, 30)
assert.ok(barGeo30.barWidth >= 5 && barGeo30.barWidth <= 12, `Expected compact 30d barWidth, got ${barGeo30.barWidth}`)
assert.ok(barGeo30.xTicks.length <= 7, `Expected <= 7 xTicks for 30d bars, got ${barGeo30.xTicks.length}`)

const sample6m = Array.from({ length: 6 }, (_, idx) => ({
  key: `2026-0${idx + 1}`,
  label: `T${idx + 1}`,
  full_label: `Tháng ${idx + 1}/2026`,
  rate: idx === 2 ? null : 70 + idx * 5,
  attended: 7,
  eligible: 10,
  sessions_count: 2,
}))
const barGeo6m = buildBarChartGeometry(sample6m)
assert.equal(barGeo6m.bars.length, 6)
assert.equal(barGeo6m.bars[2].barPath, null)
assert.equal(barGeo6m.xTicks.length, 6)

// 5. Donut segments sum cleanly to circumference & handle zero denominator safely
const donut = buildDonutSegments({ present: 70, late: 10, absent: 15, excused: 5, total: 100 }, { radius: 56 })
assert.equal(donut.total, 100)
const sumRatio = donut.segments.reduce((acc, s) => acc + s.ratio, 0)
assert.ok(Math.abs(sumRatio - 1) < 1e-9)
assert.equal(donut.segments[0].count, 70)
assert.equal(donut.segments[3].key, 'excused')

const emptyDonut = buildDonutSegments({ present: 0, late: 0, absent: 0, excused: 0, total: 0 })
assert.equal(emptyDonut.total, 0)
assert.ok(emptyDonut.segments.every((s) => s.ratio === 0 && !Number.isNaN(s.ratio)))

// 6. Formatters
assert.equal(formatRatePercent(null), '—')
assert.equal(formatRatePercent(undefined), '—')
assert.match(formatRatePercent(92.8), /92[,.]8%/)
assert.match(formatSharePercent(0, 0), /0[,.]0%/)
assert.equal(formatCount(1250), '1.250')

const baseNow = Date.parse('2026-12-08T10:00:00Z')
assert.equal(formatRelativeTime('2026-12-08T09:59:30Z', baseNow), 'Vừa xong')
assert.equal(formatRelativeTime('2026-12-08T09:45:00Z', baseNow), '15 phút trước')
assert.equal(formatRelativeTime('2026-12-08T07:00:00Z', baseNow), '3 giờ trước')
assert.equal(formatRelativeTime('2026-12-07T09:00:00Z', baseNow), 'Hôm qua')
assert.equal(formatRelativeTime('2026-12-05T09:00:00Z', baseNow), '3 ngày trước')
assert.equal(formatTimeOnly('2026-12-08T01:30:00Z', 420), '08:30')

console.log('dashboard-analytics.mjs: ALL TESTS PASSED')
