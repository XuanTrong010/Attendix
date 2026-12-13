import { memo, useId, useMemo, useState } from 'react'
import { TrendingUp } from 'lucide-react'
import {
  DASHBOARD_RANGES,
  buildAreaChartGeometry,
  formatCount,
  formatRatePercent,
} from '../../utils/dashboard-analytics.js'
import { Card, CardBody } from '../ui/index.js'
import { DashboardEmptyState } from './DashboardEmptyState.jsx'

export const AttendanceTrendCard = memo(function AttendanceTrendCard({
  trend,
  range,
  onRangeChange,
  loading = false,
}) {
  const gradientId = useId()
  const [activeIndex, setActiveIndex] = useState(null)

  const points = trend?.points ?? []
  const geometry = useMemo(() => buildAreaChartGeometry(points), [points])
  const hasAnyData = geometry.dataPoints.length > 0
  const activePoint = activeIndex != null ? geometry.points[activeIndex] : null

  return (
    <Card className="cc-dashboard-card cc-analytics-card">
      <div className="cc-analytics-card-head">
        <div>
          <h2 className="cc-analytics-title">Xu hướng chuyên cần</h2>
          <p className="cc-analytics-subtitle">
            Tỷ lệ có mặt và đi muộn theo các buổi đã xác nhận
          </p>
        </div>
        <div className="cc-range-pills" role="group" aria-label="Chọn khoảng thời gian thống kê">
          {DASHBOARD_RANGES.map((item) => {
            const selected = range === item.value
            return (
              <button
                key={item.value}
                type="button"
                className={`cc-range-pill ${selected ? 'cc-range-pill--active' : ''}`.trim()}
                aria-pressed={selected}
                disabled={loading}
                onClick={() => {
                  setActiveIndex(null)
                  onRangeChange(item.value)
                }}
              >
                {item.label}
              </button>
            )
          })}
        </div>
      </div>

      <CardBody className="cc-trend-body">
        {hasAnyData ? (
          <div className="cc-trend-layout">
            <div className="cc-trend-chart-wrap">
              <svg
                className="cc-trend-svg"
                viewBox={`0 0 ${geometry.width} ${geometry.height}`}
                role="img"
                aria-label={`Biểu đồ xu hướng chuyên cần ${DASHBOARD_RANGES.find((r) => r.value === range)?.label ?? ''}`}
                onMouseLeave={() => setActiveIndex(null)}
              >
                <defs>
                  <linearGradient id={gradientId} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#818CF8" stopOpacity="0.34" />
                    <stop offset="100%" stopColor="#818CF8" stopOpacity="0.02" />
                  </linearGradient>
                </defs>

                {geometry.yTicks.map((tick) => (
                  <g key={tick.value}>
                    <line
                      x1={geometry.pad.left}
                      x2={geometry.width - geometry.pad.right}
                      y1={tick.y}
                      y2={tick.y}
                      className="cc-chart-gridline"
                    />
                    <text
                      x={geometry.pad.left - 8}
                      y={tick.y + 3.5}
                      textAnchor="end"
                      className="cc-chart-axis-text"
                    >
                      {tick.label}
                    </text>
                  </g>
                ))}

                {geometry.areaPaths.map((d, idx) => (
                  <path key={`area-${idx}`} d={d} fill={`url(#${gradientId})`} />
                ))}

                {geometry.linePaths.map((d, idx) => (
                  <path
                    key={`line-${idx}`}
                    d={d}
                    fill="none"
                    stroke="#818CF8"
                    strokeWidth="2.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />
                ))}

                {activePoint?.hasValue && (
                  <line
                    x1={activePoint.x}
                    x2={activePoint.x}
                    y1={geometry.pad.top}
                    y2={geometry.baselineY}
                    className="cc-chart-guide"
                  />
                )}

                {geometry.dataPoints.map((pt) => {
                  const isFocused = activeIndex === pt.index
                  return (
                    <g key={pt.key}>
                      <circle
                        cx={pt.x}
                        cy={pt.y}
                        r={isFocused ? 5.5 : 3.5}
                        className={`cc-trend-marker ${isFocused ? 'cc-trend-marker--active' : ''}`.trim()}
                      />
                      <circle
                        cx={pt.x}
                        cy={pt.y}
                        r="14"
                        fill="transparent"
                        tabIndex={0}
                        role="button"
                        aria-label={`${pt.full_label}: ${formatRatePercent(pt.rate)} (${pt.attended}/${pt.eligible} lượt)`}
                        onMouseEnter={() => setActiveIndex(pt.index)}
                        onFocus={() => setActiveIndex(pt.index)}
                        onBlur={() => setActiveIndex(null)}
                      />
                    </g>
                  )
                })}

                {geometry.xTicks.map((tick) => (
                  <text
                    key={`x-${tick.key}`}
                    x={tick.x}
                    y={geometry.height - 6}
                    textAnchor="middle"
                    className="cc-chart-axis-text"
                  >
                    {tick.label}
                  </text>
                ))}
              </svg>

              {activePoint?.hasValue && (
                <div className="cc-chart-tooltip" role="status" aria-live="polite">
                  <strong>{activePoint.full_label}</strong>
                  <span className="cc-chart-tooltip-rate">{formatRatePercent(activePoint.rate)}</span>
                  <small>
                    {formatCount(activePoint.attended)} / {formatCount(activePoint.eligible)} lượt ·{' '}
                    {activePoint.sessions_count} buổi
                  </small>
                </div>
              )}
            </div>

            <div className="cc-trend-summary" aria-label="Tỷ lệ chuyên cần trung bình">
              <strong className="cc-trend-avg-value">{formatRatePercent(trend?.average_rate)}</strong>
              <span className="cc-trend-avg-label">Trung bình</span>
              <span className="cc-trend-avg-meta">
                {formatCount(trend?.attended)} / {formatCount(trend?.eligible)} lượt
              </span>
              <span className="cc-trend-avg-meta">
                {formatCount(trend?.sessions_count)} buổi đã lưu
              </span>
            </div>
          </div>
        ) : (
          <DashboardEmptyState
            icon={TrendingUp}
            title="Chưa có dữ liệu trong khoảng thời gian này"
            description="Biểu đồ xu hướng chuyên cần sẽ hiển thị khi có buổi điểm danh được xác nhận và lưu."
          />
        )}
      </CardBody>
    </Card>
  )
})
