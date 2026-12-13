import { memo, useEffect, useId, useRef, useState } from 'react'
import {
  Camera,
  CheckCircle2,
  Focus,
  Maximize2,
  Minimize2,
  Pause,
  Play,
  RefreshCw,
  Settings2,
  Square,
  Users,
  Volume2,
  VolumeX,
} from 'lucide-react'
import { sharedAttendanceAudio } from '../../utils/attendance-sound.js'
import { isHapticSupported } from '../../utils/haptics.js'
import { Button, Checkbox, Switch } from '../ui/index.js'

export const AudioDockControl = memo(function AudioDockControl({
  settings,
  onChange,
  onTest,
  hapticSettings,
  onHapticChange,
}) {
  const [open, setOpen] = useState(false)
  const containerRef = useRef(null)
  const triggerRef = useRef(null)
  const popoverId = useId()
  const volumeId = useId()
  const percent = Math.round(settings.volume * 100)
  const activeSound = settings.enabled && percent > 0
  const hapticSupported = isHapticSupported()
  const tooltip = activeSound
    ? `Âm thanh điểm danh đang bật (${percent}%)`
    : 'Âm thanh điểm danh đang tắt'

  useEffect(() => {
    if (!open) return
    const handlePointerDown = (event) => {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setOpen(false)
      }
    }
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        event.stopPropagation()
        setOpen(false)
        triggerRef.current?.focus()
      }
    }
    document.addEventListener('pointerdown', handlePointerDown)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [open])

  return (
    <div className="cc-audio-control cc-audio-control--dock" ref={containerRef}>
      <button
        ref={triggerRef}
        type="button"
        className={`cc-audio-trigger ${activeSound ? 'cc-audio-trigger--on' : 'cc-audio-trigger--off'}`}
        title={tooltip}
        aria-label={tooltip}
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-controls={open ? popoverId : undefined}
        onClick={() => setOpen((value) => !value)}
      >
        {activeSound ? <Volume2 size={15} aria-hidden="true" /> : <VolumeX size={15} aria-hidden="true" />}
        <span>{activeSound ? `Âm thanh ${percent}%` : 'Tắt tiếng'}</span>
      </button>

      {open && (
        <div
          id={popoverId}
          className="cc-audio-popover cc-audio-popover--up"
          role="dialog"
          aria-label="Cài đặt âm thanh điểm danh"
        >
          <div className="cc-audio-popover-head">
            <strong>Âm thanh điểm danh</strong>
            <span className="cc-audio-popover-spec">Modern Success Chime</span>
          </div>

          <Switch
            label="Phát khi điểm danh thành công"
            checked={settings.enabled}
            onChange={(nextEnabled) => {
              if (nextEnabled) sharedAttendanceAudio.unlock()
              onChange({ ...settings, enabled: nextEnabled })
            }}
          />

          <div className="cc-audio-volume">
            <div className="cc-audio-volume-row">
              <label htmlFor={volumeId}>Âm lượng</label>
              <strong>{percent}%</strong>
            </div>
            <input
              id={volumeId}
              type="range"
              className="cc-audio-slider"
              min={0}
              max={100}
              step={5}
              value={percent}
              aria-label="Âm lượng âm thanh điểm danh"
              aria-valuetext={`${percent}%`}
              onChange={(event) => {
                sharedAttendanceAudio.unlock()
                onChange({ ...settings, volume: Number(event.target.value) / 100 })
              }}
            />
          </div>

          <Button
            type="button"
            variant="secondary"
            size="sm"
            leftIcon={Volume2}
            disabled={!activeSound}
            onClick={onTest}
          >
            Nghe thử âm thanh
          </Button>

          {hapticSupported && hapticSettings && onHapticChange && (
            <div className="cc-audio-haptic-row">
              <Switch
                label="Rung nhẹ khi điểm danh (30ms)"
                checked={hapticSettings.enabled}
                onChange={(nextEnabled) => onHapticChange({ enabled: nextEnabled })}
              />
            </div>
          )}
        </div>
      )}
    </div>
  )
})

