import { useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowRight, BookOpen, CheckCheck, Eye, Pencil, Plus, RefreshCw, ShieldCheck, UserCheck, UserPlus } from 'lucide-react'
import { api } from '../api.js'
import { PageHeader, Pagination, QueryState } from '../components/management.jsx'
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
  Input,
  Modal,
  Select,
  SkeletonCard,
  SkeletonTable,
  SkeletonText,
  StatusBadge,
  Table,
  Textarea,
  buttonClass,
  useToast,
} from '../components/ui/index.js'
import { useAction, useQuery } from '../hooks/remote.js'

const requestStates = {
  pending: { tone: 'warning', label: 'Chờ duyệt' },
  approved: { tone: 'success', label: 'Đã duyệt' },
  rejected: { tone: 'danger', label: 'Từ chối' },
  cancelled: { tone: 'neutral', label: 'Đã rút' },
}

const registrationStates = {
  pending: { tone: 'warning', label: 'Chờ duyệt' },
  approved: { tone: 'warning', label: 'Chờ duyệt lại (quy trình cũ)' },
  active: { tone: 'success', label: 'Đang hoạt động' },
  rejected: { tone: 'danger', label: 'Đã từ chối' },
}

const dateTime = (value) =>
  value ? new Date(`${value}${/[Z+]/.test(value) ? '' : 'Z'}`).toLocaleString('vi-VN') : 'Chưa ghi nhận'

function TeacherEditor({ teacher, classes, onClose, onSave }) {
  const { busy, error, run } = useAction()

  function submit(event) {
    event.preventDefault()
    const form = new FormData(event.currentTarget)
    const body = {
      username: form.get('username'),
      full_name: form.get('full_name'),
      password: form.get('password') || null,
      active: form.has('active'),
      class_ids: form.getAll('class_id').map(Number),
    }
    run(
      () =>
        api(teacher ? `/accounts/teachers/${teacher.id}` : '/accounts/teachers', {
          method: teacher ? 'PUT' : 'POST',
          body,
        }),
      onSave,
    )
  }

  return (
    <Modal
      title={teacher ? 'Sửa tài khoản giảng viên' : 'Tạo tài khoản giảng viên'}
      description="Phân công rõ các lớp sinh hoạt giảng viên được phép quản lý và điểm danh."
      onClose={onClose}
      busy={busy}
    >
      <form className="dialog-body edit-form" onSubmit={submit}>
        <Input
          label="Họ và tên"
          name="full_name"
          defaultValue={teacher?.full_name ?? ''}
          maxLength={150}
          required
          disabled={busy}
        />
        <Input
          label="Tên đăng nhập"
          name="username"
          defaultValue={teacher?.username ?? ''}
          minLength={3}
          maxLength={80}
          required
          disabled={busy}
        />
        <Input
          label={teacher ? 'Mật khẩu mới (tùy chọn)' : 'Mật khẩu ban đầu'}
          name="password"
          type="password"
          autoComplete="new-password"
          required={!teacher}
          minLength={12}
          maxLength={256}
          disabled={busy}
          helperText="Tối thiểu 12 ký tự."
        />
        <Checkbox
          name="active"
          label="Cho phép tài khoản đăng nhập"
          defaultChecked={teacher ? teacher.active : true}
          disabled={busy}
        />
        <fieldset className="account-classes" disabled={busy}>
          <legend className="ds-field-label">Lớp sinh hoạt được phân công</legend>
          {classes.length === 0 && <p className="operation-copy">Tạo lớp sinh hoạt trước khi phân công.</p>}
          {classes.map((item) => (
            <label className="consent-field" key={item.id}>
              <input
                type="checkbox"
                name="class_id"
                value={item.id}
                defaultChecked={teacher?.class_ids.includes(item.id)}
              />
              <span>{item.class_code} · {item.name}</span>
            </label>
          ))}
        </fieldset>
        {teacher?.legacy && (
          <Alert tone="info">
            Tài khoản từ cấu hình cũ không còn quyền toàn trường. Chỉ các lớp được phân công rõ ràng ở đây mới được phép quản lý.
          </Alert>
        )}
        {error && <ErrorState>{error.message}</ErrorState>}
        <div className="dialog-actions">
          <Button variant="secondary" onClick={onClose} disabled={busy}>Hủy</Button>
          <Button type="submit" loading={busy}>Lưu tài khoản</Button>
        </div>
      </form>
    </Modal>
  )
}

