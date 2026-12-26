import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Download } from 'lucide-react'
import { api } from '../api.js'
import { useLiveCamera } from '../hooks/live-camera.js'
import { useAction } from '../hooks/remote.js'
import { useRemoteVisionReceiver } from '../hooks/use-remote-vision.js'
import {
  createAttendanceChimeDeduper,
  loadSoundSettings,
  saveSoundSettings,
  sharedAttendanceAudio,
} from '../utils/attendance-sound.js'
import { normalizeSearchText, partitionRoster } from '../utils/command-center.js'
import { loadHapticSettings, saveHapticSettings, triggerSuccessHaptic } from '../utils/haptics.js'
import { useFocusMode } from './layout/index.js'
import { BottomControlDock } from './attendance/BottomControlDock.jsx'
import { CameraSourceSelector } from './attendance/CameraSourceSelector.jsx'
import { CommandSessionHeader } from './attendance/CommandSessionHeader.jsx'
import { LivenessShieldBar } from './attendance/LivenessShieldBar.jsx'
import { LiveProgressBar } from './attendance/LiveProgressBar.jsx'
import { LiveRosterSidebar } from './attendance/LiveRosterSidebar.jsx'
import { RosterBottomSheet } from './attendance/RosterBottomSheet.jsx'
import { SmartCameraWorkspace } from './attendance/SmartCameraWorkspace.jsx'
import {
  AttendanceStatusBadge,
  StudentAvatar,
} from './attendance/index.jsx'
import {
  Alert,
  Button,
  Card,
  CardBody,
  CardHeader,
  ConfirmDialog,
  EmptyState,
  ErrorState,
  FilterBar,
  SearchInput,
  Select,
  Table,
  useToast,
} from './ui/index.js'

export const statusLabels = {
  pending: 'Chưa ghi nhận',
  present: 'Có mặt',
  late: 'Đi muộn',
  absent: 'Vắng mặt',
  excused: 'Vắng có phép',
}

export const stateLabels = {
  ready: 'Sẵn sàng',
  running: 'Đang điểm danh',
  paused: 'Tạm dừng',
  review: 'Chờ xác nhận',
  saved: 'Đã lưu',
}

const officialStatuses = Object.keys(statusLabels).slice(1)

export function offsetLabel(offset) {
  const absolute = Math.abs(offset)
  return `${offset < 0 ? '-' : '+'}${String(Math.floor(absolute / 60)).padStart(2, '0')}:${String(absolute % 60).padStart(2, '0')}`
}

export function localInput(value, offset) {
  return new Date(new Date(value).getTime() + offset * 60_000).toISOString().slice(0, 19)
}

export function localLabel(value, offset) {
  const date = new Date(new Date(value).getTime() + offset * 60_000)
  return new Intl.DateTimeFormat('vi-VN', { timeZone: 'UTC', dateStyle: 'short', timeStyle: 'short' }).format(date)
}

function timeLabel(value, offset) {
  const date = new Date(new Date(value).getTime() + offset * 60_000)
  return new Intl.DateTimeFormat('vi-VN', { timeZone: 'UTC', hour: '2-digit', minute: '2-digit' }).format(date)
}

