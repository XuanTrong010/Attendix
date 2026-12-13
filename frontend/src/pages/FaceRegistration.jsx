import { useEffect, useState } from 'react'
import { ChevronLeft, ChevronRight, Eye, ScanFace } from 'lucide-react'
import { api } from '../api.js'
import { useAction, useQuery } from '../hooks/remote.js'
import FaceImages from '../components/face-images.jsx'
import { PageHeader, QueryState } from '../components/management.jsx'
import { StudentAvatar } from '../components/attendance/index.jsx'
import {
  Alert,
  Badge,
  Button,
  Card,
  CardBody,
  CardHeader,
  Checkbox,
  EmptyState,
  ErrorState,
  FilterBar,
  IconButton,
  Modal,
  SearchInput,
  Select,
  SkeletonCard,
  SkeletonTable,
  SkeletonText,
  StatusBadge,
  Table,
  Textarea,
  useToast,
} from '../components/ui/index.js'

const reviewStatusMeta = {
  draft: { tone: 'neutral', label: 'Chưa gửi duyệt' },
  pending_review: { tone: 'warning', label: 'Chờ duyệt' },
  active: { tone: 'success', label: 'Đã duyệt' },
  rejected: { tone: 'danger', label: 'Từ chối' },
  withdrawn: { tone: 'neutral', label: 'Đã rút đồng ý' },
  deletion_requested: { tone: 'warning', label: 'Chờ ghi nhận xóa' },
}

const eventActionLabels = {
  approve: 'Phê duyệt hồ sơ',
  reject: 'Từ chối hồ sơ',
  complete_deletion: 'Ghi nhận xóa & rút đồng ý',
  submit: 'Gửi hồ sơ chờ duyệt',
  withdraw: 'Sinh viên rút đồng ý',
  delete_image: 'Xóa ảnh đăng ký',
  replace_image: 'Thay ảnh đăng ký',
}

function formatDateTime(value) {
  if (!value) return 'Chưa ghi nhận'
  const normalized = /[Z+]/.test(value) ? value : `${value}Z`
  const date = new Date(normalized)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('vi-VN')
}

export function StudentFaceRegistration() {
  const profile = useQuery('/accounts/student/face-profile')

  return (
    <div className="cc-page">
      <PageHeader
        title="Đăng ký khuôn mặt"
        description="Quản lý ảnh đăng ký khuôn mặt của riêng bạn. Bạn luôn có quyền chọn điểm danh thủ công thay vì cung cấp dữ liệu khuôn mặt."
      />
      <QueryState query={profile} skeleton={<SkeletonCard lines={4} />}>
        {(student) => (
          <Card>
            <CardBody className="profile-body">
              <StudentAvatar name={student.full_name} code={`Mã sinh viên: ${student.student_code}`} size="lg" />
              <FaceImages student={student} onChange={profile.refresh} />
            </CardBody>
          </Card>
        )}
      </QueryState>
    </div>
  )
}