function IdentityReview({ item, onClose, onDone }) {
  const toast = useToast()
  const [verified, setVerified] = useState(false)
  const [reason, setReason] = useState('')
  const detail = useQuery(`/accounts/registrations/${item.id}`)
  const { busy, error, run } = useAction()

  function submit(approve) {
    run(
      () =>
        api(`/accounts/registrations/${item.id}/review`, {
          method: 'POST',
          body: { approve, identity_verified: verified, reason: reason.trim() || null },
        }),
      () => {
        onDone()
        detail.refresh()
        setVerified(false)
        toast.success(
          approve
            ? 'Đã phê duyệt tài khoản. Sinh viên có thể đăng nhập ngay bằng mật khẩu đã đăng ký.'
            : 'Đã từ chối đăng ký và lưu lịch sử.',
        )
      },
    )
  }

  return (
    <Modal title="Chi tiết đăng ký sinh viên" onClose={onClose} busy={busy} size="lg">
      <div className="dialog-body edit-form">
        <QueryState query={detail} skeleton={<SkeletonText lines={5} />}>
          {(row) => {
            const meta = registrationStates[row.status] ?? { tone: 'neutral', label: row.status }
            return (
              <>
                <div className="cc-review-meta-grid">
                  <div className="cc-review-box">
                    <StudentAvatar name={row.full_name} code={row.student_code} size="md" />
                    <p>{row.email}</p>
                    <p>Lớp: {row.classroom?.code || 'Chưa có lớp'} · Đăng ký: {dateTime(row.created_at)}</p>
                    <div className="cc-badge-row-mt">
                      <StatusBadge tone={meta.tone} size="sm">{meta.label}</StatusBadge>
                    </div>
                  </div>
                  <div className="cc-review-box">
                    <strong>Đối chiếu hồ sơ nhà trường</strong>
                    <p>
                      {row.roster
                        ? `${row.roster.full_name} · ${row.roster.email ?? 'Chưa có email'}`
                        : 'Chưa có hồ sơ mang mã này. Chỉ tạo hồ sơ sau khi Quản trị viên xác minh và phê duyệt.'}
                    </p>
                  </div>
                </div>

                {row.duplicate_student_code && (
                  <Alert tone="danger" title="Trùng mã sinh viên">
                    Có tài khoản hoặc đăng ký khác cùng MSSV. Cần đối chiếu độc lập; không duyệt chỉ dựa trên mã.
                  </Alert>
                )}

                {row.roster?.account_linked && (
                  <Alert tone="danger">Hồ sơ đã liên kết tài khoản khác. Không thể liên kết trùng.</Alert>
                )}

                {['pending', 'approved'].includes(row.status) && (
                  <div className="edit-form">
                    <Textarea
                      label="Lý do / ghi chú (tùy chọn)"
                      placeholder="Ghi chú xác minh hoặc lý do từ chối (sinh viên sẽ thấy lý do khi bị từ chối)…"
                      value={reason}
                      onChange={(event) => setReason(event.target.value)}
                      maxLength={500}
                      disabled={busy}
                      error={!!reason.trim() && reason.trim().length < 3 ? 'Ghi chú cần ít nhất 3 ký tự.' : undefined}
                    />
                    <Checkbox
                      label="Tôi đã đối chiếu danh tính trực tiếp hoặc qua kênh chính thức của nhà trường"
                      description="Xác minh đúng chủ sở hữu tài khoản trước khi kích hoạt."
                      checked={verified}
                      disabled={busy}
                      onChange={(event) => setVerified(event.target.checked)}
                    />
                    {row.status === 'approved' && (
                      <Alert tone="info">
                        Tài khoản từ quy trình cũ vẫn cần Quản trị viên xác minh để chuyển sang hoạt động. Mã kích hoạt cũ không còn được sử dụng.
                      </Alert>
                    )}
                    {error && <ErrorState>{error.message}</ErrorState>}
                    <div className="dialog-actions">
                      <Button
                        variant="secondary"
                        disabled={busy || (!!reason.trim() && reason.trim().length < 3)}
                        onClick={() => submit(false)}
                      >
                        Từ chối đăng ký
                      </Button>
                      <Button
                        loading={busy}
                        disabled={!verified || row.roster?.account_linked || (!!reason.trim() && reason.trim().length < 3)}
                        onClick={() => submit(true)}
                      >
                        Duyệt tài khoản
                      </Button>
                    </div>
                  </div>
                )}

                <section className="edit-form">
                  <h3 className="cc-subsection-title">
                    Lịch sử phê duyệt
                  </h3>
                  {row.events.length ? (
                    <div className="card">
                      <Table label="Lịch sử phê duyệt tài khoản" columns={['Thời gian', 'Quản trị viên', 'Kết quả', 'Ghi chú']}>
                        {row.events.map((event) => {
                          const evMeta = registrationStates[event.status] ?? { tone: 'neutral', label: event.status }
                          return (
                            <tr key={event.id}>
                              <td>{dateTime(event.created_at)}</td>
                              <td><strong>{event.admin}</strong></td>
                              <td><StatusBadge tone={evMeta.tone} size="sm">{evMeta.label}</StatusBadge></td>
                              <td>{event.reason || 'Không có'}</td>
                            </tr>
                          )
                        })}
                      </Table>
                    </div>
                  ) : (
                    <p className="operation-copy">Chưa có lịch sử theo quy trình mới.</p>
                  )}
                </section>
              </>
            )
          }}
        </QueryState>

        <div className="dialog-actions">
          <Button variant="secondary" onClick={onClose} disabled={busy}>Đóng</Button>
        </div>
      </div>
    </Modal>
  )
}

