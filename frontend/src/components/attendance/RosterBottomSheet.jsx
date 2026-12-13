import { memo, useEffect, useRef, useState } from 'react'
import { Maximize2, Minimize2, X } from 'lucide-react'
import { IconButton } from '../ui/index.js'
import { LiveRosterSidebar } from './LiveRosterSidebar.jsx'

export const RosterBottomSheet = memo(function RosterBottomSheet({
  open,
  onClose,
  returnFocusRef,
  partition,
  sessionState,
  offset,
  localLabel,
  timeLabel,
}) {
  const [expanded, setExpanded] = useState(false)
  const closeButtonRef = useRef(null)

  useEffect(() => {
    if (!open) {
      setExpanded(false)
      return
    }
    window.requestAnimationFrame(() => closeButtonRef.current?.focus())
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        event.stopPropagation()
        onClose()
        window.requestAnimationFrame(() => returnFocusRef?.current?.focus())
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [open, onClose, returnFocusRef])

  if (!open) return null

  return (
    <div
      className="cc-sheet-backdrop"
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onClose()
          window.requestAnimationFrame(() => returnFocusRef?.current?.focus())
        }
      }}
    >
      <div
        className={`cc-sheet ${expanded ? 'cc-sheet--full' : 'cc-sheet--half'}`.trim()}
        role="dialog"
        aria-modal="true"
        aria-label="Danh sách sinh viên điểm danh"
      >
        <div className="cc-sheet-topbar">
          <span className="cc-sheet-handle" aria-hidden="true" />
          <div className="cc-sheet-controls">
            <span className="cc-sheet-summary">
              {partition.attendedCount}/{partition.total} đã điểm danh ({partition.percent}%)
            </span>
            <div className="cc-sheet-actions">
              <IconButton
                icon={expanded ? Minimize2 : Maximize2}
                label={expanded ? 'Thu gọn danh sách' : 'Mở rộng toàn màn hình danh sách'}
                size="sm"
                onClick={() => setExpanded((value) => !value)}
              />
              <IconButton
                ref={closeButtonRef}
                icon={X}
                label="Đóng danh sách sinh viên"
                size="sm"
                onClick={() => {
                  onClose()
                  window.requestAnimationFrame(() => returnFocusRef?.current?.focus())
                }}
              />
            </div>
          </div>
        </div>

        <div className="cc-sheet-body">
          <LiveRosterSidebar
            partition={partition}
            sessionState={sessionState}
            offset={offset}
            localLabel={localLabel}
            timeLabel={timeLabel}
            compact
          />
        </div>
      </div>
    </div>
  )
})
