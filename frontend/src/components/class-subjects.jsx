import { useState } from 'react'
import { ArrowLeft, BookOpen, CalendarDays, Pencil, Plus, Trash2 } from 'lucide-react'
import { api } from '../api.js'
import { useAction, useQuery } from '../hooks/remote.js'
import { DeleteConfirmation, EntityEditor, QueryState } from './management.jsx'
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  IconButton,
  Modal,
  Select,
  SkeletonTable,
  StatusBadge,
  Table,
  useToast,
} from './ui/index.js'

const dateTime = new Intl.DateTimeFormat('vi-VN', { dateStyle: 'short', timeStyle: 'short' })

function toLocalInput(value) {
  const date = new Date(value)
  return new Date(date.getTime() - date.getTimezoneOffset() * 60_000).toISOString().slice(0, 19)
}

function Sessions({ classroom, selected, subjects, onBack }) {
  const toast = useToast()
  const path = `/classes/${classroom.id}/sessions`
  const list = useQuery(`/classes/${classroom.id}/subjects/${selected.id}/sessions`)
  const [action, setAction] = useState(null)
  const session = action?.session
  const fields = [
    {
      name: 'subject_id',
      label: 'Môn học',
      required: true,
      serialize: Number,
      options: subjects.map((item) => ({ value: item.id, text: `${item.code} · ${item.name}` })),
    },
    {
      name: 'starts_at',
      label: 'Ngày giờ bắt đầu',
      type: 'datetime-local',
      step: 1,
      required: true,
      serialize: (value) => new Date(value).toISOString(),
    },
    {
      name: 'status',
      label: 'Trạng thái',
      required: true,
      options: [
        { value: 'open', text: 'Mở' },
        { value: 'closed', text: 'Đã đóng' },
      ],
    },
  ]

  function finished(message) {
    setAction(null)
    toast.success(message)
    list.refresh()
  }

  return (
    <>
      <div className="section-title">
        <Button variant="secondary" size="sm" leftIcon={ArrowLeft} onClick={onBack}>
          Môn học
        </Button>
        <Button size="sm" leftIcon={Plus} onClick={() => setAction({ type: 'create' })}>
          Thêm buổi
        </Button>
      </div>
      <div>
        <h3>Buổi điểm danh</h3>
        <p className="operation-copy">
          {classroom.class_code} · {selected.name}
        </p>
      </div>
      <QueryState query={list} skeleton={<SkeletonTable columns={4} rows={4} />}>
        {({ items }) =>
          items.length ? (
            <div className="card">
              <Table
                label="Buổi điểm danh của môn"
                columns={['Ngày giờ', 'Trạng thái', 'Kết quả', { key: 'actions', header: 'Thao tác', align: 'right' }]}
                className="academic-table"
              >
                {items.map((item) => (
                  <tr key={item.id}>
                    <td><strong>{dateTime.format(new Date(item.starts_at))}</strong></td>
                    <td>
                      <StatusBadge tone={item.status === 'open' ? 'primary' : 'neutral'} size="sm">
                        {item.status === 'open' ? 'Mở' : 'Đã đóng'}
                      </StatusBadge>
                    </td>
                    <td className="cc-stat-num">{item.result_count}</td>
                    <td className="ds-align-right">
                      <div className="cc-row-actions">
                        <IconButton
                          icon={Pencil}
                          label={`Sửa buổi ${dateTime.format(new Date(item.starts_at))}`}
                          size="sm"
                          onClick={() => setAction({ type: 'edit', session: item })}
                        />
                        <IconButton
                          icon={Trash2}
                          label={`Xóa buổi ${dateTime.format(new Date(item.starts_at))}`}
                          size="sm"
                          onClick={() => setAction({ type: 'delete', session: item })}
                        />
                      </div>
                    </td>
                  </tr>
                ))}
              </Table>
            </div>
          ) : (
            <EmptyState icon={CalendarDays} title="Chưa có buổi điểm danh" />
          )
        }
      </QueryState>

      {(action?.type === 'create' || action?.type === 'edit') && (
        <EntityEditor
          fields={fields}
          title={session ? 'Sửa buổi điểm danh' : 'Thêm buổi điểm danh'}
          path={session ? `${path}/${session.id}` : path}
          defaults={{ subject_id: selected.id, status: 'open' }}
          values={session ? { ...session, starts_at: toLocalInput(session.starts_at) } : undefined}
          onClose={() => setAction(null)}
          onSave={() => finished('Đã lưu buổi điểm danh.')}
        />
      )}

      {action?.type === 'delete' && (
        <DeleteConfirmation
          title="Xóa buổi điểm danh"
          onClose={() => setAction(null)}
          perform={() => api(`${path}/${session.id}`, { method: 'DELETE' })}
          onSuccess={() => finished('Đã xóa buổi điểm danh.')}
        >
          Xóa buổi ngày {dateTime.format(new Date(session.starts_at))}?
        </DeleteConfirmation>
      )}
    </>
  )
}