function BulkApproval({ items, onClose, onDone }) {
  const [verified, setVerified] = useState(false)
  const [confirmed, setConfirmed] = useState(false)
  const { busy, error, run } = useAction()

  return (
    <Modal title="Xác nhận duyệt hàng loạt" onClose={onClose} busy={busy}>
      <div className="dialog-body edit-form">
        <p className="operation-copy">
          Sẽ kích hoạt <strong>{items.length}</strong> tài khoản sau đây (không đăng ký khuôn mặt tự động):
        </p>
        <ul className="cc-audit-list">
          {items.map((item) => (
            <li key={item.id}>
              <strong>{item.student_code}</strong> · {item.full_name}
            </li>
          ))}
        </ul>
        <Checkbox
          label="Tôi đã xác minh độc lập danh tính và email của từng tài khoản"
          description="Không chỉ dựa trên mã sinh viên."
          checked={verified}
          disabled={busy}
          onChange={(event) => setVerified(event.target.checked)}
        />
        <Checkbox
          label="Xác nhận phê duyệt toàn bộ danh sách đã chọn"
          checked={confirmed}
          disabled={busy}
          onChange={(event) => setConfirmed(event.target.checked)}
        />
        <Alert tone="info">
          Nếu một tài khoản đã được xử lý hoặc không hợp lệ, toàn bộ đợt duyệt sẽ không được lưu để đảm bảo toàn vẹn dữ liệu.
        </Alert>
        {error && <ErrorState>{error.message}</ErrorState>}
        <div className="dialog-actions">
          <Button variant="secondary" onClick={onClose} disabled={busy}>Hủy</Button>
          <Button
            loading={busy}
            disabled={!verified || !confirmed}
            onClick={() =>
              run(
                () =>
                  api('/accounts/registrations/bulk-review', {
                    method: 'POST',
                    body: {
                      account_ids: items.map((item) => item.id),
                      approve: true,
                      identity_verified: verified,
                      confirmed,
                    },
                  }),
                onDone,
              )
            }
          >
            Xác nhận duyệt ({items.length})
          </Button>
        </div>
      </div>
    </Modal>
  )
}