export async function downloadAttendance(id) {
  const blob = await api(`/attendance/sessions/${id}/csv`, { blob: true })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `diem-danh-${id}.csv`
  link.click()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function Results({ session, offset, draft, setDraft, onUpdate, onUnlockAudio, onConfirmedSave, containerRef }) {
  const toast = useToast()
  const editable = ['review', 'saved'].includes(session.state)
  const [term, setTerm] = useState('')
  const [filter, setFilter] = useState('')
  const [bulk, setBulk] = useState('')
  const [confirmation, setConfirmation] = useState(null)
  const { busy, error, run, clearError } = useAction()

  const valueFor = (person) => draft[person.student_id] || person.official || person.proposal

  const pending = useMemo(
    () => session.participants.filter((person) => (draft[person.student_id] || person.official || person.proposal) === 'pending'),
    [session.participants, draft],
  )

  const relevant = useMemo(() => {
    const query = normalizeSearchText(term.trim())
    return session.participants.filter((person) => {
      const currentStatus = draft[person.student_id] || person.official || person.proposal
      const matchesFilter = !filter || currentStatus === filter
      const matchesTerm = !query || normalizeSearchText(`${person.full_name} ${person.student_code}`).includes(query)
      return matchesFilter && matchesTerm
    })
  }, [session.participants, draft, filter, term])

  const path = `/attendance/sessions/${session.id}/results`

  function save() {
    onUnlockAudio?.()
    run(
      () =>
        api(path, {
          method: 'PUT',
          body: {
            revision: session.revision,
            results: session.participants.map((person) => ({ student_id: person.student_id, status: valueFor(person) })),
          },
        }),
      (saved) => {
        setDraft({})
        setConfirmation(null)
        onUpdate(saved)
        onConfirmedSave?.(saved)
        toast.success('Đã lưu kết quả điểm danh chính thức.', 'Lưu thành công')
      },
    )
  }

  return (
    <div ref={containerRef} className="cc-cmd-results-anchor">
      <Card>
        <CardHeader
          title="Rà soát & Xác nhận điểm danh"
          description={
            editable
              ? 'Rà soát và xác nhận từng trạng thái sinh viên trước khi lưu chính thức.'
              : 'Đề xuất điểm danh tự động cập nhật khi AI nhận diện ổn định (cần 3 frame khớp).'
          }
          action={
            editable && session.state === 'saved' && (
              <Button
                variant="secondary"
                size="sm"
                leftIcon={Download}
                loading={busy}
                onClick={() =>
                  run(
                    () => downloadAttendance(session.id),
                    () => toast.success('Đã xuất tệp CSV điểm danh.'),
                  )
                }
              >
                Xuất CSV
              </Button>
            )
          }
        />

        <CardBody className="edit-form">
          <Alert tone="info">
            Hệ thống kết hợp nhận diện 3 frame và Hybrid Liveness Lite để giảm nguy cơ giả mạo ảnh/màn hình. Giảng viên luôn là người xác nhận cuối cùng và có thể đối chiếu thủ công khi cần.
          </Alert>

          <FilterBar
            hasActiveFilters={Boolean(term || filter)}
            onReset={() => {
              setTerm('')
              setFilter('')
            }}
          >
            <SearchInput
              label="Tìm sinh viên trong buổi"
              placeholder="Tìm theo tên hoặc mã sinh viên…"
              value={term}
              onChange={(event) => setTerm(event.target.value)}
              onClear={() => setTerm('')}
            />
            <Select
              label="Lọc trạng thái"
              showLabel={false}
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
              placeholder="Tất cả trạng thái"
              options={Object.entries(statusLabels).map(([value, label]) => ({ value, label }))}
            />
          </FilterBar>

          {editable && pending.length > 0 && (
            <div className="cc-bulk-bar" role="status">
              <span className="ds-field-label">Còn {pending.length} sinh viên chưa ghi nhận cần xác minh.</span>
              <div className="cc-bulk-bar-actions">
                <Select
                  label="Trạng thái hàng loạt"
                  showLabel={false}
                  value={bulk}
                  onChange={(event) => setBulk(event.target.value)}
                  placeholder="Chọn cho nhóm chưa ghi nhận"
                  options={officialStatuses.map((key) => ({ value: key, label: statusLabels[key] }))}
                />
                <Button
                  variant="secondary"
                  size="sm"
                  disabled={!bulk}
                  onClick={() => {
                    clearError()
                    setConfirmation('bulk')
                  }}
                >
                  Áp dụng hàng loạt
                </Button>
              </div>
            </div>
          )}
        </CardBody>

        {relevant.length ? (
          <Table
            label="Sinh viên trong buổi"
            className="academic-table"
            columns={['Sinh viên', 'Nhận diện ổn định', 'Đề xuất AI', editable ? 'Xác nhận chính thức' : 'Trạng thái']}
          >
            {relevant.map((person) => (
              <tr key={person.student_id}>
                <td>
                  <StudentAvatar name={person.full_name} code={person.student_code} size="sm" />
                </td>
                <td>{person.stable_at ? localLabel(person.stable_at, offset) : '—'}</td>
                <td>
                  <AttendanceStatusBadge status={person.proposal} size="sm" />
                </td>
                <td>
                  {editable ? (
                    <Select
                      label={`Xác nhận ${person.student_code}`}
                      showLabel={false}
                      value={valueFor(person)}
                      onChange={(event) => setDraft({ ...draft, [person.student_id]: event.target.value })}
                    >
                      <option value="pending" disabled>Chưa ghi nhận</option>
                      {officialStatuses.map((key) => (
                        <option value={key} key={key}>{statusLabels[key]}</option>
                      ))}
                    </Select>
                  ) : (
                    <AttendanceStatusBadge status={person.official || person.proposal} size="sm" />
                  )}
                </td>
              </tr>
            ))}
          </Table>
        ) : (
          <EmptyState
            title="Không có sinh viên phù hợp"
            description="Thử xóa bộ lọc hoặc đổi từ khóa tìm kiếm."
            action={
              (term || filter) && (
                <Button variant="secondary" size="sm" onClick={() => { setTerm(''); setFilter('') }}>
                  Xóa bộ lọc
                </Button>
              )
            }
          />
        )}

        {editable && (
          <CardBody className="edit-form">
            {confirmation === null && error && <ErrorState>{error.message}</ErrorState>}
            <div className="dialog-actions">
              {session.state === 'saved' && (
                <Button
                  variant="secondary"
                  leftIcon={Download}
                  loading={busy}
                  onClick={() =>
                    run(
                      () => downloadAttendance(session.id),
                      () => toast.success('Đã xuất tệp CSV điểm danh.'),
                    )
                  }
                >
                  Xuất CSV
                </Button>
              )}
              <Button
                disabled={busy || pending.length > 0}
                onClick={() => {
                  clearError()
                  setConfirmation('save')
                }}
              >
                {session.state === 'saved' ? 'Lưu chỉnh sửa' : 'Xác nhận và lưu'}
              </Button>
            </div>
            {session.changes.length > 0 && (
              <details className="live-audit">
                <summary>Lịch sử chỉnh sửa ({session.changes.length})</summary>
                <ul className="cc-audit-list">
                  {session.changes.map((item, index) => (
                    <li key={index}>
                      {localLabel(item.at, offset)} · <strong>{item.actor}</strong> · {item.student_code} ·{' '}
                      {statusLabels[item.previous] ?? 'Chưa lưu'} → {statusLabels[item.status]}
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </CardBody>
        )}

        {confirmation && (
          <ConfirmDialog
            title={confirmation === 'bulk' ? 'Xác nhận chỉnh sửa hàng loạt' : 'Xác nhận lưu kết quả điểm danh'}
            description={
              confirmation === 'bulk'
                ? `Đặt ${pending.length} sinh viên chưa ghi nhận thành “${statusLabels[bulk]}”.`
                : `Lưu kết quả điểm danh chính thức cho ${session.participants.length} sinh viên trong buổi này?`
            }
            confirmLabel={confirmation === 'save' ? 'Xác nhận lưu' : 'Áp dụng'}
            loading={busy}
            error={error}
            onClose={() => setConfirmation(null)}
            onConfirm={
              confirmation === 'save'
                ? save
                : () => {
                    setDraft({ ...draft, ...Object.fromEntries(pending.map((person) => [person.student_id, bulk])) })
                    setConfirmation(null)
                    toast.info(`Đã đặt ${pending.length} sinh viên thành “${statusLabels[bulk]}”.`)
                  }
            }
          />
        )}
      </Card>
    </div>
  )
}

export default function LiveAttendance({
  session,
  offset,
  role,
  scopeOpen,
  onToggleScope,
  scopeDisabled,
  onUpdate,
  onConfigure,
}) {
  const toast = useToast()
  const { focusMode, setFocusMode, toggleFocusMode } = useFocusMode()
  const [consent, setConsent] = useState(false)
  const [draft, setDraft] = useState({})
  const [sourceType, setSourceType] = useState('local') // 'local' | 'remote'
  const [soundSettings, setSoundSettings] = useState(loadSoundSettings)
  const [hapticSettings, setHapticSettings] = useState(loadHapticSettings)
  const [nativeFullscreen, setNativeFullscreen] = useState(false)
  const [fallbackFullscreen, setFallbackFullscreen] = useState(false)
  const [rosterSheetOpen, setRosterSheetOpen] = useState(false)
  const [finishConfirmOpen, setFinishConfirmOpen] = useState(false)
  const [successFeedback, setSuccessFeedback] = useState(null)
  const isFullscreen = nativeFullscreen || fallbackFullscreen

  const remote = useRemoteVisionReceiver({
    sessionId: session.id,
    sessionState: session.state,
    onRevoked: (reason) => {
      if (reason !== 'session_ended' && reason !== 'replaced_by_new_pairing') {
        toast.info('Camera từ xa đã ngắt kết nối. Bạn có thể chuyển lại Camera thiết bị hoặc ghép nối lại.')
      }
    },
  })

  // Auto-switch to remote panel when a remote phone submits a pairing request
  const prevRemoteStatusRef = useRef('idle')
  useEffect(() => {
    if (remote.status === 'requested' && prevRemoteStatusRef.current !== 'requested') {
      setSourceType('remote')
      toast.info('Có thiết bị camera từ xa đang chờ bạn phê duyệt.')
    }
    prevRemoteStatusRef.current = remote.status
  }, [remote.status, toast])

  const soundRef = useRef(soundSettings)
  soundRef.current = soundSettings
  const hapticRef = useRef(hapticSettings)
  hapticRef.current = hapticSettings
  const participantsRef = useRef(session.participants)
  participantsRef.current = session.participants
  const stageRef = useRef(null)
  const focusButtonRef = useRef(null)
  const rosterSheetTriggerRef = useRef(null)
  const resultsRef = useRef(null)
  const feedbackTimerRef = useRef(null)

  const deduperRef = useRef(null)
  if (!deduperRef.current || deduperRef.current.sessionId !== session.id) {
    deduperRef.current = createAttendanceChimeDeduper(session.id, session.participants)
  }

  useEffect(() => {
    deduperRef.current?.syncRoster(session.participants)
  }, [session.participants])

  useEffect(() => {
    saveSoundSettings(soundSettings)
  }, [soundSettings])

  useEffect(() => {
    saveHapticSettings(hapticSettings)
  }, [hapticSettings])

  useEffect(
    () => () => {
      sharedAttendanceAudio.clearPending()
      if (feedbackTimerRef.current) window.clearTimeout(feedbackTimerRef.current)
    },
    [],
  )

  // Sync Browser Fullscreen API state (with graceful CSS viewport fallback when API is unavailable/declined)
  const fullscreenSupported = true

  useEffect(() => {
    const handleFullscreenChange = () => {
      const current = document.fullscreenElement || document.webkitFullscreenElement
      const activeNative = Boolean(current && stageRef.current && current === stageRef.current)
      setNativeFullscreen(activeNative)
      if (activeNative) setFallbackFullscreen(false)
    }
    document.addEventListener('fullscreenchange', handleFullscreenChange)
    document.addEventListener('webkitfullscreenchange', handleFullscreenChange)
    return () => {
      document.removeEventListener('fullscreenchange', handleFullscreenChange)
      document.removeEventListener('webkitfullscreenchange', handleFullscreenChange)
    }
  }, [])

  // Escape exits fallback fullscreen first, otherwise exits Focus Mode
  useEffect(() => {
    if (!focusMode && !fallbackFullscreen) return
    const handleKeyDown = (event) => {
      if (event.key !== 'Escape' || event.defaultPrevented) return
      if (document.fullscreenElement || document.querySelector('dialog[open]')) return
      if (fallbackFullscreen) {
        event.preventDefault()
        setFallbackFullscreen(false)
        return
      }
      if (focusMode) {
        setFocusMode(false)
        window.requestAnimationFrame(() => focusButtonRef.current?.focus())
      }
    }
    document.addEventListener('keydown', handleKeyDown)
    return () => document.removeEventListener('keydown', handleKeyDown)
  }, [focusMode, fallbackFullscreen, setFocusMode])

  const showSuccessFeedback = useCallback((records, source) => {
    if (!records.length) return
    const latest = records[0]
    const extraCount = Math.max(0, records.length - 1)
    const statusKey = latest.official || latest.proposal || 'present'
    const statusLabel =
      source === 'confirmed'
        ? `Đã xác nhận chính thức · ${statusLabels[statusKey] || 'Có mặt'}`
        : `Đã ghi nhận · ${statusLabels[statusKey] || 'Có mặt'}`
    setSuccessFeedback({
      fullName: latest.full_name,
      studentCode: latest.student_code,
      statusLabel,
      extraCount,
    })
    if (feedbackTimerRef.current) window.clearTimeout(feedbackTimerRef.current)
    feedbackTimerRef.current = window.setTimeout(() => {
      setSuccessFeedback(null)
      feedbackTimerRef.current = null
    }, 5000)
  }, [])

  const { busy, error, run } = useAction()
  const endpoint = `/attendance/sessions/${session.id}`

  const camera = useLiveCamera(
    session,
    (updates) => {
      if (!updates.length) return
      const byId = new Map(updates.map((item) => [item.student_id, item]))
      const rosterLookup = new Map(participantsRef.current.map((person) => [person.student_id, person]))
      onUpdate((current) => ({
        ...current,
        participants: current.participants.map((person) => ({ ...person, ...byId.get(person.student_id) })),
      }))
      const freshKeys = deduperRef.current?.collectNewKeys(updates) ?? []
      if (freshKeys.length > 0) {
        sharedAttendanceAudio.trigger(soundRef.current)
        triggerSuccessHaptic(hapticRef.current)
        const freshIds = new Set(freshKeys.map((key) => Number(String(key).split(':')[1])))
        const freshRecords = updates
          .filter((item) => freshIds.has(item.student_id))
          .map((item) => ({ ...rosterLookup.get(item.student_id), ...item }))
          .filter((item) => item.full_name)
        showSuccessFeedback(freshRecords, 'live')
      }
    },
    () => api(endpoint).then(onUpdate).catch(() => {}),
    { sourceType, externalStream: remote.remoteStream },
  )

  const handleTestSound = useCallback(() => {
    sharedAttendanceAudio.unlock()
    sharedAttendanceAudio.trigger({ ...soundRef.current, bypassThrottle: true })
  }, [])

  const handleUnlockAudio = useCallback(() => {
    sharedAttendanceAudio.unlock()
  }, [])

  const handleConfirmedSave = useCallback(
    (saved) => {
      const savedList = saved?.participants ?? []
      const freshKeys = deduperRef.current?.collectNewKeys(savedList) ?? []
      if (freshKeys.length > 0) {
        sharedAttendanceAudio.trigger(soundRef.current)
        triggerSuccessHaptic(hapticRef.current)
        const freshIds = new Set(freshKeys.map((key) => Number(String(key).split(':')[1])))
        const freshRecords = savedList.filter((item) => freshIds.has(item.student_id))
        showSuccessFeedback(freshRecords, 'confirmed')
      }
    },
    [showSuccessFeedback],
  )

  const handleToggleFullscreen = useCallback(async () => {
    const current = document.fullscreenElement || document.webkitFullscreenElement
    if (current) {
      try {
        await (document.exitFullscreen?.() || document.webkitExitFullscreen?.())
      } catch {
        setNativeFullscreen(false)
      }
      setFallbackFullscreen(false)
      return
    }
    if (fallbackFullscreen) {
      setFallbackFullscreen(false)
      return
    }
    const canNative = Boolean(document.fullscreenEnabled || document.webkitFullscreenEnabled)
    if (canNative && stageRef.current && (stageRef.current.requestFullscreen || stageRef.current.webkitRequestFullscreen)) {
      try {
        const req = stageRef.current.requestFullscreen?.() || stageRef.current.webkitRequestFullscreen?.()
        await Promise.race([
          Promise.resolve(req),
          new Promise((resolve) => window.setTimeout(resolve, 250)),
        ])
        // If browser/webview resolved or stalled without activating fullscreenElement, fall back cleanly to CSS viewport fullscreen
        if (!(document.fullscreenElement || document.webkitFullscreenElement)) {
          setFallbackFullscreen(true)
        }
        return
      } catch {
        setFallbackFullscreen(true)
        return
      }
    }
    setFallbackFullscreen(true)
  }, [fallbackFullscreen])

  const handleExitFullscreen = useCallback(async () => {
    setFallbackFullscreen(false)
    try {
      if (document.fullscreenElement || document.webkitFullscreenElement) {
        await (document.exitFullscreen?.() || document.webkitExitFullscreen?.())
      }
    } catch {
      setNativeFullscreen(false)
    }
  }, [])

  const handleJumpToConfirm = useCallback(() => {
    resultsRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }, [])

  const control = useCallback(
    (action, direction, deviceId = '') => {
      if (action === 'start' || action === 'resume') {
        sharedAttendanceAudio.unlock()
      }
      run(
        async () => {
          if (action === 'start' || action === 'resume') {
            if (sourceType === 'local') {
              if (!(await camera.start(direction, deviceId))) return
              try {
                return await api(`${endpoint}/actions`, {
                  method: 'POST',
                  body: { action, camera_consent: consent },
                })
              } catch (failure) {
                camera.stop()
                throw failure
              }
            }
            if (!remote.remoteStream) {
              throw new Error('Chưa có luồng video từ camera từ xa. Hãy ghép nối và bật camera trên thiết bị gửi.')
            }
            return api(`${endpoint}/actions`, {
              method: 'POST',
              body: { action, camera_consent: consent },
            })
          }
          if (sourceType === 'local') camera.stop()
          if (action === 'finish') {
            await remote.disconnect().catch(() => {})
          }
          return api(`${endpoint}/actions`, { method: 'POST', body: { action } })
        },
        (next) => {
          setFinishConfirmOpen(false)
          if (next) onUpdate(next)
        },
      )
    },
    [camera, consent, endpoint, onUpdate, remote, run, sourceType],
  )

  const handleSelectSource = useCallback(
    (nextSource) => {
      if (nextSource === sourceType) return
      setSourceType(nextSource)
    },
    [sourceType],
  )

  const handleVideoReady = useCallback(() => {
    if (sourceType === 'remote' && remote.remoteStream) {
      remote.markRemoteMediaActive()
    }
  }, [remote, sourceType])

  const handleSwitchCamera = useCallback(() => {
    const next = camera.nextCameraTarget()
    control('start', next.direction, next.deviceId)
  }, [camera, control])

  const [livenessConfig, setLivenessConfig] = useState(() => session.liveness || { enabled: true, mode: 'enforced', passive_enabled: true, active_enabled: true })
  const [livenessBusy, setLivenessBusy] = useState(false)

  useEffect(() => {
    if (session.liveness) setLivenessConfig(session.liveness)
  }, [session.liveness])

  const handleChangeLivenessMode = useCallback(
    async (nextMode) => {
      if (livenessBusy || nextMode === livenessConfig.mode) return
      setLivenessBusy(true)
      try {
        const updated = await api(`${endpoint}/liveness-mode`, {
          method: 'PUT',
          body: { mode: nextMode },
        })
        setLivenessConfig(updated)
        toast.info(
          nextMode === 'off'
            ? 'Đã tắt Hybrid Liveness cho buổi học này.'
            : nextMode === 'enforced'
              ? 'Đã bật chế độ Liveness bắt buộc (chỉ đề xuất tự động khi Liveness đạt).'
              : 'Đã bật chế độ Liveness hỗ trợ rà soát.',
        )
      } catch (failure) {
        toast.error(failure.message || 'Không đổi được chế độ Liveness.')
      } finally {
        setLivenessBusy(false)
      }
    },
    [endpoint, livenessBusy, livenessConfig.mode, toast],
  )

  const handleIssueLivenessChallenge = useCallback(
    async (studentId = null, trackId = null) => {
      if (livenessBusy) return
      setLivenessBusy(true)
      try {
        const challenge = await api(`${endpoint}/liveness-challenge`, {
          method: 'POST',
          body: {
            generation: session.generation,
            camera_source: sourceType,
            student_id: studentId,
            track_id: trackId,
          },
        })
        toast.info(`Đã phát thử thách chủ động: ${challenge.prompt} (${challenge.expires_in_seconds}s).`)
      } catch (failure) {
        toast.error(failure.message || 'Không tạo được thử thách xác minh chủ động.')
      } finally {
        setLivenessBusy(false)
      }
    },
    [endpoint, livenessBusy, session.generation, sourceType, toast],
  )

  const active = ['ready', 'running', 'paused'].includes(session.state)
  const partition = useMemo(() => partitionRoster(session.participants), [session.participants])
  const sessionStartLabel = useMemo(
    () => `${localLabel(session.starts_at, offset)} (UTC${offsetLabel(offset)})`,
    [session.starts_at, offset],
  )

  return (
    <div className={`cc-live-workspace cc-cmd-root ${focusMode ? 'cc-cmd-root--focus' : ''}`.trim()}>
      <CommandSessionHeader
        session={session}
        sessionStartLabel={sessionStartLabel}
        role={role}
        scopeOpen={scopeOpen}
        onToggleScope={onToggleScope}
        focusMode={focusMode}
        onToggleFocus={toggleFocusMode}
        focusButtonRef={focusButtonRef}
        disabled={scopeDisabled || busy}
      />

      <LiveProgressBar
        total={partition.total}
        attendedCount={partition.attendedCount}
        pendingCount={partition.pendingCount}
        percent={partition.percent}
        sessionState={session.state}
      />

      {(camera.error || error) && <ErrorState>{camera.error || error.message}</ErrorState>}

      <div className="cc-cmd-main-grid">
        <div className="cc-cmd-camera-column">
          <CameraSourceSelector
            active={active}
            busy={busy}
            sourceType={sourceType}
            onSelectSource={handleSelectSource}
            remote={remote}
            onDisconnectRemote={() => {
              remote.disconnect()
              setSourceType('local')
            }}
          />

          <LivenessShieldBar
            livenessConfig={livenessConfig}
            frameResult={camera.result}
            sessionState={session.state}
            busy={busy || livenessBusy}
            onChangeMode={handleChangeLivenessMode}
            onIssueChallenge={() => handleIssueLivenessChallenge()}
            onJumpToConfirm={handleJumpToConfirm}
          />

          <SmartCameraWorkspace
            stageRef={stageRef}
            videoRef={camera.video}
            stream={camera.stream}
            facing={sourceType === 'remote' ? (remote.pairing?.active_camera_facing || 'environment') : camera.facing}
            cameraLabel={camera.cameraLabel}
            sourceType={sourceType}
            remoteDeviceLabel={remote.pairing?.device_label || ''}
            remoteStats={remote.stats}
            onVideoReady={handleVideoReady}
            connection={camera.connection}
            latencyMs={camera.latencyMs}
            result={camera.result}
            participants={session.participants}
            partition={partition}
            sessionState={session.state}
            offset={offset}
            localLabel={localLabel}
            timeLabel={timeLabel}
            isFullscreen={isFullscreen}
            onExitFullscreen={handleExitFullscreen}
            successFeedback={successFeedback}
          />

          <BottomControlDock
            sessionState={session.state}
            active={active}
            stream={camera.stream}
            canSwitch={camera.canSwitch}
            facing={camera.facing}
            consent={consent}
            onConsentChange={setConsent}
            busy={busy}
            onControl={control}
            onSwitchCamera={handleSwitchCamera}
            onRequestFinish={() => setFinishConfirmOpen(true)}
            onConfigure={onConfigure}
            onJumpToConfirm={handleJumpToConfirm}
            soundSettings={soundSettings}
            onSoundChange={setSoundSettings}
            onTestSound={handleTestSound}
            hapticSettings={hapticSettings}
            onHapticChange={setHapticSettings}
            focusMode={focusMode}
            onToggleFocus={toggleFocusMode}
            isFullscreen={isFullscreen}
            fullscreenSupported={fullscreenSupported}
            onToggleFullscreen={handleToggleFullscreen}
            attendedCount={partition.attendedCount}
            totalCount={partition.total}
            onOpenRosterSheet={() => setRosterSheetOpen(true)}
            rosterSheetTriggerRef={rosterSheetTriggerRef}
            sourceType={sourceType}
          />
        </div>

        <LiveRosterSidebar
          partition={partition}
          sessionState={session.state}
          offset={offset}
          localLabel={localLabel}
          timeLabel={timeLabel}
        />
      </div>

      <RosterBottomSheet
        open={rosterSheetOpen}
        onClose={() => setRosterSheetOpen(false)}
        returnFocusRef={rosterSheetTriggerRef}
        partition={partition}
        sessionState={session.state}
        offset={offset}
        localLabel={localLabel}
        timeLabel={timeLabel}
      />

      <Results
        session={session}
        offset={offset}
        draft={draft}
        setDraft={setDraft}
        onUpdate={onUpdate}
        onUnlockAudio={handleUnlockAudio}
        onConfirmedSave={handleConfirmedSave}
        containerRef={resultsRef}
      />

      {finishConfirmOpen && (
        <ConfirmDialog
          title="Kết thúc phiên điểm danh?"
          description="Camera sẽ dừng ghi nhận và chuyển sang bước rà soát, xác nhận kết quả chính thức cho toàn bộ sinh viên."
          confirmLabel="Kết thúc phiên"
          variant="danger"
          loading={busy}
          error={error}
          onClose={() => setFinishConfirmOpen(false)}
          onConfirm={() => control('finish')}
        />
      )}
    </div>
  )
}
