import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { CalendarPlus, ClipboardCheck, FolderOpen, ScanFace } from 'lucide-react'
import { api, apiPath } from '../api.js'
import { AttendanceSelection, useAttendanceSelection } from '../components/attendance-selection.jsx'
import { useFocusMode } from '../components/layout/index.js'
import LiveAttendance, { localInput, localLabel, offsetLabel, stateLabels } from '../components/live-attendance.jsx'
import { EntityEditor, PageHeader, Pagination, QueryState } from '../components/management.jsx'
import {
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  EmptyState,
  ErrorState,
  Select,
  SkeletonCard,
  SkeletonText,
  buttonClass,
  useToast,
} from '../components/ui/index.js'
import { useAction, useQuery } from '../hooks/remote.js'

export default function Attendance({ role }) {
  const toast = useToast()
  const { focusMode, setFocusMode } = useFocusMode()
  const selection = useAttendanceSelection()
  const { classId, subjectId, catalog } = selection
  const [params] = useSearchParams()
  const [session, setSession] = useState(null)
  const [chosen, setChosen] = useState('')
  const [editor, setEditor] = useState('')
  const [page, setPage] = useState(1)
  const [linkError, setLinkError] = useState('')
  const [linkLoading, setLinkLoading] = useState(false)
  const [scopeOpen, setScopeOpen] = useState(false)
  const { busy, error, run, clearError } = useAction()
  const sessions = useQuery(
    classId && subjectId
      ? apiPath('/attendance/sessions', { class_id: classId, subject_id: subjectId, page })
      : null,
  )
  const offset = catalog.data?.utc_offset_minutes ?? 420
  const linkedSession = params.get('buoi')

  useEffect(() => () => setFocusMode(false), [setFocusMode])
  useEffect(() => {
    if (!session) setFocusMode(false)
  }, [session, setFocusMode])

  const fields = [
    {
      name: 'starts_at',
      label: `Giờ bắt đầu (UTC${offsetLabel(offset)})`,
      type: 'datetime-local',
      step: 1,
      required: true,
      serialize: (value) => value + offsetLabel(offset),
    },
    {
      name: 'late_minutes',
      label: 'Phút cho phép trước khi tính đi muộn',
      type: 'number',
      required: true,
      serialize: Number,
    },
    {
      name: 'window_seconds',
      label: 'Cửa sổ nhận diện ổn định (giây)',
      type: 'number',
      required: true,
      serialize: Number,
    },
  ]

  useEffect(() => {
    if (!/^[0-9]+$/.test(linkedSession ?? '')) {
      setLinkLoading(false)
      return
    }
    const controller = new AbortController()
    setLinkLoading(true)
    setLinkError('')
    api(`/attendance/sessions/${linkedSession}/initialize`, { method: 'POST', signal: controller.signal })
      .then((loaded) => {
        setSession(loaded)
        setScopeOpen(false)
      })
      .catch((failure) => {
        if (!controller.signal.aborted) setLinkError(failure.message)
      })
      .finally(() => {
        if (!controller.signal.aborted) setLinkLoading(false)
      })
    return () => controller.abort()
  }, [linkedSession])

  function open() {
    run(
      () => api(`/attendance/sessions/${chosen}/initialize`, { method: 'POST' }),
      (loaded) => {
        setSession(loaded)
        setScopeOpen(false)
      },
    )
  }

  function onUpdate(next) {
    setSession(next)
    if (typeof next !== 'function') sessions.refresh()
  }

  const showScopeControls = !session || (scopeOpen && !focusMode)

  return (
    <div className={`cc-page ${session ? 'cc-page--live' : ''}`.trim()}>
      {!session && (
        <PageHeader
          title="Điểm danh"
          description="Điểm danh bằng camera thời gian thực hoặc xác nhận thủ công theo lớp, môn học và buổi."
          actions={
            role === 'admin' && (
              <Link className={buttonClass('secondary', '', 'sm')} to="/diem-danh/kiem-thu">
                <ScanFace size={16} aria-hidden="true" /> Kiểm thử frame (Quản trị)
              </Link>
            )
          }
        />
      )}

      {showScopeControls && (
        <>
          <AttendanceSelection
            selection={selection}
            disabled={busy || session?.state === 'running'}
            onChange={() => {
              setSession(null)
              setChosen('')
              setPage(1)
              setLinkError('')
              clearError()
            }}
          />

          {classId && subjectId && (
            <Card>
              <CardHeader
                title="Buổi điểm danh"
                description="Chọn một buổi đã có để mở lại hoặc tạo buổi điểm danh mới."
                action={<Badge tone="neutral">UTC{offsetLabel(offset)}</Badge>}
              />
              <QueryState query={sessions} skeleton={<CardBody><SkeletonText lines={2} /></CardBody>}>
                {(items) => (
                  <>
                    <CardBody>
                      <div className="live-toolbar">
                        <Select
                          label="Chọn buổi"
                          showLabel={false}
                          value={chosen}
                          disabled={busy || session?.state === 'running'}
                          onChange={(event) => setChosen(event.target.value)}
                        >
                          <option value="">Chọn buổi điểm danh</option>
                          {items.items.map((row) => (
                            <option key={row.id} value={row.id}>
                              {localLabel(row.starts_at, offset)} · {stateLabels[row.state]}
                            </option>
                          ))}
                        </Select>
                        <div className="academic-actions">
                          <Button
                            variant="secondary"
                            leftIcon={FolderOpen}
                            loading={busy}
                            disabled={!chosen || session?.state === 'running'}
                            onClick={open}
                          >
                            Mở buổi
                          </Button>
                          <Button
                            leftIcon={CalendarPlus}
                            disabled={busy || session?.state === 'running'}
                            onClick={() => setEditor('create')}
                          >
                            Tạo buổi mới
                          </Button>
                        </div>
                      </div>
                    </CardBody>
                    {items.total > items.page_size && (
                      <Pagination
                        result={items}
                        noun="buổi"
                        onChange={(value) => {
                          setPage(value)
                          setChosen('')
                        }}
                      />
                    )}
                  </>
                )}
              </QueryState>
            </Card>
          )}
        </>
      )}

      {(error || linkError) && <ErrorState>{error?.message || linkError}</ErrorState>}

      {linkLoading && !session ? (
        <div className="cc-live-top-grid">
          <SkeletonCard />
          <SkeletonCard />
        </div>
      ) : session ? (
        <LiveAttendance
          key={session.id}
          session={session}
          offset={offset}
          role={role}
          scopeOpen={scopeOpen}
          onToggleScope={() => setScopeOpen((openState) => !openState)}
          scopeDisabled={busy}
          onUpdate={onUpdate}
          onConfigure={() => setEditor('configure')}
        />
      ) : (
        <Card>
          <EmptyState
            icon={ClipboardCheck}
            title="Chọn hoặc tạo một buổi điểm danh để bắt đầu"
            description="Chọn lớp sinh hoạt và môn học ở phía trên, sau đó mở buổi hiện có hoặc tạo buổi mới."
          >
            <Badge tone="neutral">Múi giờ hệ thống: UTC{offsetLabel(offset)}</Badge>
          </EmptyState>
        </Card>
      )}

      {editor && (
        <EntityEditor
          fields={fields}
          title={editor === 'create' ? 'Tạo buổi điểm danh' : 'Cấu hình buổi điểm danh'}
          path={
            editor === 'create'
              ? `/attendance/classes/${classId}/subjects/${subjectId}/sessions`
              : `/attendance/sessions/${session.id}/settings`
          }
          defaults={{ starts_at: localInput(Date.now(), offset).slice(0, 16), late_minutes: 10, window_seconds: 8 }}
          values={editor === 'configure' ? { ...session, starts_at: localInput(session.starts_at, offset) } : undefined}
          onClose={() => setEditor('')}
          onSave={(created) => {
            setEditor('')
            setChosen(String(created.id))
            setScopeOpen(false)
            onUpdate(created)
            toast.success(editor === 'create' ? 'Đã tạo buổi điểm danh mới.' : 'Đã cập nhật cấu hình buổi.')
          }}
        />
      )}
    </div>
  )
}