export function RegistrationApprovals() {
  const toast = useToast()
  const [status, setStatus] = useState('pending')
  const [page, setPage] = useState(1)
  const query = useQuery(`/accounts/registrations?status=${status}&page=${page}&page_size=20`)
  const [picked, setPicked] = useState(null)
  const [selected, setSelected] = useState([])
  const [bulk, setBulk] = useState(null)

  function change() {
    setSelected([])
    query.refresh()
  }

  const pageItems = query.data?.items ?? []
  const allSelected = pageItems.length > 0 && pageItems.every((item) => selected.includes(item.id))

  return (
    <div className="cc-page">
      <PageHeader
        title="Duyệt tài khoản"
        description="Quản trị viên xác minh danh tính trước khi kích hoạt tài khoản sinh viên."
        actions={
          <Button variant="secondary" size="sm" leftIcon={RefreshCw} disabled={query.loading} onClick={change}>
            Tải lại
          </Button>
        }
      />

      <Card>
        <div className="ds-datatable-toolbar">
          <div className="cc-toolbar-between">
            <FilterBar>
              <Select
                label="Trạng thái đăng ký"
                showLabel={false}
                value={status}
                onChange={(event) => {
                  setStatus(event.target.value)
                  setPage(1)
                  setSelected([])
                }}
                options={[
                  { value: 'pending', label: 'Chờ duyệt' },
                  { value: 'active', label: 'Đang hoạt động' },
                  { value: 'rejected', label: 'Đã từ chối' },
                ]}
              />
            </FilterBar>
            {status === 'pending' && (
              <Button
                leftIcon={CheckCheck}
                disabled={!selected.length || query.loading || !!query.error}
                onClick={() => setBulk(pageItems.filter((item) => selected.includes(item.id)))}
              >
                Duyệt đã chọn ({selected.length})
              </Button>
            )}
          </div>
        </div>

        <QueryState query={query} skeleton={<CardBody><SkeletonTable columns={7} rows={6} /></CardBody>}>
          {(data) => (
            <>
              {data.items.length ? (
                <Table
                  label="Danh sách duyệt tài khoản"
                  columns={[
                    status === 'pending'
                      ? {
                          key: 'select',
                          header: (
                            <input
                              type="checkbox"
                              className="ds-checkbox"
                              aria-label="Chọn tất cả trên trang"
                              checked={allSelected}
                              disabled={query.loading}
                              onChange={(event) =>
                                setSelected(event.target.checked ? data.items.map((item) => item.id) : [])
                              }
                            />
                          ),
                        }
                      : 'STT',
                    'Sinh viên',
                    'Lớp',
                    'Email',
                    'Ngày đăng ký',
                    'Trạng thái',
                    { key: 'actions', header: 'Thao tác', align: 'right' },
                  ]}
                >
                  {data.items.map((item, index) => {
                    const meta = registrationStates[item.status] ?? { tone: 'neutral', label: item.status }
                    return (
                      <tr key={item.id}>
                        <td>
                          {status === 'pending' ? (
                            <input
                              type="checkbox"
                              className="ds-checkbox"
                              aria-label={`Chọn ${item.student_code} ${item.email}`}
                              checked={selected.includes(item.id)}
                              disabled={query.loading}
                              onChange={(event) =>
                                setSelected((previous) =>
                                  event.target.checked
                                    ? [...previous, item.id]
                                    : previous.filter((id) => id !== item.id),
                                )
                              }
                            />
                          ) : (
                            index + 1
                          )}
                        </td>
                        <td>
                          <div className="cc-inline-cluster">
                            <StudentAvatar name={item.full_name} code={item.student_code} size="sm" />
                            {item.duplicate_student_code && (
                              <StatusBadge tone="danger" size="sm">Trùng MSSV</StatusBadge>
                            )}
                          </div>
                        </td>
                        <td>
                          {item.classroom?.code ? (
                            <Badge tone="primary">{item.classroom.code}</Badge>
                          ) : (
                            <span className="text-muted">Chưa có lớp</span>
                          )}
                        </td>
                        <td>{item.email}</td>
                        <td>{dateTime(item.created_at)}</td>
                        <td><StatusBadge tone={meta.tone} size="sm">{meta.label}</StatusBadge></td>
                        <td className="ds-align-right">
                          <Button variant="secondary" size="sm" leftIcon={Eye} onClick={() => setPicked(item)}>
                            Chi tiết
                          </Button>
                        </td>
                      </tr>
                    )
                  })}
                </Table>
              ) : (
                <EmptyState icon={UserCheck} title="Không có đăng ký trong danh sách này" />
              )}
              <Pagination
                result={data}
                noun="tài khoản"
                onChange={(value) => {
                  setPage(value)
                  setSelected([])
                }}
              />
            </>
          )}
        </QueryState>
      </Card>

      {picked && <IdentityReview key={picked.id} item={picked} onClose={() => setPicked(null)} onDone={change} />}
      {bulk && (
        <BulkApproval
          items={bulk}
          onClose={() => setBulk(null)}
          onDone={() => {
            setBulk(null)
            toast.success('Đã phê duyệt các tài khoản đã chọn và ghi lịch sử.')
            change()
          }}
        />
      )}
    </div>
  )
}

