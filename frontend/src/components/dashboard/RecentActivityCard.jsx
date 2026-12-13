import { memo } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity,
  CheckCircle2,
  Clock,
  RotateCcw,
  ScanFace,
  SlidersHorizontal,
  Trash2,
  UserCheck,
  UserPlus,
} from 'lucide-react'
import { formatRelativeTime } from '../../utils/dashboard-analytics.js'
import { Card, CardBody } from '../ui/index.js'
import { DashboardEmptyState } from './DashboardEmptyState.jsx'

const KIND_ICON = {
  session_saved: CheckCircle2,
  attendance_change: SlidersHorizontal,
  student_created: UserPlus,
  student_deleted: Trash2,
  student_restored: RotateCcw,
  join_request: UserCheck,
  face_review: ScanFace,
}

export const RecentActivityCard = memo(function RecentActivityCard({
  activities = [],
}) {
  const items = activities.slice(0, 5)

  return (
    <Card className="cc-dashboard-card cc-analytics-card">
      <div className="cc-analytics-card-head">
        <div>
          <h2 className="cc-analytics-title">Hoạt động gần đây</h2>
          <p className="cc-analytics-subtitle">
            Cập nhật mới nhất từ hệ thống điểm danh
          </p>
        </div>
      </div>

      <CardBody className="cc-activity-body">
        {items.length > 0 ? (
          <ul className="cc-activity-list" aria-label="Hoạt động gần đây">
            {items.map((item) => {
              const Icon = KIND_ICON[item.kind] || Clock
              const tone = item.tone || 'primary'
              const content = (
                <>
                  <span className={`cc-activity-icon cc-activity-icon--${tone}`} aria-hidden="true">
                    <Icon size={15} />
                  </span>
                  <div className="cc-activity-copy">
                    <div className="cc-activity-top">
                      <strong className="cc-activity-title">{item.title}</strong>
                      <span className="cc-activity-time">{formatRelativeTime(item.occurred_at)}</span>
                    </div>
                    {item.description && (
                      <p className="cc-activity-desc">{item.description}</p>
                    )}
                  </div>
                </>
              )

              return (
                <li key={item.id}>
                  {item.link ? (
                    <Link className="cc-activity-item cc-activity-item--link" to={item.link}>
                      {content}
                    </Link>
                  ) : (
                    <div className="cc-activity-item">{content}</div>
                  )}
                </li>
              )
            })}
          </ul>
        ) : (
          <DashboardEmptyState
            icon={Activity}
            title="Chưa có hoạt động gần đây"
            description="Các thay đổi điểm danh, lớp học và sinh viên mới sẽ được ghi nhận tại đây."
          />
        )}
      </CardBody>
    </Card>
  )
})
