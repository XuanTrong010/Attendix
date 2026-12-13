import { memo, useState } from 'react'
import { BarChart3, ChevronDown, ChevronUp } from 'lucide-react'
import {
  DASHBOARD_RANGES,
  formatCount,
  formatRatePercent,
} from '../../utils/dashboard-analytics.js'
import { Card, CardBody } from '../ui/index.js'
import { DashboardEmptyState } from './DashboardEmptyState.jsx'

const DEFAULT_VISIBLE = 5

export const ClassAttendanceCard = memo(function ClassAttendanceCard({
  classes = [],
  range = '7d',
  warningThreshold = 75,
}) {
  const [expanded, setExpanded] = useState(false)
  const rangeLabel = DASHBOARD_RANGES.find((r) => r.value === range)?.label ?? '7 ngày'
  const visible = expanded ? classes : classes.slice(0, DEFAULT_VISIBLE)
  const hiddenCount = Math.max(0, classes.length - DEFAULT_VISIBLE)

  return (
    <Card className="cc-dashboard-card cc-analytics-card">
      <div className="cc-analytics-card-head">
        <div>
          <h2 className="cc-analytics-title">Chuyên cần theo lớp</h2>
          <p className="cc-analytics-subtitle">
            Xếp hạng trong {rangeLabel.toLowerCase()} · Cảnh báo &lt; {warningThreshold}%
          </p>
        </div>
      </div>

      <CardBody className="cc-class-body">
        {classes.length > 0 ? (
          <>
            <ul className="cc-class-list" aria-label="Tỷ lệ chuyên cần theo lớp">
              {visible.map((cls) => {
                const width = Math.max(0, Math.min(100, Math.round(Number(cls.rate) || 0)))
                const isLow = Boolean(cls.needs_attention)
                return (
                  <li key={cls.id} className="cc-class-item">
                    <div className="cc-class-top">
                      <div className="cc-class-label">
                        <strong>{cls.name}</strong>
                        <span className="cc-class-code">{cls.code}</span>
                      </div>
                      <strong className={`cc-class-rate ${isLow ? 'cc-class-rate--warn' : ''}`.trim()}>
                        {formatRatePercent(cls.rate)}
                      </strong>
                    </div>

                    <div className="cc-mini-track" aria-hidden="true">
                      <div
                        className={`cc-mini-fill ${isLow ? 'cc-mini-fill--warning' : 'cc-mini-fill--primary'}`}
                        style={{ width: `${width}%` }}
                      />
                    </div>

                    <div className="cc-class-meta">
                      <span>
                        {formatCount(cls.attended)} / {formatCount(cls.eligible)} lượt
                      </span>
                      <span>{formatCount(cls.sessions_count)} buổi</span>
                    </div>
                  </li>
                )
              })}
            </ul>

            {hiddenCount > 0 && (
              <button
                type="button"
                className="cc-expand-btn"
                onClick={() => setExpanded((prev) => !prev)}
                aria-expanded={expanded}
              >
                {expanded ? (
                  <>
                    Thu gọn <ChevronUp size={14} aria-hidden="true" />
                  </>
                ) : (
                  <>
                    Xem thêm ({hiddenCount} lớp) <ChevronDown size={14} aria-hidden="true" />
                  </>
                )}
              </button>
            )}
          </>
        ) : (
          <DashboardEmptyState
            icon={BarChart3}
            title="Chưa có dữ liệu theo lớp"
            description="Xếp hạng chuyên cần theo lớp sẽ xuất hiện khi có buổi điểm danh đã lưu."
          />
        )}
      </CardBody>
    </Card>
  )
})