export const BottomControlDock = memo(function BottomControlDock({
  sessionState,
  active,
  stream,
  canSwitch,
  facing,
  consent,
  onConsentChange,
  busy,
  onControl,
  onSwitchCamera,
  onRequestFinish,
  onConfigure,
  onJumpToConfirm,
  soundSettings,
  onSoundChange,
  onTestSound,
  hapticSettings,
  onHapticChange,
  focusMode,
  onToggleFocus,
  isFullscreen,
  fullscreenSupported,
  onToggleFullscreen,
  attendedCount,
  totalCount,
  onOpenRosterSheet,
  rosterSheetTriggerRef,
  sourceType = 'local',
}) {
  const canStartRemote = sourceType === 'remote' ? Boolean(stream) : true

  return (
    <section className="cc-cmd-dock" aria-label="Thanh điều khiển phiên điểm danh">
      {active && (!stream || (sourceType === 'remote' && sessionState !== 'running')) && (
        <div className="cc-cmd-dock-consent">
          <Checkbox
            label="Xác nhận khu vực camera chỉ có người đã đồng ý tham gia"
            description="Dùng xác nhận thủ công cho các sinh viên còn lại không sử dụng nhận diện khuôn mặt."
            checked={consent}
            disabled={(sourceType === 'local' && Boolean(stream)) || sessionState === 'running' || busy}
            onChange={(event) => onConsentChange(event.target.checked)}
          />
        </div>
      )}

      <div className="cc-cmd-dock-bar">
        <div className="cc-cmd-dock-group">
          {active && sessionState === 'ready' && (
            <Button
              size="sm"
              leftIcon={Play}
              loading={busy}
              disabled={!consent || !canStartRemote}
              onClick={() => onControl('start')}
              title={
                !canStartRemote
                  ? 'Hãy kết nối và bật camera từ xa trước khi bắt đầu nhận diện'
                  : consent
                    ? 'Bắt đầu nhận diện khuôn mặt'
                    : 'Hãy đánh dấu xác nhận đồng ý trước khi bắt đầu'
              }
            >
              Bắt đầu điểm danh
            </Button>
          )}

          {active && sessionState === 'paused' && (
            <Button
              size="sm"
              leftIcon={Play}
              loading={busy}
              disabled={!consent || !canStartRemote}
              onClick={() => onControl('resume')}
              title="Tiếp tục phiên điểm danh trực tiếp"
            >
              Tiếp tục
            </Button>
          )}

          {active && sessionState === 'running' && !stream && sourceType === 'local' && (
            <Button
              size="sm"
              leftIcon={Camera}
              loading={busy}
              disabled={!consent}
              onClick={() => onControl('start')}
              title="Mở lại luồng camera trực tiếp"
            >
              Mở lại camera
            </Button>
          )}

          {active && sessionState === 'running' && (
            <Button
              variant="secondary"
              size="sm"
              leftIcon={Pause}
              disabled={busy}
              onClick={() => onControl('pause')}
              title="Tạm dừng nhận diện camera"
            >
              Tạm dừng
            </Button>
          )}

          {active && sourceType === 'local' && stream && canSwitch && (
            <Button
              variant="secondary"
              size="sm"
              leftIcon={RefreshCw}
              disabled={busy}
              onClick={onSwitchCamera || (() => onControl('start', facing === 'user' ? 'environment' : 'user'))}
              title="Chuyển đổi giữa camera trước và camera sau"
            >
              Đổi camera
            </Button>
          )}

          {active && sessionState === 'ready' && (
            <Button
              variant="secondary"
              size="sm"
              leftIcon={Settings2}
              disabled={busy}
              onClick={onConfigure}
              title="Chỉnh giờ bắt đầu, thời gian đi muộn và cửa sổ nhận diện"
            >
              Cấu hình
            </Button>
          )}

          {sessionState === 'review' && (
            <Button
              size="sm"
              leftIcon={CheckCircle2}
              onClick={onJumpToConfirm}
              title="Chuyển xuống bảng rà soát và lưu điểm danh chính thức"
            >
              Xác nhận điểm danh
            </Button>
          )}
        </div>

        <div className="cc-cmd-dock-group cc-cmd-dock-group--utility">
          <Button
            ref={rosterSheetTriggerRef}
            variant="secondary"
            size="sm"
            leftIcon={Users}
            className="cc-cmd-mobile-roster-btn"
            onClick={onOpenRosterSheet}
            title="Mở bảng danh sách sinh viên dạng Bottom Sheet"
          >
            Danh sách ({attendedCount}/{totalCount})
          </Button>

          <AudioDockControl
            settings={soundSettings}
            onChange={onSoundChange}
            onTest={onTestSound}
            hapticSettings={hapticSettings}
            onHapticChange={onHapticChange}
          />

          <Button
            variant="secondary"
            size="sm"
            leftIcon={focusMode ? Minimize2 : Focus}
            aria-pressed={focusMode}
            onClick={onToggleFocus}
            title={focusMode ? 'Thoát chế độ tập trung (Esc)' : 'Ẩn thanh điều hướng để mở rộng camera'}
          >
            {focusMode ? 'Thoát tập trung' : 'Tập trung'}
          </Button>

          <Button
            variant="secondary"
            size="sm"
            leftIcon={isFullscreen ? Minimize2 : Maximize2}
            disabled={!fullscreenSupported}
            aria-pressed={isFullscreen}
            onClick={onToggleFullscreen}
            title={
              fullscreenSupported
                ? isFullscreen
                  ? 'Thoát chế độ toàn màn hình'
                  : 'Mở khung camera toàn màn hình'
                : 'Trình duyệt hiện tại không hỗ trợ chế độ toàn màn hình'
            }
          >
            {isFullscreen ? 'Thu nhỏ' : 'Toàn màn hình'}
          </Button>

          {active && (
            <Button
              variant={sessionState === 'ready' ? 'secondary' : 'danger'}
              size="sm"
              leftIcon={Square}
              disabled={busy}
              onClick={sessionState === 'ready' ? () => onControl('finish') : onRequestFinish}
              title={
                sessionState === 'ready'
                  ? 'Chuyển sang điểm danh thủ công không cần camera'
                  : 'Kết thúc nhận diện camera để rà soát và lưu kết quả chính thức'
              }
            >
              {sessionState === 'ready' ? 'Xác nhận thủ công' : 'Kết thúc phiên'}
            </Button>
          )}
        </div>
      </div>
    </section>
  )
})