function ReviewProfile({ student, close, changed }) {
  const toast = useToast()
  const review = useQuery(`/students/${student.id}/face-review`)
  const events = useQuery(`/face-reviews/${student.id}/events`)
  const action = useAction()
  const [reason, setReason] = useState('')
  const [identity, setIdentity] = useState(false)
  const [duplicates, setDuplicates] = useState(false)

  useEffect(() => {
    setIdentity(false)
    setDuplicates(false)
    setReason('')
  }, [review.data?.revision])

  function decide(decision) {
    action.run(
      () =>
        api(`/face-reviews/${student.id}/decision`, {
          method: 'POST',
          body: {
            action: decision,
            revision: review.data.revision,
            reason: reason.trim(),
            identity_verified: identity,
            duplicate_acknowledged: duplicates,
          },
        }),
      () => {
        toast.success('Đã ghi nhận quyết định và lưu nhật ký kiểm duyệt.')
        review.refresh()
        events.refresh()
        changed()
      },
    )
  }

  return (
    <Modal
      title={`Hồ sơ khuôn mặt · ${student.student_code}`}
      description={student.full_name}
      onClose={close}
      busy={action.busy}
      size="lg"
    >
      <div className="dialog-body profile-body">
        <StudentAvatar name={student.full_name} code={`${student.student_code}${student.class_code ? ` · ${student.class_code}` : ''}`} size="md" />

        <FaceImages
          admin
          key={review.data?.revision ?? 0}
          student={student}
          onChange={() => {
            review.refresh()
            events.refresh()
            changed()
          }}
        />

        <QueryState query={review} skeleton={<SkeletonText lines={3} />}>
          {(row) => (
            <section className="edit-form">
              {row.duplicate_warnings.length > 0 && (
                <Alert tone="danger" title="Cảnh báo khả năng trùng khuôn mặt">
                  Có khuôn mặt có thể trùng với hồ sơ: {row.duplicate_warnings.map((item) => item.student_id).join(', ')}. Đây không phải kết luận gian lận — cần đối chiếu trực tiếp trước khi duyệt.
                </Alert>
              )}

              {row.status === 'pending_review' && !row.consent_at && (
                <Alert tone="warning" title="Thiếu xác nhận đồng ý theo chính sách hiện hành">
                  Hồ sơ cũ chưa có xác nhận đồng ý hiện hành. Sinh viên cần gửi lại ảnh và xác nhận đồng ý trước khi phê duyệt.
                </Alert>
              )}

              {['pending_review', 'deletion_requested'].includes(row.status) && (
                <div className="edit-form">
                  <Textarea
                    label="Lý do quyết định (không ghi thông tin cá nhân người khác)"
                    placeholder="Nhập lý do xác minh, phê duyệt hoặc từ chối (tối thiểu 5 ký tự)…"
                    value={reason}
                    onChange={(event) => setReason(event.target.value)}
                    minLength={5}
                    maxLength={500}
                    required
                    disabled={action.busy}
                    helperText="Bắt buộc tối thiểu 5 ký tự để ghi nhật ký kiểm duyệt."
                  />

                  {row.status === 'pending_review' && (
                    <>
                      <Checkbox
                        label="Đã đối chiếu danh tính trực tiếp hoặc qua kênh chính thức của nhà trường"
                        description="Không phê duyệt chỉ dựa trên mã số sinh viên."
                        checked={identity}
                        disabled={action.busy}
                        onChange={(event) => setIdentity(event.target.checked)}
                      />
                      <Checkbox
                        label="Đã kiểm tra nguy cơ đăng ký nhầm hoặc trùng lặp hồ sơ"
                        description="Chưa có liveness được kiểm chứng; không coi ảnh tải lên là bằng chứng sống."
                        checked={duplicates}
                        disabled={action.busy}
                        onChange={(event) => setDuplicates(event.target.checked)}
                      />
                    </>
                  )}

                  {action.error && <ErrorState>{action.error.message}</ErrorState>}

                  <div className="dialog-actions">
                    {row.status === 'pending_review' ? (
                      <>
                        <Button
                          variant="secondary"
                          disabled={action.busy || reason.trim().length < 5}
                          onClick={() => decide('reject')}
                        >
                          Từ chối hồ sơ
                        </Button>
                        <Button
                          loading={action.busy}
                          disabled={reason.trim().length < 5 || !identity || !duplicates || !row.consent_at}
                          onClick={() => decide('approve')}
                        >
                          Phê duyệt khuôn mặt
                        </Button>
                      </>
                    ) : (
                      <Button
                        loading={action.busy}
                        disabled={reason.trim().length < 5}
                        onClick={() => decide('complete_deletion')}
                      >
                        Ghi nhận đã xóa và rút đồng ý
                      </Button>
                    )}
                  </div>
                </div>
              )}
            </section>
          )}
        </QueryState>

        <section className="edit-form">
          <h3 className="cc-subsection-title">
            Nhật ký hồ sơ
          </h3>
          <QueryState query={events} skeleton={<SkeletonText lines={2} />}>
            {(data) =>
              data.items.length ? (
                <div className="card">
                  <Table label="Nhật ký kiểm duyệt hồ sơ khuôn mặt" columns={['Thời gian', 'Hành động', 'Người thao tác', 'Lý do']}>
                    {data.items.map((item, index) => (
                      <tr key={index}>
                        <td>{formatDateTime(item.created_at)}</td>
                        <td>
                          <strong>{eventActionLabels[item.action] ?? item.action}</strong>
                        </td>
                        <td>{item.actor_id ?? 'Hệ thống'}</td>
                        <td>{item.reason || '—'}</td>
                      </tr>
                    ))}
                  </Table>
                </div>
              ) : (
                <p className="operation-copy">Chưa có nhật ký kiểm duyệt.</p>
              )
            }
          </QueryState>
        </section>
      </div>
    </Modal>
  )
}

