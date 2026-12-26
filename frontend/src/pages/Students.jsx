import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { ChevronRight, FileSpreadsheet, Plus, RotateCcw, Trash2, Users } from 'lucide-react'
import { api, apiPath } from '../api.js'
import { useAction, useDebouncedValue, useQuery } from '../hooks/remote.js'
import { DeleteConfirmation, FaceStatus, PageHeader, Pagination, QueryState } from '../components/management.jsx'
import { StudentAvatar } from '../components/attendance/index.jsx'
import StudentEditor, { classOption } from '../components/student-editor.jsx'
import StudentImport from '../components/student-import.jsx'
import StudentProfile from '../components/student-profile.jsx'
import StudentTransfer from '../components/student-transfer.jsx'
import {
  Alert,
  Badge,
  Button,
  Card,
  CardBody,
  EmptyState,
  ErrorState,
  FilterBar,
  IconButton,
  SearchInput,
  Select,
  SkeletonTable,
  StatusBadge,
  Table,
  useToast,
} from '../components/ui/index.js'

function formatDeletedAt(value) {
  if (!value) return '—'
  const normalized = /[Z+]/.test(value) ? value : `${value}Z`
  const date = new Date(normalized)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('vi-VN')
}

export default function Students({ role, canManageUnassigned }) {
  const isAdmin = role === 'admin'
  const toast = useToast()
  const [view, setView] = useState('active') // 'active' | 'trash'
  const [term, setTerm] = useState('')
  const [params, setParams] = useSearchParams()
  const [page, setPage] = useState(1)
  const [trashPage, setTrashPage] = useState(1)
  const [dialog, setDialog] = useState(null)
  const [restoringId, setRestoringId] = useState(null)
  const restoreAction = useAction()
  const classId = params.get('lop') ?? ''
  const validClassId = /^\d{1,18}$/.test(classId) && Number(classId) > 0 ? Number(classId) : ''
  const query = useDebouncedValue(term)
  const classes = useQuery('/classes')
  const list = useQuery(
    apiPath('/students', {
      page,
      q: query.trim(),
      class_id: validClassId,
      unassigned: classId === 'unassigned' || '',
    }),
  )
  const trash = useQuery(
    apiPath('/students/trash', {
      page: trashPage,
      q: query.trim(),
      class_id: validClassId,
    }),
  )
  const classrooms = classes.data?.items ?? []
  const selectedClass = classrooms.find(({ id }) => String(id) === classId)

  useEffect(() => {
    if (list.data) {
      const last = Math.max(1, Math.ceil(list.data.total / list.data.page_size))
      if (page > last) setPage(last)
    }
  }, [list.data, page])

  useEffect(() => {
    if (trash.data) {
      const last = Math.max(1, Math.ceil(trash.data.total / trash.data.page_size))
      if (trashPage > last) setTrashPage(last)
    }
  }, [trash.data, trashPage])

  function changeClass(id) {
    setPage(1)
    setTrashPage(1)
    setParams(id ? { lop: id } : {}, { replace: true })
  }

  function refreshAll() {
    list.refresh()
    trash.refresh()
    classes.refresh()
  }

  function finished(message) {
    setDialog(null)
    toast.success(message)
    refreshAll()
  }

  function handleRestore(student) {
    setRestoringId(student.id)
    restoreAction.run(
      async () => {
        try {
          return await api(`/students/${student.id}/restore`, { method: 'POST' })
        } finally {
          setRestoringId(null)
        }
      },
      () => {
        toast.success(`Đã khôi phục hồ sơ sinh viên ${student.full_name} (${student.student_code}).`)
        refreshAll()
      },
    )
  }

  const trashTotal = trash.data?.total ?? 0
  const activeColumns = [
    { key: 'student', header: 'Sinh viên', width: isAdmin ? '36%' : '46%' },
    { key: 'code', header: 'Mã sinh viên', width: isAdmin ? '18%' : '22%' },
    { key: 'classroom', header: 'Lớp chính', width: isAdmin ? '18%' : '22%' },
    ...(isAdmin ? [{ key: 'face', header: 'Hồ sơ khuôn mặt', width: '20%' }] : []),
    { key: 'detail', header: '', align: 'right', width: '56px' },
  ]

  return (
    <div className="cc-page">
      <PageHeader
        title="Sinh viên"
        description="Quản lý hồ sơ sinh viên, lớp sinh hoạt chính và theo dõi trạng thái hồ sơ khuôn mặt."
        actions={
          <>
            {(canManageUnassigned || selectedClass) && (
              <Button variant="secondary" leftIcon={FileSpreadsheet} onClick={() => setDialog({ type: 'import' })}>
                Nhập Excel
              </Button>
            )}
            <Button leftIcon={Plus} disabled={!classrooms.length} onClick={() => setDialog({ type: 'create' })}>
              Thêm sinh viên
            </Button>
          </>
        }
      />

      {classes.data?.items.length === 0 && (
        <Alert tone="info">
          {isAdmin ? (
            <>Hãy <Link className="text-link" to="/lop-hoc">tạo lớp sinh hoạt</Link> trước khi thêm sinh viên.</>
          ) : (
            'Bạn chưa được phân công lớp sinh hoạt.'
          )}
        </Alert>
      )}

      {classes.error && (
        <ErrorState onRetry={classes.refresh}>Không tải được danh sách lớp để lọc.</ErrorState>
      )}

      {restoreAction.error && <ErrorState>{restoreAction.error.message}</ErrorState>}

      <Card>
        <div className="ds-datatable-toolbar cc-students-toolbar">
          <div className="cc-students-tabs" role="tablist" aria-label="Chế độ xem sinh viên">
            <button
              type="button"
              role="tab"
              aria-selected={view === 'active'}
              className={`cc-students-tab ${view === 'active' ? 'cc-students-tab--active' : ''}`.trim()}
              onClick={() => setView('active')}
            >
              <Users size={15} aria-hidden="true" />
              <span>Đang hoạt động</span>
              {list.data?.total != null && <Badge tone="neutral" size="sm">{list.data.total}</Badge>}
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={view === 'trash'}
              className={`cc-students-tab ${view === 'trash' ? 'cc-students-tab--active' : ''}`.trim()}
              onClick={() => setView('trash')}
            >
              <Trash2 size={15} aria-hidden="true" />
              <span>Hồ sơ đã xóa</span>
              {trashTotal > 0 && <Badge tone="danger" size="sm">{trashTotal}</Badge>}
            </button>
          </div>

          <FilterBar
            hasActiveFilters={Boolean(term || classId)}
            onReset={() => {
              setTerm('')
              changeClass('')
            }}
          >
            <SearchInput
              label="Tìm họ tên, mã sinh viên hoặc email"
              placeholder="Tìm họ tên, mã sinh viên hoặc email…"
              value={term}
              maxLength={150}
              onChange={(event) => {
                setTerm(event.target.value)
                setPage(1)
                setTrashPage(1)
              }}
              onClear={() => {
                setTerm('')
                setPage(1)
                setTrashPage(1)
              }}
            />
            <Select
              showLabel={false}
              label="Lọc theo lớp"
              value={classId}
              onChange={(event) => changeClass(event.target.value)}
            >
              <option value="">Tất cả lớp sinh hoạt</option>
              {view === 'active' && canManageUnassigned && <option value="unassigned">Cần chọn lớp chính</option>}
              {classrooms.map((item) => (
                <option key={item.id} value={item.id}>{classOption(item)}</option>
              ))}
            </Select>
          </FilterBar>
        </div>

        {view === 'active' ? (
          <QueryState
            query={list}
            skeleton={
              <CardBody>
                <SkeletonTable columns={isAdmin ? 5 : 4} rows={6} />
              </CardBody>
            }
          >
            {(result) => (
              <>
                {result.items.length ? (
                  <Table
                    label="Danh sách sinh viên"
                    className="students-table students-table--clean"
                    columns={activeColumns}
                  >
                    {result.items.map((student) => (
                      <tr key={student.id}>
                        <td>
                          <StudentAvatar name={student.full_name} subtitle={student.email || undefined} size="sm" />
                        </td>
                        <td><strong>{student.student_code}</strong></td>
                        <td>
                          {student.classroom ? (
                            <Badge tone="primary">{student.classroom.class_code}</Badge>
                          ) : (
                            <StatusBadge tone="warning" size="sm">Cần chọn lớp chính</StatusBadge>
                          )}
                        </td>
                        {isAdmin && (
                          <td>
                            <FaceStatus status={student.face_status} />
                          </td>
                        )}
                        <td className="ds-align-right cc-student-detail-cell">
                          <IconButton
                            icon={ChevronRight}
                            label={`Xem hồ sơ ${student.full_name}`}
                            size="sm"
                            onClick={() => setDialog({ type: 'profile', id: student.id })}
                          />
                        </td>
                      </tr>
                    ))}
                  </Table>
                ) : (
                  <EmptyState
                    icon={Users}
                    title={classId || term ? 'Không tìm thấy sinh viên' : 'Chưa có sinh viên'}
                    description={
                      classId || term
                        ? 'Thử đổi từ khóa tìm kiếm hoặc xóa bộ lọc lớp học.'
                        : 'Thêm sinh viên hoặc nhập danh sách từ Excel để bắt đầu quản lý hồ sơ.'
                    }
                    action={
                      (classId || term) && (
                        <Button variant="secondary" size="sm" onClick={() => { setTerm(''); changeClass('') }}>
                          Xóa bộ lọc
                        </Button>
                      )
                    }
                  />
                )}
                <Pagination result={result} onChange={setPage} noun="sinh viên" />
              </>
            )}
          </QueryState>
        ) : (
          <QueryState
            query={trash}
            skeleton={
              <CardBody>
                <SkeletonTable columns={5} rows={4} />
              </CardBody>
            }
          >
            {(result) => (
              <>
                {result.items.length ? (
                  <Table
                    label="Hồ sơ sinh viên đã xóa"
                    className="students-table"
                    columns={[
                      'Sinh viên',
                      'Mã sinh viên',
                      'Lớp',
                      'Thời điểm & Người xóa',
                      { key: 'actions', header: 'Khôi phục', align: 'right' },
                    ]}
                  >
                    {result.items.map((student) => (
                      <tr key={student.id}>
                        <td>
                          <StudentAvatar name={student.full_name} size="sm" />
                        </td>
                        <td><strong>{student.student_code}</strong></td>
                        <td>
                          {student.classroom ? (
                            <Badge tone="neutral">{student.classroom.class_code}</Badge>
                          ) : (
                            <span className="operation-copy">—</span>
                          )}
                        </td>
                        <td>
                          <div className="cc-stack-xs">
                            <span>{formatDeletedAt(student.deleted_at)}</span>
                            <small className="operation-copy">
                              Bởi: {student.deleted_by_name || 'Hệ thống'}
                            </small>
                          </div>
                        </td>
                        <td className="ds-align-right">
                          <Button
                            variant="secondary"
                            size="sm"
                            leftIcon={RotateCcw}
                            loading={restoreAction.busy && restoringId === student.id}
                            disabled={restoreAction.busy && restoringId !== student.id}
                            onClick={() => handleRestore(student)}
                          >
                            Khôi phục
                          </Button>
                        </td>
                      </tr>
                    ))}
                  </Table>
                ) : (
                  <EmptyState
                    icon={Trash2}
                    title="Chưa có hồ sơ đã xóa"
                    description="Các hồ sơ sinh viên bị xóa mềm trong phạm vi quản lý sẽ hiển thị tại đây để bạn có thể khôi phục khi cần. Lịch sử điểm danh trước đó luôn được bảo toàn."
                  />
                )}
                <Pagination result={result} onChange={setTrashPage} noun="hồ sơ đã xóa" />
              </>
            )}
          </QueryState>
        )}
      </Card>

      {dialog?.type === 'profile' && (
        <StudentProfile
          studentId={dialog.id}
          key={dialog.id}
          onClose={() => setDialog(null)}
          onChange={refreshAll}
          isAdmin={isAdmin}
          onTransfer={(student) => setDialog({ type: 'transfer', student })}
          onEdit={(student) => setDialog({ type: 'edit', student })}
          onDelete={(student) => setDialog({ type: 'delete', student })}
          onDeleteFace={(student) => setDialog({ type: 'delete-face', student })}
        />
      )}

      {(dialog?.type === 'create' || dialog?.type === 'edit') && (
        <StudentEditor
          classes={classrooms}
          student={dialog.student}
          classId={classrooms.find(({ id }) => String(id) === classId)?.id}
          onClose={() => setDialog(null)}
          onSave={() => finished(dialog.student ? 'Đã cập nhật hồ sơ sinh viên.' : 'Đã thêm sinh viên mới.')}
        />
      )}

      {dialog?.type === 'transfer' && (
        <StudentTransfer
          student={dialog.student}
          classes={classrooms}
          onClose={() => setDialog(null)}
          onSave={() => finished('Đã chuyển lớp chính cho sinh viên.')}
        />
      )}

      {dialog?.type === 'import' && (
        <StudentImport
          classroom={!canManageUnassigned ? selectedClass : undefined}
          onClose={() => setDialog(null)}
          onImport={(count) => finished(`Đã nhập ${count} sinh viên từ tệp Excel.`)}
        />
      )}

      {dialog?.type === 'delete' && (
        <DeleteConfirmation
          title="Xóa hồ sơ sinh viên"
          label="Xóa sinh viên"
          onClose={() => setDialog(null)}
          perform={() =>
            api(
              apiPath(`/students/${dialog.student.id}`, {
                class_id: !isAdmin && validClassId ? validClassId : '',
              }),
              { method: 'DELETE' },
            )
          }
          onSuccess={(result) => finished(result?.message || 'Đã xóa hồ sơ sinh viên.')}
        >
          Xóa hồ sơ của <strong>{dialog.student.full_name}</strong> ({dialog.student.student_code})? Sinh viên sẽ được gỡ khỏi danh sách hoạt động và dừng nhận diện AI; lịch sử điểm danh trước đó vẫn được bảo toàn.
        </DeleteConfirmation>
      )}

      {dialog?.type === 'delete-face' && (
        <DeleteConfirmation
          title="Xóa hồ sơ khuôn mặt"
          label="Xóa hồ sơ khuôn mặt"
          onClose={() => setDialog(null)}
          perform={() => api(`/students/${dialog.student.id}/face-profile`, { method: 'DELETE' })}
          onSuccess={(result) => finished(result?.message || 'Đã xóa hồ sơ khuôn mặt.')}
        >
          Xóa toàn bộ ảnh đăng ký và dữ liệu khuôn mặt của <strong>{dialog.student.full_name}</strong> ({dialog.student.student_code})? Tài khoản sinh viên, lớp học và lịch sử điểm danh vẫn được giữ nguyên.
        </DeleteConfirmation>
      )}
    </div>
  )
}
