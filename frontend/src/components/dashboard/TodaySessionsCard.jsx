import { memo } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, CalendarCheck, Camera, Clock } from 'lucide-react'
import {
  TODAY_SESSION_STATUS_META,
  formatCount,
  formatTimeOnly,
} from '../../utils/dashboard-analytics.js'
import { Card, CardBody, buttonClass } from '../ui/index.js'
import { DashboardEmptyState } from './DashboardEmptyState.jsx'

export const TodaySessionsCard = memo(function TodaySessionsCard({
  sessions = [],
  offsetMinutes = 420,
}) {
  return (
    <Card className="cc-dashboard-card cc-analytics-card">
      <div className="cc-analytics-card-head">
        <div>
          <h2 className="cc-analytics-title">Phiên điểm danh hôm nay</h2>
          <p className="cc-analytics-subtitle">
            {sessions.length > 0
              ? `${formatCount(sessions.length)} buổi trong ngày hôm nay`
              : 'Lịch điểm danh trong ngày'}
          </p>
        </div>
        {sessions.length > 0 && (
          <Link className="cc-analytics-link" to="/lich-su">
            Lịch sử <ArrowRight size={13} aria-hidden="true" />
          </Link>
        )}
      </div>

      <CardBody className="cc-today-body">
        {sessions.length > 0 ? (
          <ul className="cc-today-list" aria-label="Danh sách phiên điểm danh hôm nay">
            {sessions.map((session) => {
              const meta = TODAY_SESSION_STATUS_META[session.state] || TODAY_SESSION_STATUS_META.ready
              const pct = Math.max(0, Math.min(100, Math.round(Number(session.progress_percent) || 0)))
              const fillTone =
                session.state === 'saved'
                  ? 'success'
                  : session.state === 'review' || session.state === 'paused'
                    ? 'warning'
                    : 'primary'
              return (
                <li key={session.id}>
                  <Link className="cc-today-item" to={`/diem-danh?buoi=${session.id}`}>
                    <div className="cc-today-top">
                      <strong className="cc-today-subject">{session.subject}</strong>
                      <span className={`cc-status-pill cc-status-pill--${meta.tone}`}>
                        {meta.label}
                      </span>
                    </div>

                    <div className="cc-today-meta">
                      <span className="cc-today-class">{session.class_code}</span>
                      <span className="cc-today-sep" aria-hidden="true">·</span>
                      <span className="cc-today-time">
                        <Clock size={12} aria-hidden="true" />
                        {formatTimeOnly(session.starts_at, offsetMinutes)}
                      </span>
                      <span className="cc-today-counts">
                        {formatCount(session.confirmed_count)}/{formatCount(session.total_students)} SV
                      </span>
                    </div>

                    <div className="cc-today-progress-row">
                      <div className="cc-mini-track" aria-hidden="true">
                        <div
                          className={`cc-mini-fill cc-mini-fill--${fillTone}`}
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                      <span className="cc-today-pct">{pct}%</span>
                    </div>
                  </Link>
                </li>
              )
            })}
          </ul>
        ) : (
          <DashboardEmptyState
            icon={CalendarCheck}
            title="Không có phiên điểm danh hôm nay"
            description="Các buổi học tạo trong ngày hôm nay sẽ xuất hiện tại đây."
            action={
              <Link to="/diem-danh" className={buttonClass('secondary', '', 'sm')}>
                <Camera size={14} aria-hidden="true" /> Mở điểm danh
              </Link>
            }
          />
        )}
      </CardBody>
    </Card>
  )
})
