import { memo, useEffect, useMemo, useRef, useState } from 'react'
import {
  CameraOff,
  CheckCircle2,
  Minimize2,
  PanelRightClose,
  PanelRightOpen,
  Users,
} from 'lucide-react'
import { boxPosition } from '../../hooks/live-camera.js'
import { classifyFaceOverlay, deoverlapLabelBoxes } from '../../utils/command-center.js'
import { Button, StatusBadge } from '../ui/index.js'
import { LiveRosterSidebar } from './LiveRosterSidebar.jsx'

function drawCornerBrackets(context, x, y, w, h, color, fillTint) {
  const corner = Math.max(12, Math.min(28, Math.round(Math.min(w, h) * 0.24)))
  context.save()
  context.fillStyle = fillTint
  context.fillRect(x, y, w, h)

  context.strokeStyle = color
  context.lineWidth = 2.5
  context.lineCap = 'round'
  context.lineJoin = 'round'
  context.beginPath()

  // Top-left
  context.moveTo(x, y + corner)
  context.lineTo(x, y)
  context.lineTo(x + corner, y)

  // Top-right
  context.moveTo(x + w - corner, y)
  context.lineTo(x + w, y)
  context.lineTo(x + w, y + corner)

  // Bottom-right
  context.moveTo(x + w, y + h - corner)
  context.lineTo(x + w, y + h)
  context.lineTo(x + w - corner, y + h)

  // Bottom-left
  context.moveTo(x + corner, y + h)
  context.lineTo(x, y + h)
  context.lineTo(x, y + h - corner)

  context.stroke()
  context.restore()
}

function drawRoundedRect(context, x, y, width, height, radius) {
  const r = Math.min(radius, width / 2, height / 2)
  context.beginPath()
  context.moveTo(x + r, y)
  context.arcTo(x + width, y, x + width, y + height, r)
  context.arcTo(x + width, y + height, x, y + height, r)
  context.arcTo(x, y + height, x, y, r)
  context.arcTo(x, y, x + width, y, r)
  context.closePath()
}