export function AccountManagement() {
  const toast = useToast()
  const teachers = useQuery('/accounts/teachers')
  const classes = useQuery('/classes')
  const [editor, setEditor] = useState(null)

  return (
    <div className="cc-page">
      <PageHeader
        title="Quản lý tài khoản"
        description="Tạo tài khoản giảng viên, phân công lớp sinh hoạt và theo dõi đăng ký sinh viên."
        actions={
          <Button leftIcon={Plus} disabled={!classes.data} onClick={() => setEditor({})}>
            Tạo giảng viên
          </Button>
        }
      />

      {classes.error && <ErrorState onRetry={classes.refresh}>{classes.error.message}</ErrorState>}

      <Card>
        <CardHeader title="Tài khoản giảng viên" description="Phạm vi điểm danh của mỗi giảng viên theo các lớp được phân công." />
        <QueryState query={teachers} skeleton={<CardBody><SkeletonTable columns={4} rows={4} /></CardBody>}>
          {({ items }) =>
            items.length ? (
              <Table
                label="Tài khoản giảng viên"
                columns={['Giảng viên', 'Lớp được phân công', 'Trạng thái', { key: 'actions', header: 'Thao tác', align: 'right' }]}
              >
                {items.map((item) => {
                  const assigned = classes.data?.items.filter((row) => item.class_ids.includes(row.id)) ?? []
                  return (
                    <tr key={item.id}>
                      <td>
                        <StudentAvatar name={item.full_name || item.username} code={`@${item.username}`} size="sm" />
                      </td>
                      <td>
                        {assigned.length ? (
                          <div className="badge-list">
                            {assigned.map((row) => (
                              <Badge key={row.id} tone="primary" size="sm">{row.class_code}</Badge>
                            ))}
                          </div>
                        ) : (
                          <span className="text-muted">Chưa phân công</span>
                        )}
                      </td>
                      <td>
                        <StatusBadge tone={item.active ? 'success' : 'neutral'} size="sm">
                          {item.active ? 'Hoạt động' : 'Vô hiệu hóa'}
                        </StatusBadge>
                      </td>
                      <td className="ds-align-right">
                        <Button
                          variant="secondary"
                          size="sm"
                          leftIcon={Pencil}
                          disabled={!classes.data}
                          onClick={() => setEditor({ teacher: item })}
                        >
                          Sửa
                        </Button>
                      </td>
                    </tr>
                  )
                })}
              </Table>
            ) : (
              <EmptyState icon={ShieldCheck} title="Chưa có tài khoản giảng viên" />
            )
          }
        </QueryState>
      </Card>

      <Card>
        <CardHeader
          title="Hàng đợi duyệt đăng ký sinh viên"
          description="Xác minh danh tính, phê duyệt hoặc từ chối tài khoản sinh viên đăng ký mới."
          action={
            <Link className={buttonClass('secondary', '', 'sm')} to="/duyet-tai-khoan">
              Mở Duyệt tài khoản <ArrowRight size={14} aria-hidden="true" />
            </Link>
          }
        />
      </Card>

      {editor && (
        <TeacherEditor
          teacher={editor.teacher}
          classes={classes.data.items}
          onClose={() => setEditor(null)}
          onSave={() => {
            toast.success('Đã lưu tài khoản giảng viên.')
            setEditor(null)
            teachers.refresh()
          }}
        />
      )}
    </div>
  )
}