export function FaceReviewQueue() {
  const [status, setStatus] = useState('all')
  const [search, setSearch] = useState('')
  const [term, setTerm] = useState('')
  const [classId, setClassId] = useState('')
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState(null)
  const classes = useQuery('/classes')

  useEffect(() => {
    const timer = setTimeout(() => {
      setTerm(search)
      setPage(1)
    }, 300)
    return () => clearTimeout(timer)
  }, [search])

  const query = useQuery(
    `/face-reviews?status=${status}&page=${page}&q=${encodeURIComponent(term)}${classId ? `&class_id=${classId}` : ''}`,
  )

  return (
    <div className="cc-page">
      <PageHeader
        title="Duyệt khuôn mặt"
        description="Quản trị viên xác minh danh tính, kiểm tra cảnh báo trùng và ghi nhận quyết định phê duyệt."
      />

      <Alert tone="info">
        Hệ thống so sánh tối đa 2.000 hồ sơ cùng phiên bản mô hình và hiển thị tối đa 20 cảnh báo trùng khả nghi. Không phát hiện cảnh báo không đồng nghĩa chứng minh không trùng.
      </Alert>

      {classes.error && <ErrorState onRetry={classes.refresh}>{classes.error.message}</ErrorState>}

      <Card>
        <div className="ds-datatable-toolbar">
          <FilterBar
            hasActiveFilters={Boolean(search || classId || status !== 'all')}
            onReset={() => {
              setSearch('')
              setTerm('')
              setClassId('')
              setStatus('all')
              setPage(1)
            }}
          >
            <SearchInput
              label="Tìm MSSV, họ tên hoặc mã lớp"
              placeholder="Tìm MSSV, họ tên hoặc mã lớp…"
              value={search}
              maxLength={150}
              onChange={(event) => setSearch(event.target.value)}
              onClear={() => {
                setSearch('')
                setTerm('')
                setPage(1)
              }}
            />
            <Select
              label="Lớp sinh hoạt"
              showLabel={false}
              value={classId}
              onChange={(event) => {
                setClassId(event.target.value)
                setPage(1)
              }}
            >
              <option value="">Tất cả lớp sinh hoạt</option>
              {classes.data?.items.map((item) => (
                <option key={item.id} value={item.id}>
                  {item.class_code} · {item.name}
                </option>
              ))}
            </Select>
            <Select
              label="Trạng thái hồ sơ"
              showLabel={false}
              value={status}
              onChange={(event) => {
                setStatus(event.target.value)
                setPage(1)
              }}
              options={[
                { value: 'all', label: 'Tất cả trạng thái hồ sơ' },
                { value: 'pending_review', label: 'Chờ duyệt' },
                { value: 'deletion_requested', label: 'Yêu cầu xóa / rút đồng ý' },
                { value: 'active', label: 'Đã duyệt' },
                { value: 'rejected', label: 'Đã từ chối' },
                { value: 'draft', label: 'Chưa gửi duyệt' },
                { value: 'withdrawn', label: 'Đã rút đồng ý' },
              ]}
            />
          </FilterBar>
        </div>

        <QueryState
          query={query}
          skeleton={
            <CardBody>
              <SkeletonTable columns={6} rows={6} />
            </CardBody>
          }
        >
          {(data) => (
            <>
              {data.items.length ? (
                <Table
                  label="Hàng đợi duyệt hồ sơ khuôn mặt"
                  className="academic-table"
                  columns={[
                    'Sinh viên',
                    'Lớp',
                    'Ảnh đăng ký',
                    'Trạng thái duyệt',
                    'Cảnh báo trùng',
                    { key: 'actions', header: 'Thao tác', align: 'right' },
                  ]}
                >
                  {data.items.map((student) => {
                    const meta = reviewStatusMeta[student.review.status] ?? { tone: 'neutral', label: student.review.status }
                    const hasDuplicates = student.review.duplicate_warnings.length > 0
                    return (
                      <tr key={student.id}>
                        <td>
                          <StudentAvatar name={student.full_name} code={student.student_code} size="sm" />
                        </td>
                        <td>
                          {student.class_code ? (
                            <Badge tone="primary">{student.class_code}</Badge>
                          ) : (
                            <span className="text-muted">Chưa có lớp</span>
                          )}
                        </td>
                        <td className="cc-stat-num">{student.image_count} / 5</td>
                        <td>
                          <StatusBadge tone={meta.tone} size="sm">{meta.label}</StatusBadge>
                        </td>
                        <td>
                          <StatusBadge tone={hasDuplicates ? 'warning' : 'neutral'} size="sm">
                            {hasDuplicates ? `Cần xác minh (${student.review.duplicate_warnings.length})` : 'Chưa phát hiện'}
                          </StatusBadge>
                        </td>
                        <td className="ds-align-right">
                          <Button variant="secondary" size="sm" leftIcon={Eye} onClick={() => setSelected(student)}>
                            Xem hồ sơ
                          </Button>
                        </td>
                      </tr>
                    )
                  })}
                </Table>
              ) : (
                <EmptyState
                  icon={ScanFace}
                  title="Không có hồ sơ khuôn mặt ở trạng thái này"
                  description="Thử thay đổi bộ lọc lớp học, trạng thái hoặc từ khóa tìm kiếm."
                />
              )}
              <footer className="ds-pagination">
                <span className="ds-pagination-summary" aria-live="polite">
                  Hiển thị <strong>{data.items.length}</strong> hồ sơ trên trang {page}
                </span>
                <div className="ds-pagination-controls">
                  <IconButton
                    icon={ChevronLeft}
                    label="Trang trước"
                    size="sm"
                    variant="outline"
                    disabled={page <= 1}
                    onClick={() => setPage(page - 1)}
                  />
                  <span className="ds-pagination-page">Trang {page}</span>
                  <IconButton
                    icon={ChevronRight}
                    label="Trang sau"
                    size="sm"
                    variant="outline"
                    disabled={!data.has_more}
                    onClick={() => setPage(page + 1)}
                  />
                </div>
              </footer>
            </>
          )}
        </QueryState>
      </Card>

      {selected && (
        <ReviewProfile
          key={selected.id}
          student={selected}
          close={() => setSelected(null)}
          changed={query.refresh}
        />
      )}
    </div>
  )
}