export default function ClassSubjects({ classroom, catalog, onClose, onChange }) {
  const toast = useToast()
  const path = `/classes/${classroom.id}/subjects`
  const list = useQuery(path)
  const [selected, setSelected] = useState(null)
  const [picked, setPicked] = useState('')
  const [removing, setRemoving] = useState(null)
  const { busy, error, run, clearError } = useAction()

  function finished(message) {
    setPicked('')
    setRemoving(null)
    toast.success(message)
    list.refresh()
    onChange()
  }

  return (
    <Modal
      title={`Môn học · ${classroom.class_code}`}
      description={`${classroom.name} · ${classroom.major.name} / ${classroom.cohort.name}`}
      onClose={onClose}
      size="lg"
      busy={busy}
    >
      <div className="dialog-body profile-body">
        <QueryState query={list} skeleton={<SkeletonTable columns={2} rows={4} />}>
          {({ items }) =>
            selected ? (
              <Sessions classroom={classroom} selected={selected} subjects={items} onBack={() => setSelected(null)} />
            ) : (
              <>
                <QueryState query={catalog}>
                  {({ items: all }) => {
                    const available = all.filter((item) => !items.some(({ id }) => id === item.id))
                    return available.length ? (
                      <form
                        className="inline-form"
                        onSubmit={(event) => {
                          event.preventDefault()
                          if (picked) {
                            run(
                              () => api(path, { method: 'POST', body: { subject_id: Number(picked) } }),
                              () => finished('Đã gán môn học cho lớp.'),
                            )
                          }
                        }}
                      >
                        <Select
                          label="Môn học để gán"
                          value={picked}
                          required
                          disabled={busy}
                          onChange={(event) => {
                            setPicked(event.target.value)
                            clearError()
                          }}
                        >
                          <option value="">Chọn môn học</option>
                          {available.map((item) => (
                            <option key={item.id} value={item.id}>
                              {item.code} · {item.name}
                            </option>
                          ))}
                        </Select>
                        <Button type="submit" leftIcon={Plus} loading={busy} disabled={!picked}>
                          Gán môn
                        </Button>
                      </form>
                    ) : (
                      <p className="operation-copy">
                        {all.length ? 'Tất cả môn học đã được gán cho lớp.' : 'Tạo môn học trong Danh mục để gán vào lớp.'}
                      </p>
                    )
                  }}
                </QueryState>

                {error && <ErrorState>{error.message}</ErrorState>}

                {items.length ? (
                  <div className="card">
                    <Table
                      label="Môn học trong lớp"
                      columns={['Môn học', { key: 'actions', header: 'Thao tác', align: 'right' }]}
                      className="academic-table"
                    >
                      {items.map((item) => (
                        <tr key={item.id}>
                          <td>
                            <div className="cc-inline-cluster">
                              <Badge tone="neutral">{item.code}</Badge>
                              <strong>{item.name}</strong>
                            </div>
                          </td>
                          <td className="ds-align-right">
                            <div className="cc-row-actions">
                              <Button
                                variant="secondary"
                                size="sm"
                                leftIcon={CalendarDays}
                                onClick={() => setSelected(item)}
                                aria-label={`Xem buổi điểm danh môn ${item.name}`}
                              >
                                Buổi điểm danh
                              </Button>
                              <IconButton
                                icon={Trash2}
                                label={`Gỡ môn ${item.name}`}
                                size="sm"
                                onClick={() => setRemoving(item)}
                              />
                            </div>
                          </td>
                        </tr>
                      ))}
                    </Table>
                  </div>
                ) : (
                  <EmptyState icon={BookOpen} title="Lớp chưa có môn học" />
                )}
              </>
            )
          }
        </QueryState>
      </div>

      {removing && (
        <DeleteConfirmation
          title="Gỡ môn học"
          label="Gỡ môn"
          onClose={() => setRemoving(null)}
          perform={() => api(`${path}/${removing.id}`, { method: 'DELETE' })}
          onSuccess={() => finished('Đã gỡ môn học khỏi lớp.')}
        >
          Gỡ {removing.name} khỏi lớp {classroom.class_code}?
        </DeleteConfirmation>
      )}
    </Modal>
  )
}