export function ClassRequests() {
  const toast = useToast()
  const requests = useQuery('/accounts/class-requests')
  const [picked, setPicked] = useState(null)
  const { busy, error, run, clearError } = useAction()

  return (
    <div className="cc-page">
      <PageHeader
        title="Yêu cầu vào lớp"
        description="Xem xét và phê duyệt yêu cầu tham gia lớp sinh hoạt thuộc phạm vi phân quyền."
      />

      <Card>
        <CardHeader title="Danh sách yêu cầu chờ xử lý" />
        <QueryState query={requests} skeleton={<CardBody><SkeletonTable columns={3} rows={4} /></CardBody>}>
          {({ items }) =>
            items.length ? (
              <Table
                label="Yêu cầu vào lớp"
                columns={['Sinh viên', 'Lớp yêu cầu', { key: 'actions', header: 'Thao tác', align: 'right' }]}
              >
                {items.map((item) => (
                  <tr key={item.id}>
                    <td><StudentAvatar name={item.full_name} code={item.student_code} size="sm" /></td>
                    <td>
                      <div className="cc-inline-cluster">
                        <Badge tone="primary" size="sm">{item.classroom.code}</Badge>
                        <span>{item.classroom.name}</span>
                      </div>
                    </td>
                    <td className="ds-align-right">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          clearError()
                          setPicked(item)
                        }}
                      >
                        Xem yêu cầu
                      </Button>
                    </td>
                  </tr>
                ))}
              </Table>
            ) : (
              <EmptyState icon={UserPlus} title="Chưa có yêu cầu vào lớp nào" />
            )
          }
        </QueryState>
      </Card>

      {picked && (
        <Modal title="Xử lý yêu cầu vào lớp" onClose={() => setPicked(null)} busy={busy} size="sm">
          <div className="dialog-body edit-form">
            <p className="operation-copy">
              Sinh viên <strong>{picked.full_name}</strong> ({picked.student_code}) yêu cầu tham gia lớp{' '}
              <strong>{picked.classroom.code} · {picked.classroom.name}</strong>.
            </p>
            {error && <ErrorState>{error.message}</ErrorState>}
            <div className="dialog-actions">
              <Button
                variant="secondary"
                disabled={busy}
                onClick={() =>
                  run(
                    () => api(`/accounts/class-requests/${picked.id}/review`, { method: 'POST', body: { approve: false } }),
                    () => {
                      toast.info('Đã từ chối yêu cầu vào lớp.')
                      setPicked(null)
                      requests.refresh()
                    },
                  )
                }
              >
                Từ chối
              </Button>
              <Button
                loading={busy}
                onClick={() =>
                  run(
                    () => api(`/accounts/class-requests/${picked.id}/review`, { method: 'POST', body: { approve: true } }),
                    () => {
                      toast.success('Đã phê duyệt và thêm sinh viên vào lớp.')
                      setPicked(null)
                      requests.refresh()
                    },
                  )
                }
              >
                Duyệt vào lớp
              </Button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  )
}

