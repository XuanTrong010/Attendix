import { Camera, CameraOff, LoaderCircle, Wifi, WifiOff, AlertTriangle } from 'lucide-react'
import { Avatar, Card, CardBody, CardHeader, StatusBadge } from '../ui/index.js'

const attendanceStatusMap = {
  present: { tone: 'success', label: 'Có mặt' },
  late: { tone: 'warning', label: 'Đi muộn' },
  absent: { tone: 'danger', label: 'Vắng mặt' },
  excused: { tone: 'primary', label: 'Vắng có phép' },
  pending: { tone: 'neutral', label: 'Chưa ghi nhận' },
}

const sessionStateMap = {
  ready: { tone: 'neutral', label: 'Sẵn sàng' },
  running: { tone: 'primary', label: 'Đang điểm danh' },
  paused: { tone: 'warning', label: 'Tạm dừng' },
  review: { tone: 'warning', label: 'Chờ xác nhận' },
  saved: { tone: 'success', label: 'Đã lưu' },
}

export function AttendanceStatusBadge({ status, kind = 'record', size = 'md', className = '' }) {
  const dictionary = kind === 'session' ? sessionStateMap : attendanceStatusMap
  const entry = dictionary[status] ?? { tone: 'neutral', label: status || 'Không xác định' }
  return (
    <StatusBadge tone={entry.tone} size={size} className={className}>
      {entry.label}
    </StatusBadge>
  )
}

export function StudentAvatar({
  name,
  code,
  subtitle,
  src,
  size = 'md',
  tone = 'primary',
  className = '',
}) {
  const meta = subtitle ?? code
  return (
    <div className={`ds-student-avatar ${className}`.trim()}>
      <Avatar name={name} src={src} size={size} tone={tone} />
      <div className="ds-student-avatar-info">
        <strong className="ds-student-avatar-name">{name}</strong>
        {meta && <span className="ds-student-avatar-meta">{meta}</span>}
      </div>
    </div>
  )
}

const percentFormatter = new Intl.NumberFormat('vi-VN', { style: 'percent', maximumFractionDigits: 1 })

export function AttendanceSummaryCard({
  title = 'Tóm tắt điểm danh',
  description,
  total,
  present = 0,
  late = 0,
  absent = 0,
  excused = 0,
  pending = 0,
  recognized,
  headerAction,
  className = '',
}) {
  const computedTotal = total ?? (present + late + absent + excused + pending)
  const eligible = present + late + absent
  const attended = present + late
  const ratio = eligible > 0 ? attended / eligible : null
  const barTone = ratio === null ? 'neutral' : ratio >= 0.8 ? 'success' : ratio >= 0.6 ? 'warning' : 'danger'

  const items = [
    { key: 'total', label: 'Sĩ số', value: computedTotal, tone: 'neutral' },
    ...(recognized !== undefined ? [{ key: 'recognized', label: 'Đã nhận diện', value: recognized, tone: 'primary' }] : []),
    { key: 'present', label: 'Có mặt', value: present, tone: 'success' },
    { key: 'late', label: 'Đi muộn', value: late, tone: 'warning' },
    { key: 'absent', label: 'Vắng mặt', value: absent, tone: 'danger' },
    { key: 'excused', label: 'Vắng có phép', value: excused, tone: 'primary' },
    ...(pending > 0 ? [{ key: 'pending', label: 'Chưa ghi nhận', value: pending, tone: 'neutral' }] : []),
  ]

  return (
    <Card className={`ds-attendance-summary ${className}`.trim()}>
      <CardHeader title={title} description={description} action={headerAction} />
      <CardBody>
        <div className="ds-summary-rate">
          <div className="ds-summary-rate-head">
            <span>Tỷ lệ chuyên cần (có mặt + đi muộn / đủ điều kiện)</span>
            <strong>{ratio === null ? '—' : percentFormatter.format(ratio)}</strong>
          </div>
          <div className="ds-progress-track" aria-hidden="true">
            <div
              className={`ds-progress-fill ds-progress-fill--${barTone}`}
              style={{ width: `${ratio === null ? 0 : Math.min(100, Math.round(ratio * 100))}%` }}
            />
          </div>
        </div>
        <dl className="ds-summary-grid">
          {items.map((item) => (
            <div key={item.key} className={`ds-summary-cell ds-summary-cell--${item.tone}`}>
              <dt>{item.label}</dt>
              <dd>{item.value}</dd>
            </div>
          ))}
        </dl>
      </CardBody>
    </Card>
  )
}

const cameraStateMap = {
  idle: { tone: 'neutral', icon: CameraOff, label: 'Camera đang tắt' },
  connecting: { tone: 'info', icon: LoaderCircle, label: 'Đang kết nối AI', spin: true },
  active: { tone: 'success', icon: Camera, label: 'Camera đang hoạt động' },
  reconnecting: { tone: 'warning', icon: Wifi, label: 'Đang kết nối lại' },
  offline: { tone: 'danger', icon: WifiOff, label: 'Mất kết nối mạng' },
  error: { tone: 'danger', icon: AlertTriangle, label: 'Lỗi camera' },
}

export function CameraStatusIndicator({ state = 'idle', label, detail, className = '' }) {
  const config = cameraStateMap[state] ?? cameraStateMap.idle
  const Icon = config.icon
  return (
    <span className={`ds-camera-indicator ds-camera-indicator--${config.tone} ${className}`.trim()} role="status">
      <span className="ds-camera-dot" aria-hidden="true" />
      <Icon size={15} className={config.spin ? 'ds-spin' : undefined} aria-hidden="true" />
      <span className="ds-camera-label">{label ?? config.label}</span>
      {detail && <span className="ds-camera-detail">· {detail}</span>}
    </span>
  )
}
