import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, ArrowRightLeft, FileSpreadsheet, Plus, Trash2, UserPlus, Users } from 'lucide-react'
import { api, apiPath } from '../api.js'
import { useAction, useDebouncedValue, useQuery } from '../hooks/remote.js'
import { DeleteConfirmation, Pagination, QueryState } from './management.jsx'
import { StudentAvatar } from './attendance/index.jsx'
import StudentEditor from './student-editor.jsx'
import StudentImport from './student-import.jsx'
import StudentTransfer from './student-transfer.jsx'
import {
  Button,
  EmptyState,
  ErrorState,
  IconButton,
  Modal,
  SearchInput,
  Select,
  SkeletonTable,
  Table,
  useToast,
} from './ui/index.js'

export default function ClassRoster({ classroom, canManageUnassigned, onClose, onChange }) {
  const toast = useToast()
  const [filter, setFilter] = useState('')
  const [rosterFilter, setRosterFilter] = useState('')
  const [picked, setPicked] = useState('')
  const [page, setPage] = useState(1)
  const [action, setAction] = useState(null)
  const term = useDebouncedValue(filter)
  const rosterTerm = useDebouncedValue(rosterFilter)
  const path = `/classes/${classroom.id}/enrollments`
  const roster = useQuery(apiPath(path, { page, q: rosterTerm.trim() }))
  const detail = useQuery(`/classes/${classroom.id}`)
  const classes = useQuery('/classes')
  const candidates = useQuery(
    canManageUnassigned ? apiPath('/students', { q: term.trim(), unassigned: true, page_size: 15 }) : null,
  )
  const { busy, error, run, clearError } = useAction()
  const total = roster.data?.total

  useEffect(() => {
    if (total != null) {
      const last = Math.max(1, Math.ceil(total / roster.data.page_size))
      if (page > last) setPage(last)
    }
  }, [total, roster.data?.page_size, page])

  function updated(message) {
    setAction(null)
    setPicked('')
    toast.success(message)
    roster.refresh()
    candidates.refresh()
    detail.refresh()
    onChange()
  }

  function add(event) {
    event.preventDefault()
    if (!picked || term !== filter) return
    run(
      () => api(path, { method: 'POST', body: { student_id: Number(picked) } }),
      () => updated('Đã gán lớp chính cho sinh viên.'),
    )
  }

  return (
    <Modal
      title={`Sinh viên lớp ${classroom.class_code}`}
      description={`${classroom.name} · ${classroom.major.name} · ${classroom.cohort.name}`}
      onClose={onClose}
      busy={busy}
      size="lg"
    >
      <div className="dialog-body profile-body">
        <div className="section-title">
          <div>
            <h3>{detail.data?.student_count ?? classroom.student_count} sinh viên</h3>
            <p>Quản lý danh sách sinh viên thuộc lớp sinh hoạt chính này.</p>
          </div>
          <Link className="text-link" to={`/sinh-vien?lop=${classroom.id}`}>
            Mở trang Sinh viên <ArrowRight size={15} aria-hidden="true" />
          </Link>
        </div>

        <div className="academic-actions">
          <Button size="sm" leftIcon={Plus} onClick={() => setAction({ type: 'create' })}>
            Thêm sinh viên
          </Button>
          <Button variant="secondary" size="sm" leftIcon={FileSpreadsheet} onClick={() => setAction({ type: 'import' })}>
            Nhập Excel
          </Button>
        </div>

        {canManageUnassigned && (
          <div className="roster-add">
            <h4>Gán lớp chính cho sinh viên chưa có lớp</h4>
            <SearchInput
              label="Tìm sinh viên để thêm"
              maxLength={150}
              value={filter}
              placeholder="Tìm họ tên hoặc mã sinh viên…"
              disabled={busy}
              onChange={(event) => {
                setFilter(event.target.value)
                setPicked('')
                clearError()
              }}
              onClear={() => {
                setFilter('')
                setPicked('')
              }}
            />
            <QueryState query={candidates}>
              {({ items, total: candidateTotal }) =>
                items.length ? (
                  <form className="inline-form" onSubmit={add}>
                    <Select
                      label="Sinh viên để thêm"
                      value={picked}
                      onChange={(event) => {
                        setPicked(event.target.value)
                        clearError()
                      }}
                      disabled={busy || term !== filter}
                      required
                    >
                      <option value="">Chọn sinh viên</option>
                      {items.map((student) => (
                        <option key={student.id} value={student.id}>
                          {student.student_code} · {student.full_name}
                        </option>
                      ))}
                    </Select>
                    <Button type="submit" leftIcon={UserPlus} loading={busy} disabled={!picked || term !== filter}>
                      Thêm vào lớp
                    </Button>
                    {candidateTotal > items.length && (
                      <p className="operation-copy">
                        Hiển thị {items.length}/{candidateTotal}. Nhập tên hoặc mã để thu hẹp kết quả.
                      </p>
                    )}
                  </form>
                ) : (
                  <p className="operation-copy">Không tìm thấy sinh viên chưa có lớp chính.</p>
                )
              }
            </QueryState>
            {error && <ErrorState>{error.message}</ErrorState>}
          </div>
        )}

        <SearchInput
          label="Tìm trong lớp"
          placeholder="Tìm theo tên hoặc mã sinh viên trong lớp…"
          maxLength={150}
          value={rosterFilter}
          onChange={(event) => {
            setRosterFilter(event.target.value)
            setPage(1)
          }}
          onClear={() => {
            setRosterFilter('')
            setPage(1)
          }}
        />

        <QueryState query={roster} skeleton={<SkeletonTable columns={3} rows={4} />}>
          {(result) =>
            result.items.length ? (
              <div className="card">
                <Table
                  label="Sinh viên trong lớp"
                  columns={['Sinh viên', 'Mã sinh viên', { key: 'actions', header: 'Thao tác', align: 'right' }]}
                >
                  {result.items.map((student) => (
                    <tr key={student.id}>
                      <td><StudentAvatar name={student.full_name} size="sm" /></td>
                      <td><strong>{student.student_code}</strong></td>
                      <td className="ds-align-right">
                        <div className="cc-row-actions">
                          <Button
                            variant="secondary"
                            size="sm"
                            leftIcon={ArrowRightLeft}
                            disabled={!classes.data}
                            onClick={() => setAction({ type: 'transfer', student })}
                            aria-label={`Chuyển lớp ${student.full_name}`}
                          >
                            Chuyển lớp
                          </Button>
                          <IconButton
                            icon={Trash2}
                            label={`Xóa ${student.full_name}`}
                            variant="danger"
                            size="sm"
                            onClick={() => setAction({ type: 'delete', student })}
                          />
                        </div>
                      </td>
                    </tr>
                  ))}
                </Table>
                <Pagination result={result} noun="sinh viên" onChange={setPage} />
              </div>
            ) : (
              <EmptyState icon={Users} title={rosterFilter ? 'Không tìm thấy sinh viên' : 'Lớp chưa có sinh viên'} />
            )
          }
        </QueryState>
      </div>

      {action?.type === 'create' && (
        <StudentEditor
          classes={[classroom]}
          classId={classroom.id}
          onClose={() => setAction(null)}
          onSave={() => updated('Đã thêm sinh viên vào lớp.')}
        />
      )}

      {action?.type === 'import' && (
        <StudentImport
          classroom={classroom}
          onClose={() => setAction(null)}
          onImport={(count) => updated(`Đã nhập ${count} sinh viên vào lớp.`)}
        />
      )}

      {action?.type === 'transfer' && (
        <StudentTransfer
          classes={classes.data.items}
          student={action.student}
          onClose={() => setAction(null)}
          onSave={() => updated('Đã chuyển lớp chính cho sinh viên.')}
        />
      )}

      {action?.type === 'delete' && (
        <DeleteConfirmation
          title="Xóa sinh viên khỏi lớp"
          label="Xóa sinh viên"
          onClose={() => setAction(null)}
          perform={() =>
            api(apiPath(`/students/${action.student.id}`, { class_id: classroom.id }), {
              method: 'DELETE',
            })
          }
          onSuccess={(result) => updated(result?.message || 'Đã xóa sinh viên.')}
        >
          Xóa <strong>{action.student.full_name}</strong> ({action.student.student_code}) khỏi lớp <strong>{classroom.class_code}</strong>? Lịch sử điểm danh đã lưu vẫn được bảo toàn.
        </DeleteConfirmation>
      )}
    </Modal>
  )
}
