import { memo, useMemo, useState } from 'react'
import { PieChart } from 'lucide-react'
import {
  buildDonutSegments,
  formatCount,
  formatRatePercent,
} from '../../utils/dashboard-analytics.js'
import { Card, CardBody } from '../ui/index.js'
import { DashboardEmptyState } from './DashboardEmptyState.jsx'

export const AttendanceDistributionCard = memo(function AttendanceDistributionCard({
  distribution,
}) {
  const [activeKey, setActiveKey] = useState(null)
  const radius = 56
  const strokeWidth = 16
  const size = 148
  const center = size / 2

  const donut = useMemo(() => buildDonutSegments(distribution, { radius }), [distribution])
  const activeSegment = donut.segments.find((s) => s.key === activeKey) || null

  return (
    <Card className="cc-dashboard-card cc-analytics-card">
      <div className="cc-analytics-card-head">
        <div>
          <h2 className="cc-analytics-title">Tình hình điểm danh</h2>
          <p className="cc-analytics-subtitle">
            Phân bố trạng thái đã xác nhận chính thức
          </p>
        </div>
      </div>

      <CardBody className="cc-dist-body">
        {donut.total > 0 ? (
          <div className="cc-dist-layout">
            <div className="cc-donut-wrap">
              <svg
                className="cc-donut-svg"
                viewBox={`0 0 ${size} ${size}`}
                role="img"
                aria-label={`Biểu đồ tình hình điểm danh: ${formatRatePercent(distribution?.attendance_rate)} có mặt và đi muộn`}
              >
                <circle
                  cx={center}
                  cy={center}
                  r={radius}
                  fill="none"
                  stroke="var(--chart-track, #E2E8F0)"
                  strokeWidth={strokeWidth}
                />
                {donut.segments.map((seg) => {
                  if (seg.count <= 0) return null
                  const isFocused = activeKey === seg.key
                  return (
                    <circle
                      key={seg.key}
                      cx={center}
                      cy={center}
                      r={radius}
                      fill="none"
                      stroke={seg.color}
                      strokeWidth={isFocused ? strokeWidth + 3 : strokeWidth}
                      strokeDasharray={seg.dashArray}
                      strokeDashoffset={seg.dashOffset}
                      transform={`rotate(-90 ${center} ${center})`}
                      className="cc-donut-segment"
                      onMouseEnter={() => setActiveKey(seg.key)}
                      onMouseLeave={() => setActiveKey(null)}
                    />
                  )
                })}
              </svg>

              <div className="cc-donut-center" aria-live="polite">
                {activeSegment ? (
                  <>
                    <strong className="cc-donut-center-value">{activeSegment.percentLabel}</strong>
                    <span className="cc-donut-center-label">{activeSegment.label}</span>
                    <small className="cc-donut-center-count">{formatCount(activeSegment.count)} lượt</small>
                  </>
                ) : (
                  <>
                    <strong className="cc-donut-center-value">
                      {formatRatePercent(distribution?.attendance_rate)}
                    </strong>
                    <span className="cc-donut-center-label">Có mặt &amp; muộn</span>
                    <small className="cc-donut-center-count">{formatCount(donut.total)} lượt</small>
                  </>
                )}
              </div>
            </div>

            <ul className="cc-dist-legend" aria-label="Chú giải trạng thái điểm danh">
              {donut.segments.map((seg) => {
                const isFocused = activeKey === seg.key
                return (
                  <li key={seg.key}>
                    <button
                      type="button"
                      className={`cc-dist-legend-row ${isFocused ? 'cc-dist-legend-row--active' : ''}`.trim()}
                      onMouseEnter={() => setActiveKey(seg.key)}
                      onMouseLeave={() => setActiveKey(null)}
                      onFocus={() => setActiveKey(seg.key)}
                      onBlur={() => setActiveKey(null)}
                      aria-label={`${seg.label}: ${seg.percentLabel} (${formatCount(seg.count)} lượt)`}
                    >
                      <span className="cc-dist-legend-left">
                        <span className="cc-dist-dot" style={{ backgroundColor: seg.color }} aria-hidden="true" />
                        <span className="cc-dist-name">{seg.label}</span>
                      </span>
                      <span className="cc-dist-legend-right">
                        <strong>{seg.percentLabel}</strong>
                        <small>{formatCount(seg.count)}</small>
                      </span>
                    </button>
                  </li>
                )
              })}
            </ul>
          </div>
        ) : (
          <DashboardEmptyState
            icon={PieChart}
            title="Chưa có lượt điểm danh"
            description="Dữ liệu phân bố sẽ hiển thị sau khi giảng viên xác nhận kết quả điểm danh."
          />
        )}
      </CardBody>
    </Card>
  )
})
