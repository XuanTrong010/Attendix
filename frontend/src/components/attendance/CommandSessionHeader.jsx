import { memo, useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import {
  ChevronDown,
  ChevronUp,
  Clock,
  Focus,
  Minimize2,
  ScanFace,
  SlidersHorizontal,
} from 'lucide-react'
import { formatElapsedSeconds } from '../../utils/command-center.js'
import { Badge, Button, buttonClass } from '../ui/index.js'
import { AttendanceStatusBadge } from './index.jsx'

export const SessionTimer = memo(function SessionTimer({ startsAt, serverTime, state }) {
  const clockOffsetRef = useRef(0)
  const localRunStartRef = useRef(null)
  const [elapsed, setElapsed] = useState(0)

  useEffect(() => {
    const parsedServer = Date.parse(serverTime)
    if (Number.isFinite(parsedServer)) {
      clockOffsetRef.current = parsedServer - Date.now()
    }
  }, [serverTime])

  useEffect(() => {
    const parsedStart = Date.parse(startsAt)
    const getSeconds = () => {
      const serverNow = Date.now() + clockOffsetRef.current
      if (Number.isFinite(parsedStart) && serverNow >= parsedStart) {
        return Math.floor((serverNow - parsedStart) / 1000)
      }
      if (localRunStartRef.current === null) {
        localRunStartRef.current = Date.now()
      }
      return Math.floor((Date.now() - localRunStartRef.current) / 1000)
    }

    if (state === 'ready') {
      localRunStartRef.current = null
      setElapsed(0)
      return undefined
    }

    if (state === 'running') {
      if (localRunStartRef.current === null) {
        localRunStartRef.current = Date.now()
      }
      setElapsed(getSeconds())
      const intervalId = window.setInterval(() => {
        setElapsed(getSeconds())
      }, 1000)
      return () => window.clearInterval(intervalId)
    }

    // paused / review / saved: freeze at current computed value (zero background interval)
    if (Number.isFinite(parsedStart)) {
      const serverNow = Date.now() + clockOffsetRef.current
      if (serverNow >= parsedStart && elapsed === 0 && (state === 'paused' || state === 'review')) {
        setElapsed(Math.floor((serverNow - parsedStart) / 1000))
      }
    }
    return undefined
  }, [startsAt, state])

  const label =
    state === 'running'
      ? `Thời lượng phiên đang chạy: ${formatElapsedSeconds(elapsed)}`
      : state === 'paused'
        ? `Phiên tạm dừng tại ${formatElapsedSeconds(elapsed)}`
        : state === 'saved' || state === 'review'
          ? 'Phiên đã kết thúc ghi nhận'
          : 'Phiên sẵn sàng bắt đầu'

  return (
    <span
      className={`cc-cmd-timer ${state === 'running' ? 'cc-cmd-timer--running' : ''}`.trim()}
      title={label}
      aria-label={label}
    >
      <Clock size={13} aria-hidden="true" />
      <span>
        {state === 'saved' || state === 'review' ? 'Đã kết thúc' : formatElapsedSeconds(elapsed)}
      </span>
    </span>
  )
})

export const CommandSessionHeader = memo(function CommandSessionHeader({
  session,
  sessionStartLabel,
  role,
  scopeOpen,
  onToggleScope,
  focusMode,
  onToggleFocus,
  focusButtonRef,
  disabled,
}) {
  return (
    <header className="cc-cmd-header" aria-label="Thanh thông tin phiên điểm danh">
      <div className="cc-cmd-header-info">
        <div className="cc-cmd-header-title">
          <h1>{session.subject}</h1>
          <Badge tone="primary" size="sm">{session.class_code}</Badge>
          <AttendanceStatusBadge status={session.state} kind="session" size="sm" />
        </div>
        <div className="cc-cmd-header-meta">
          <span>Buổi #{session.id}</span>
          <span aria-hidden="true">·</span>
          <span>{sessionStartLabel}</span>
          <span aria-hidden="true">·</span>
          <span>Đi muộn sau {session.late_minutes} phút</span>
        </div>
      </div>

      <div className="cc-cmd-header-actions">
        <SessionTimer
          startsAt={session.starts_at}
          serverTime={session.server_time}
          state={session.state}
        />

        {!focusMode && (
          <Button
            variant="secondary"
            size="sm"
            leftIcon={SlidersHorizontal}
            rightIcon={scopeOpen ? ChevronUp : ChevronDown}
            disabled={disabled || session.state === 'running'}
            aria-expanded={scopeOpen}
            onClick={onToggleScope}
            title="Chọn lớp, môn học hoặc buổi điểm danh khác"
          >
            {scopeOpen ? 'Ẩn chọn buổi' : 'Đổi lớp / buổi'}
          </Button>
        )}

        {!focusMode && role === 'admin' && (
          <Link
            className={buttonClass('secondary', '', 'sm')}
            to="/diem-danh/kiem-thu"
            title="Kiểm thử nhận diện từ ảnh JPEG"
          >
            <ScanFace size={15} aria-hidden="true" />
            <span>Kiểm thử frame</span>
          </Link>
        )}

        <Button
          ref={focusButtonRef}
          variant={focusMode ? 'primary' : 'secondary'}
          size="sm"
          leftIcon={focusMode ? Minimize2 : Focus}
          aria-pressed={focusMode}
          onClick={onToggleFocus}
          title={focusMode ? 'Thoát chế độ tập trung (Esc)' : 'Mở rộng khu vực camera và danh sách sinh viên'}
        >
          {focusMode ? 'Thoát tập trung' : 'Tập trung'}
        </Button>
      </div>
    </header>
  )
})
