import { memo, useMemo, useState } from 'react'
import { BarChart3 } from 'lucide-react'
import {
  DASHBOARD_RANGES,
  buildBarChartGeometry,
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
  const [activeIndex, setActiveIndex] = useState(null)

  const points = trend?.points ?? []
  const geometry = useMemo(() => buildBarChartGeometry(points), [points])
  const hasAnyData = geometry.dataPoints.length > 0
  const activeBar = activeIndex != null ? geometry.bars[activeIndex] : null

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
                className="cc-trend-svg cc-trend-svg--bars"
                viewBox={`0 0 ${geometry.width} ${geometry.height}`}
                role="img"
                aria-label={`Biểu đồ cột xu hướng chuyên cần ${DASHBOARD_RANGES.find((r) => r.value === range)?.label ?? ''}`}
                onMouseLeave={() => setActiveIndex(null)}
              >
                {geometry.yTicks.map((tick) => (
                  <g key={tick.value}>
                    <line
                      x1={geometry.pad.left}
                      x2={geometry.width - geometry.pad.right}
                      y1={tick.y}
                      y2={tick.y}
                      className={tick.value === 0 ? 'cc-chart-baseline' : 'cc-chart-gridline'}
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

                {geometry.bars.map((bar) => {
                  const isFocused = activeIndex === bar.index
                  if (!bar.hasValue) {
                    return null
                  }
                  return (
                    <g key={bar.key} className="cc-bar-group">
                      {isFocused && (
                        <rect
                          x={bar.slotX + 1}
                          y={geometry.pad.top}
                          width={Math.max(2, bar.slotW - 2)}
                          height={geometry.plotH}
                          rx="4"
                          className="cc-bar-slot-highlight"
                        />
                      )}
                      <path
                        d={bar.barPath}
                        className={[
                          'cc-trend-bar',
                          bar.isZero ? 'cc-trend-bar--zero' : '',
                          isFocused ? 'cc-trend-bar--active' : '',
                        ]
                          .filter(Boolean)
                          .join(' ')}
                      />
                      <rect
                        x={bar.slotX}
                        y={geometry.pad.top}
                        width={bar.slotW}
                        height={geometry.plotH}
                        fill="transparent"
                        className="cc-bar-hit"
                        tabIndex={0}
                        role="button"
                        aria-label={`${bar.full_label}: ${formatRatePercent(bar.rate)} (${formatCount(bar.attended)}/${formatCount(bar.eligible)} lượt)`}
                        onMouseEnter={() => setActiveIndex(bar.index)}
                        onFocus={() => setActiveIndex(bar.index)}
                        onBlur={() => setActiveIndex(null)}
                        onClick={() =>
                          setActiveIndex((prev) => (prev === bar.index ? null : bar.index))
                        }
                      />
                    </g>
                  )
                })}

                {geometry.xTicks.map((tick) => (
                  <text
                    key={`x-${tick.key}`}
                    x={tick.cx}
                    y={geometry.height - 6}
                    textAnchor="middle"
                    className="cc-chart-axis-text"
                  >
                    {tick.label}
                  </text>
                ))}
              </svg>

              {activeBar?.hasValue && (
                <div className="cc-chart-tooltip" role="status" aria-live="polite">
                  <strong>{activeBar.full_label}</strong>
                  <span className="cc-chart-tooltip-rate">{formatRatePercent(activeBar.rate)}</span>
                  <small>
                    {formatCount(activeBar.attended)} / {formatCount(activeBar.eligible)} lượt ·{' '}
                    {formatCount(activeBar.sessions_count)} buổi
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
            icon={BarChart3}
            title="Chưa có dữ liệu trong khoảng thời gian này"
            description="Biểu đồ xu hướng chuyên cần sẽ hiển thị khi có buổi điểm danh được xác nhận và lưu."
          />
        )}
      </CardBody>
    </Card>
  )
})