function StudentClassContent({ data, refresh }) {
  const toast = useToast()
  const [major, setMajor] = useState('')
  const [cohort, setCohort] = useState('')
  const [classId, setClassId] = useState('')
  const { busy, error, run } = useAction()
  const majorOptions = new Map(data.classes.map((item) => [item.major_id, item.major]))
  const inMajor = data.classes.filter((item) => String(item.major_id) === major)
  const cohortOptions = new Map(inMajor.map((item) => [item.cohort_id, item.cohort]))
  const eligible = inMajor.filter((item) => String(item.cohort_id) === cohort)
  const pending = data.requests.some((row) => row.status === 'pending')

  return (
    <div className="cc-page">
      <PageHeader
        title="Lớp của tôi"
        description={`${data.full_name} · Mã sinh viên: ${data.student_code}`}
      />

      {error && <ErrorState>{error.message}</ErrorState>}

      <Card>
        {data.classroom ? (
          <CardHeader
            title={`${data.classroom.code} · ${data.classroom.name}`}
            description={`${data.classroom.major} · ${data.classroom.cohort}`}
            action={<StatusBadge tone="success">Đang tham gia</StatusBadge>}
          />
        ) : (
          <>
            <CardHeader
              title="Tham gia lớp sinh hoạt"
              description={pending ? 'Yêu cầu tham gia lớp của bạn đang chờ phê duyệt.' : 'Chọn ngành học, khóa tuyển sinh và lớp của bạn.'}
            />
            {data.classes.length > 0 && !pending && (
              <CardBody>
                <form
                  className="edit-form"
                  onSubmit={(event) => {
                    event.preventDefault()
                    run(
                      () => api('/accounts/student/requests', { method: 'POST', body: { class_id: Number(classId) } }),
                      () => {
                        toast.success('Đã gửi yêu cầu tham gia lớp.')
                        setClassId('')
                        refresh()
                      },
                    )
                  }}
                >
                  <Select
                    label="Ngành học"
                    value={major}
                    onChange={(event) => {
                      setMajor(event.target.value)
                      setCohort('')
                      setClassId('')
                    }}
                    required
                  >
                    <option value="">Chọn ngành</option>
                    {[...majorOptions].map(([id, name]) => (
                      <option value={id} key={id}>{name}</option>
                    ))}
                  </Select>
                  <Select
                    label="Khóa tuyển sinh"
                    value={cohort}
                    onChange={(event) => {
                      setCohort(event.target.value)
                      setClassId('')
                    }}
                    disabled={!major}
                    required
                  >
                    <option value="">Chọn khóa</option>
                    {[...cohortOptions].map(([id, name]) => (
                      <option value={id} key={id}>{name}</option>
                    ))}
                  </Select>
                  <Select
                    label="Lớp sinh hoạt"
                    value={classId}
                    onChange={(event) => setClassId(event.target.value)}
                    disabled={!cohort}
                    required
                  >
                    <option value="">Chọn lớp</option>
                    {eligible.map((item) => (
                      <option value={item.id} key={item.id}>
                        {item.code} · {item.name}
                      </option>
                    ))}
                  </Select>
                  <div className="dialog-actions">
                    <Button type="submit" loading={busy} disabled={!classId}>
                      Gửi yêu cầu tham gia
                    </Button>
                  </div>
                </form>
              </CardBody>
            )}
            {!pending && data.classes.length === 0 && (
              <EmptyState icon={BookOpen} title="Chưa có lớp để đăng ký" />
            )}
          </>
        )}
      </Card>

      <Card>
        <CardHeader title="Lịch sử yêu cầu vào lớp" />
        {data.requests.length ? (
          <Table
            label="Yêu cầu của tôi"
            columns={['Lớp', 'Trạng thái', { key: 'actions', header: 'Thao tác', align: 'right' }]}
          >
            {data.requests.map((item) => {
              const meta = requestStates[item.status] ?? { tone: 'neutral', label: item.status }
              return (
                <tr key={item.id}>
                  <td>
                    <div className="cc-inline-cluster">
                      <Badge tone="primary" size="sm">{item.classroom.code}</Badge>
                      <span>{item.classroom.name}</span>
                    </div>
                  </td>
                  <td><StatusBadge tone={meta.tone} size="sm">{meta.label}</StatusBadge></td>
                  <td className="ds-align-right">
                    {item.status === 'pending' && (
                      <Button
                        variant="secondary"
                        size="sm"
                        disabled={busy}
                        onClick={() =>
                          run(
                            () => api(`/accounts/student/requests/${item.id}`, { method: 'DELETE' }),
                            () => {
                              toast.info('Đã rút yêu cầu vào lớp.')
                              refresh()
                            },
                          )
                        }
                      >
                        Rút yêu cầu
                      </Button>
                    )}
                  </td>
                </tr>
              )
            })}
          </Table>
        ) : (
          <EmptyState title="Bạn chưa gửi yêu cầu nào" />
        )}
      </Card>
    </div>
  )
}

export function StudentClass() {
  const query = useQuery('/accounts/student')
  return (
    <QueryState query={query} skeleton={<SkeletonCard lines={4} />}>
      {(data) => <StudentClassContent data={data} refresh={query.refresh} />}
    </QueryState>
  )
}