export const SmartCameraWorkspace = memo(function SmartCameraWorkspace({
  stageRef,
  videoRef,
  stream,
  facing,
  cameraLabel,
  sourceType = 'local',
  remoteDeviceLabel = '',
  remoteStats = null,
  onVideoReady,
  connection,
  latencyMs,
  result,
  participants,
  partition,
  sessionState,
  offset,
  localLabel,
  timeLabel,
  isFullscreen,
  onExitFullscreen,
  successFeedback,
}) {
  const overlayRef = useRef(null)
  const previewRef = useRef(null)
  const [fsRosterOpen, setFsRosterOpen] = useState(false)
  const mirrored = facing === 'user'

  useEffect(() => {
    if (!isFullscreen) setFsRosterOpen(false)
  }, [isFullscreen])

  const participantById = useMemo(
    () => new Map(participants.map((person) => [person.student_id, person])),
    [participants],
  )

  useEffect(() => {
    const box = previewRef.current
    const canvas = overlayRef.current
    if (!box || !canvas) return

    // Camera viewport is always dark (#090D14) in both Academic Navy and Obsidian themes,
    // so bounding boxes and overlay labels always use high-contrast luminous colors.
    const palette = {
      success: {
        stroke: '#4ADE80',
        tint: 'rgba(74, 222, 128, 0.10)',
      },
      info: {
        stroke: '#38BDF8',
        tint: 'rgba(56, 189, 248, 0.10)',
      },
      warning: {
        stroke: '#FBBF24',
        tint: 'rgba(251, 191, 36, 0.09)',
      },
      danger: {
        stroke: '#F87171',
        tint: 'rgba(248, 113, 113, 0.12)',
      },
      neutral: {
        stroke: '#94A3B8',
        tint: 'rgba(148, 163, 184, 0.08)',
      },
    }
    const pillBg = 'rgba(9, 13, 20, 0.88)'
    const pillText = '#F4F4F5'
    const pillSub = '#CBD5E1'

    function render() {
      const width = box.clientWidth
      const height = box.clientHeight
      const pixelRatio = window.devicePixelRatio || 1
      canvas.width = Math.round(width * pixelRatio)
      canvas.height = Math.round(height * pixelRatio)
      const context = canvas.getContext('2d')
      if (!context || !width || !height) return
      context.clearRect(0, 0, canvas.width, canvas.height)
      if (!result?.faces?.length) return

      context.scale(pixelRatio, pixelRatio)

      const prepared = result.faces.map((face) => {
        const rect = boxPosition(
          face.bounding_box,
          result.image_width,
          result.image_height,
          width,
          height,
          mirrored,
        )
        const meta = classifyFaceOverlay(face, participantById)
        const lv = face.liveness
        let boxTone = meta.tone
        let secondaryLine = meta.statusText
        if (lv && lv.status) {
          if (lv.status === 'SUSPECTED_SPOOF') {
            boxTone = 'danger'
            secondaryLine = 'Nghi ngờ giả mạo — cần xác minh trực tiếp'
          } else if (lv.status === 'LIVE_VERIFIED') {
            boxTone = face.status === 'matched' ? 'success' : 'neutral'
            secondaryLine = face.status === 'matched'
              ? `${meta.statusText} · Đã xác minh Liveness`
              : 'Đã xác minh Liveness · Chưa khớp danh tính'
          } else if (lv.status === 'CHALLENGE_REQUIRED') {
            boxTone = 'warning'
            secondaryLine = lv.challenge?.prompt
              ? `Thử thách: ${lv.challenge.prompt}`
              : 'Cần thực hiện thử thách xác minh'
          } else if (lv.status === 'CHECKING' || lv.status === 'INCONCLUSIVE') {
            boxTone = 'warning'
            secondaryLine = lv.guidance || 'Đang xác minh Liveness'
          } else {
            boxTone = 'neutral'
            secondaryLine = lv.guidance || 'Chưa xác định Liveness'
          }
        }
        const colors = palette[boxTone] ?? palette.warning
        const primaryLine = meta.checked ? `✓ ${meta.title}` : meta.title

        context.font = '600 12px "Be Vietnam Pro", system-ui, sans-serif'
        const primaryWidth = context.measureText(primaryLine).width
        context.font = '500 10.5px "Be Vietnam Pro", system-ui, sans-serif'
        const secondaryWidth = context.measureText(secondaryLine).width
        const labelWidth = Math.min(Math.max(primaryWidth, secondaryWidth) + 22, Math.max(120, width - 12))
        const labelHeight = 36
        const left = Math.min(Math.max(6, rect.x), Math.max(6, width - labelWidth - 6))
        const preferredTop = rect.y - labelHeight - 6
        const top = preferredTop >= 6 ? preferredTop : Math.min(height - labelHeight - 6, rect.y + rect.h + 6)

        return {
          rect,
          meta,
          colors,
          primaryLine,
          secondaryLine,
          left,
          top,
          width: labelWidth,
          height: labelHeight,
        }
      })

      for (const item of prepared) {
        drawCornerBrackets(
          context,
          item.rect.x,
          item.rect.y,
          item.rect.w,
          item.rect.h,
          item.colors.stroke,
          item.colors.tint,
        )
      }

      const placedLabels = deoverlapLabelBoxes(prepared, height, 4)
      for (const item of placedLabels) {
        context.save()
        drawRoundedRect(context, item.left, item.top, item.width, item.height, 8)
        context.fillStyle = pillBg
        context.fill()
        context.strokeStyle = item.colors.stroke
        context.lineWidth = 1
        context.stroke()

        // Status indicator dot
        context.fillStyle = item.colors.stroke
        context.beginPath()
        context.arc(item.left + 9, item.top + 12, 3, 0, Math.PI * 2)
        context.fill()

        context.font = '600 12px "Be Vietnam Pro", system-ui, sans-serif'
        context.fillStyle = pillText
        context.fillText(item.primaryLine, item.left + 17, item.top + 16, Math.max(1, item.width - 24))

        context.font = '500 10.5px "Be Vietnam Pro", system-ui, sans-serif'
        context.fillStyle = item.meta.checked ? item.colors.stroke : pillSub
        context.fillText(item.secondaryLine, item.left + 17, item.top + 30, Math.max(1, item.width - 24))
        context.restore()
      }
    }

    const observer = new ResizeObserver(render)
    observer.observe(box)
    render()
    return () => observer.disconnect()
  }, [result, mirrored, participantById])

  const detectedCount = result?.faces?.length ?? 0
  const displayCameraName =
    sourceType === 'remote'
      ? `Camera từ xa${remoteDeviceLabel ? ` · ${remoteDeviceLabel}` : ''}`
      : cameraLabel || (facing === 'user' ? 'Camera trước' : 'Camera sau')

  return (
    <div
      ref={stageRef}
      className={`cc-cmd-camera-stage ${isFullscreen ? 'cc-cmd-camera-stage--fullscreen' : ''}`.trim()}
    >
      <div className="cc-cmd-viewport-wrap">
        <div className="live-preview cc-cmd-viewport" ref={previewRef}>
          <video
            ref={videoRef}
            className={mirrored ? 'live-mirror' : ''}
            autoPlay
            playsInline
            muted
            onLoadedMetadata={onVideoReady}
            aria-label={sourceType === 'remote' ? 'Camera từ xa điểm danh trực tiếp' : 'Camera điểm danh trực tiếp'}
          />
          <canvas ref={overlayRef} aria-hidden="true" />

          {!stream && (
            <div className="live-placeholder">
              <CameraOff size={32} aria-hidden="true" />
              <strong>{sourceType === 'remote' ? 'Chưa có luồng video từ camera từ xa' : 'Camera đang tắt'}</strong>
              <span>
                {sourceType === 'remote'
                  ? 'Bấm Ghép nối QR / Mã kết nối ở thanh điều khiển bên dưới để kết nối điện thoại hoặc thiết bị khác.'
                  : 'Xác nhận đồng ý ở thanh điều khiển bên dưới rồi bấm Bắt đầu, hoặc chọn Xác nhận thủ công.'}
              </span>
            </div>
          )}

          {stream && (
            <div className="cc-cmd-hud-top" aria-label="Thông tin camera trực tiếp">
              <div className="cc-cmd-hud-cluster">
                <span className="cc-cmd-hud-pill cc-cmd-hud-pill--live">
                  <span className="cc-cmd-live-dot" aria-hidden="true" />
                  LIVE
                </span>
                <span className="cc-cmd-hud-pill" title={displayCameraName}>
                  {displayCameraName}
                </span>
                {result && (
                  <span className="cc-cmd-hud-pill">
                    {detectedCount} khuôn mặt
                  </span>
                )}
                {sourceType === 'remote' && remoteStats?.fps !== null && remoteStats?.fps !== undefined && (
                  <span className="cc-cmd-hud-pill cc-cmd-hud-pill--muted">
                    {remoteStats.fps} FPS
                    {remoteStats.rttMs !== null ? ` · RTT ${remoteStats.rttMs}ms` : ''}
                  </span>
                )}
                {connection && (
                  <span className="cc-cmd-hud-pill cc-cmd-hud-pill--muted">
                    {connection}
                    {latencyMs !== null ? ` · ${latencyMs}ms` : ''}
                  </span>
                )}
              </div>

              {isFullscreen && (
                <div className="cc-cmd-hud-cluster">
                  <span className="cc-cmd-hud-pill cc-cmd-hud-pill--success">
                    <Users size={13} aria-hidden="true" />
                    {partition.attendedCount}/{partition.total} ({partition.percent}%)
                  </span>
                  <Button
                    variant="secondary"
                    size="sm"
                    leftIcon={fsRosterOpen ? PanelRightClose : PanelRightOpen}
                    onClick={() => setFsRosterOpen((open) => !open)}
                    title={fsRosterOpen ? 'Ẩn danh sách sinh viên' : 'Mở danh sách sinh viên'}
                  >
                    Danh sách
                  </Button>
                  <Button
                    variant="secondary"
                    size="sm"
                    leftIcon={Minimize2}
                    onClick={onExitFullscreen}
                    title="Thoát chế độ toàn màn hình (Esc)"
                  >
                    Thoát toàn màn hình
                  </Button>
                </div>
              )}
            </div>
          )}

          {!stream && isFullscreen && (
            <div className="cc-cmd-hud-top cc-cmd-hud-top--end">
              <div className="cc-cmd-hud-cluster">
                <span className="cc-cmd-hud-pill cc-cmd-hud-pill--success">
                  <Users size={13} aria-hidden="true" />
                  {partition.attendedCount}/{partition.total} ({partition.percent}%)
                </span>
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={fsRosterOpen ? PanelRightClose : PanelRightOpen}
                  onClick={() => setFsRosterOpen((open) => !open)}
                  title={fsRosterOpen ? 'Ẩn danh sách sinh viên' : 'Mở danh sách sinh viên'}
                >
                  Danh sách
                </Button>
                <Button
                  variant="secondary"
                  size="sm"
                  leftIcon={Minimize2}
                  onClick={onExitFullscreen}
                  title="Thoát chế độ toàn màn hình (Esc)"
                >
                  Thoát toàn màn hình
                </Button>
              </div>
            </div>
          )}

          {successFeedback && (
            <div
              className="cc-cmd-success-banner"
              role="status"
              aria-live="polite"
            >
              <span className="cc-cmd-success-icon" aria-hidden="true">
                <CheckCircle2 size={17} />
              </span>
              <div className="cc-cmd-success-copy">
                <strong>
                  {successFeedback.fullName} · {successFeedback.studentCode}
                </strong>
                <span>
                  {successFeedback.statusLabel}
                  {successFeedback.extraCount > 0 ? ` (+${successFeedback.extraCount} sinh viên khác)` : ''}
                </span>
              </div>
            </div>
          )}
        </div>

        {isFullscreen && fsRosterOpen && (
          <aside className="cc-cmd-fs-drawer" aria-label="Danh sách sinh viên toàn màn hình">
            <LiveRosterSidebar
              partition={partition}
              sessionState={sessionState}
              offset={offset}
              localLabel={localLabel}
              timeLabel={timeLabel}
              compact
            />
          </aside>
        )}
      </div>

      {stream && result?.faces?.length > 0 && !isFullscreen && (
        <div className="live-detections" aria-label="Khuôn mặt trong khung hình" aria-live="polite">
          {result.faces.map((face, index) => {
            const meta = classifyFaceOverlay(face, participantById)
            return (
              <StatusBadge key={`${face.student_id ?? 'u'}-${index}`} tone={meta.tone} size="sm">
                {meta.checked ? `✓ ${meta.title}` : meta.title} · {meta.statusText}
              </StatusBadge>
            )
          })}
        </div>
      )}
    </div>
  )
})
