import { useState } from 'react'
import { Link } from 'react-router-dom'
import {
  Activity, ArrowLeft, BookOpen, CalendarCheck, Check, Download, Eye,
  Pencil, Plus, ScanFace, Trash2, Users,
} from 'lucide-react'
import '../styles/dev-showcase.css'
import {
  Alert, Avatar, Badge, Breadcrumb, Button, Card, CardBody, CardFooter, CardHeader,
  Checkbox, ConfirmDialog, DataTable, EmptyState, ErrorState, FilterBar, IconButton,
  Input, Modal, Radio, RadioGroup, SearchInput, Select, SkeletonCard, SkeletonStatCard,
  SkeletonTable, Spinner, StatCard, StatusBadge, Switch, Tabs, Textarea, useToast,
} from '../components/ui/index.js'
import {
  AttendanceStatusBadge, AttendanceSummaryCard, CameraStatusIndicator, StudentAvatar,
} from '../components/attendance/index.jsx'

/* Isolated sample data strictly for development-only component preview */
const colorTokens = [
  { name: 'Primary', token: '--color-primary', hex: '#2563EB' },
  { name: 'Primary Hover', token: '--color-primary-hover', hex: '#1D4ED8' },
  { name: 'Primary Light', token: '--color-primary-light', hex: '#EFF6FF' },
  { name: 'Sidebar', token: '--color-sidebar', hex: '#122039' },
  { name: 'Background', token: '--color-bg', hex: '#F4F7FB' },
  { name: 'Surface', token: '--color-surface', hex: '#FFFFFF' },
  { name: 'Border', token: '--color-border', hex: '#E2E8F0' },
  { name: 'Text Primary', token: '--color-text-primary', hex: '#0F172A' },
  { name: 'Text Secondary', token: '--color-text-secondary', hex: '#64748B' },
  { name: 'Muted', token: '--color-muted', hex: '#F1F5F9' },
  { name: 'Success', token: '--color-success', hex: '#16A34A' },
  { name: 'Warning', token: '--color-warning', hex: '#F59E0B' },
  { name: 'Danger', token: '--color-danger', hex: '#DC2626' },
]

const spacingScale = [
  { token: '--space-1', px: 4 },
  { token: '--space-2', px: 8 },
  { token: '--space-3', px: 12 },
  { token: '--space-4', px: 16 },
  { token: '--space-6', px: 24 },
  { token: '--space-8', px: 32 },
  { token: '--space-12', px: 48 },
  { token: '--space-16', px: 64 },
]

const sampleStudents = [
  { id: 1, code: 'SV240101', name: 'Nguyễn Minh Anh', classroom: 'CNTT-K24A', status: 'present', time: '07:58' },
  { id: 2, code: 'SV240102', name: 'Trần Gia Bảo', classroom: 'CNTT-K24A', status: 'late', time: '08:14' },
  { id: 3, code: 'SV240103', name: 'Lê Phương Chi', classroom: 'CNTT-K24A', status: 'excused', time: '—' },
  { id: 4, code: 'SV240104', name: 'Phạm Hoàng Duy', classroom: 'CNTT-K24A', status: 'absent', time: '—' },
  { id: 5, code: 'SV240105', name: 'Hoàng Khánh Linh', classroom: 'CNTT-K24A', status: 'pending', time: '—' },
]

export default function DevShowcase() {
  const toast = useToast()
  const [search, setSearch] = useState('')
  const [statusFilter, setStatusFilter] = useState('')
  const [checkedConsent, setCheckedConsent] = useState(true)
  const [modeRadio, setModeRadio] = useState('camera')
  const [autoSave, setAutoSave] = useState(true)
  const [activeTab, setActiveTab] = useState('overview')
  const [tableState, setTableState] = useState('data')
  const [page, setPage] = useState(1)
  const [modalOpen, setModalOpen] = useState(false)
  const [confirmOpen, setConfirmOpen] = useState(false)
  const [dismissedAlert, setDismissedAlert] = useState(false)

  const filtered = sampleStudents.filter((item) => {
    const matchesStatus = !statusFilter || item.status === statusFilter
    const term = search.trim().toLowerCase()
    const matchesSearch = !term || item.name.toLowerCase().includes(term) || item.code.toLowerCase().includes(term)
    return matchesStatus && matchesSearch
  })

  const tableColumns = [
    {
      key: 'name',
      header: 'Sinh viên',
      render: (row) => <StudentAvatar name={row.name} code={row.code} size="sm" />,
    },
    {
      key: 'classroom',
      header: 'Lớp sinh hoạt',
      render: (row) => <Badge tone="primary">{row.classroom}</Badge>,
    },
    { key: 'time', header: 'Giờ ghi nhận' },
    {
      key: 'status',
      header: 'Trạng thái',
      render: (row) => <AttendanceStatusBadge status={row.status} />,
    },
    {
      key: 'actions',
      header: 'Thao tác',
      align: 'right',
      render: (row) => (
        <div className="ds-showcase-row" style={{ justifyContent: 'flex-end', gap: 4 }}>
          <IconButton icon={Eye} label={`Xem hồ sơ ${row.name}`} size="sm" onClick={() => toast.info(`Đang xem hồ sơ mẫu: ${row.name}`)} />
          <IconButton icon={Pencil} label={`Sửa ${row.name}`} size="sm" onClick={() => toast.info(`Mở chỉnh sửa mẫu: ${row.code}`)} />
        </div>
      ),
    },
  ]

  return (
    <div className="ds-showcase">
      <header className="ds-showcase-header">
        <div className="ds-showcase-header-inner">
          <div className="ds-showcase-brand">
            <span className="cc-brand-mark"><ScanFace size={22} /></span>
            <div>
              <h1>Attendix Design System Showcase</h1>
              <p>Môi trường phát triển (DEV-only) · Dữ liệu mẫu cô lập · Phase 01</p>
            </div>
          </div>
          <Link to="/" className="ds-btn ds-btn--secondary ds-btn--sm">
            <ArrowLeft size={15} aria-hidden="true" /> Về ứng dụng
          </Link>
        </div>
      </header>

      <main className="ds-showcase-main" id="main" tabIndex={-1}>
        <Breadcrumb
          items={[
            { label: 'Attendix', to: '/' },
            { label: 'Phát triển (DEV)' },
            { label: 'Hệ thống thiết kế Phase 01' },
          ]}
        />

        {/* 1. Color Palette */}
        <section className="ds-showcase-section" aria-labelledby="sec-colors">
          <Card>
            <CardHeader title="1. Bảng màu (Color Palette)" description="Tất cả màu sắc được định nghĩa tập trung trong tokens.css." />
            <CardBody>
              <div className="ds-showcase-grid">
                {colorTokens.map((item) => (
                  <div className="ds-swatch" key={item.token}>
                    <div className="ds-swatch-color" style={{ background: item.hex }} />
                    <strong>{item.name}</strong>
                    <code>{item.token} · {item.hex}</code>
                  </div>
                ))}
              </div>
            </CardBody>
          </Card>
        </section>

        {/* 2. Typography & Spacing */}
        <section className="ds-showcase-grid--2" aria-label="Kiểu chữ và khoảng cách">
          <Card>
            <CardHeader title="2. Kiểu chữ (Be Vietnam Pro)" description="Hiển thị đầy đủ dấu tiếng Việt với hệ phân cấp rõ ràng." />
            <CardBody>
              <div className="ds-type-row">
                <span style={{ fontSize: 'var(--text-h1)', fontWeight: 'var(--weight-h1)', lineHeight: 'var(--leading-h1)' }}>
                  Heading 1 · Quản lý điểm danh
                </span>
                <span className="ds-type-meta">28px / 600</span>
              </div>
              <div className="ds-type-row">
                <span style={{ fontSize: 'var(--text-h2)', fontWeight: 'var(--weight-h2)', lineHeight: 'var(--leading-h2)' }}>
                  Heading 2 · Tổng quan chuyên cần
                </span>
                <span className="ds-type-meta">24px / 600</span>
              </div>
              <div className="ds-type-row">
                <span style={{ fontSize: 'var(--text-h3)', fontWeight: 'var(--weight-h3)', lineHeight: 'var(--leading-h3)' }}>
                  Heading 3 · Danh sách sinh viên
                </span>
                <span className="ds-type-meta">18px / 600</span>
              </div>
              <div className="ds-type-row">
                <span style={{ fontSize: 'var(--text-body)', fontWeight: 'var(--weight-body)' }}>
                  Body · Hệ thống hỗ trợ điểm danh bằng nhận diện khuôn mặt và xác nhận thủ công.
                </span>
                <span className="ds-type-meta">14px / 400</span>
              </div>
              <div className="ds-type-row">
                <span style={{ fontSize: 'var(--text-caption)', color: 'var(--color-text-secondary)' }}>
                  Caption · Cập nhật lần cuối: 08:15 · UTC+07:00
                </span>
                <span className="ds-type-meta">12px / 400</span>
              </div>
            </CardBody>
          </Card>

          <Card>
            <CardHeader title="3. Thang khoảng cách (Spacing Scale)" description="Hệ khoảng cách nhất quán từ 4px đến 64px." />
            <CardBody>
              <div style={{ display: 'grid', gap: 10 }}>
                {spacingScale.map((item) => (
                  <div className="ds-space-row" key={item.token}>
                    <code>{item.token}</code>
                    <span>{item.px}px</span>
                    <div className="ds-space-bar" style={{ width: `${item.px * 3}px`, maxWidth: '100%' }} />
                  </div>
                ))}
              </div>
            </CardBody>
          </Card>
        </section>

        {/* 3. Buttons & IconButtons */}
        <Card>
          <CardHeader title="4. Nút bấm (Button & IconButton)" description="Các biến thể, kích thước, trạng thái tải và vô hiệu hóa." />
          <CardBody>
            <div style={{ display: 'grid', gap: 16 }}>
              <div className="ds-showcase-row">
                <Button variant="primary" leftIcon={Plus}>Thêm sinh viên</Button>
                <Button variant="secondary" leftIcon={Download}>Xuất CSV</Button>
                <Button variant="outline">Xem chi tiết</Button>
                <Button variant="ghost">Hủy bỏ</Button>
                <Button variant="danger" leftIcon={Trash2}>Xóa hồ sơ</Button>
              </div>
              <div className="ds-showcase-row">
                <Button size="sm">Kích thước nhỏ</Button>
                <Button size="md">Kích thước vừa</Button>
                <Button size="lg">Kích thước lớn</Button>
                <Button loading>Đang lưu…</Button>
                <Button disabled>Vô hiệu hóa</Button>
              </div>
              <div className="ds-showcase-row">
                <IconButton icon={Eye} label="Xem chi tiết" variant="ghost" />
                <IconButton icon={Pencil} label="Chỉnh sửa" variant="outline" />
                <IconButton icon={Check} label="Xác nhận" variant="primary" />
                <IconButton icon={Trash2} label="Xóa" variant="danger" />
                <IconButton icon={Download} label="Đang tải" variant="outline" loading />
              </div>
            </div>
          </CardBody>
        </Card>

        {/* 4. Form Controls */}
        <Card>
          <CardHeader title="5. Điều khiển biểu mẫu (Form Controls)" description="Input, Select, Textarea, Checkbox, Radio, Switch và trạng thái lỗi." />
          <CardBody>
            <div className="ds-showcase-grid--2">
              <div style={{ display: 'grid', gap: 14 }}>
                <Input label="Họ và tên sinh viên" placeholder="Nhập họ và tên…" required helperText="Dùng đúng họ tên theo danh sách đào tạo." />
                <Input label="Mã sinh viên" defaultValue="SV240101" error="Mã sinh viên đã tồn tại trong hệ thống." />
                <Input label="Email nhà trường" value="disabled@campus.edu.vn" disabled readOnly />
                <Select
                  label="Lớp sinh hoạt"
                  placeholder="Chọn lớp sinh hoạt"
                  options={[
                    { value: 'IT401', label: 'IT401 · CNTT K24A' },
                    { value: 'IT305', label: 'IT305 · CNTT K24B' },
                  ]}
                  helperText="Chỉ hiển thị các lớp thuộc phạm vi phân quyền."
                />
              </div>
              <div style={{ display: 'grid', gap: 14, alignContent: 'start' }}>
                <Textarea label="Ghi chú duyệt hồ sơ" placeholder="Nhập lý do xác minh hoặc từ chối…" helperText="Tối thiểu 5 ký tự khi phê duyệt hoặc từ chối." />
                <Checkbox
                  label="Xác nhận đồng ý xử lý dữ liệu khuôn mặt"
                  description="Sinh viên có thể rút lại đồng ý bất kỳ lúc nào và chuyển sang điểm danh thủ công."
                  checked={checkedConsent}
                  onChange={(e) => setCheckedConsent(e.target.checked)}
                />
                <RadioGroup label="Phương thức điểm danh mặc định" inline>
                  <Radio name="mode" value="camera" label="Camera AI" checked={modeRadio === 'camera'} onChange={() => setModeRadio('camera')} />
                  <Radio name="mode" value="manual" label="Thủ công" checked={modeRadio === 'manual'} onChange={() => setModeRadio('manual')} />
                </RadioGroup>
                <Switch
                  label="Tự động kiểm tra trạng thái kết nối"
                  description="Hiển thị trạng thái API và dịch vụ AI trên thanh công cụ."
                  checked={autoSave}
                  onChange={setAutoSave}
                />
              </div>
            </div>
          </CardBody>
        </Card>

        {/* 5. StatCards & Attendance-specific Components */}
        <section className="ds-showcase-section" aria-label="Thẻ chỉ số và thành phần điểm danh">
          <div className="ds-showcase-grid--4">
            <StatCard label="Tổng sinh viên" value="1.248" hint="32 lớp sinh hoạt" icon={Users} tone="primary" />
            <StatCard label="Lớp sinh hoạt" value="32" hint="4 ngành đào tạo" icon={BookOpen} tone="info" />
            <StatCard label="Buổi điểm danh" value="186" hint="Trong học kỳ hiện tại" icon={CalendarCheck} tone="warning" />
            <StatCard label="Tỷ lệ chuyên cần" value="92,4%" hint="Có mặt & đi muộn" icon={Activity} tone="success" />
          </div>

          <div className="ds-showcase-grid--2">
            <AttendanceSummaryCard
              title="Tóm tắt buổi điểm danh (Mẫu)"
              description="CNTT-K24A · Lập trình web · 08:00"
              total={45}
              recognized={39}
              present={36}
              late={4}
              absent={3}
              excused={1}
              pending={1}
              headerAction={<AttendanceStatusBadge status="review" kind="session" />}
            />

            <Card>
              <CardHeader title="6. Trạng thái & Thành phần điểm danh" description="Badges, Avatars và CameraStatusIndicator." />
              <CardBody>
                <div style={{ display: 'grid', gap: 16 }}>
                  <div>
                    <p className="ds-field-label" style={{ marginBottom: 8 }}>Trạng thái điểm danh sinh viên</p>
                    <div className="ds-showcase-row">
                      <AttendanceStatusBadge status="present" />
                      <AttendanceStatusBadge status="late" />
                      <AttendanceStatusBadge status="absent" />
                      <AttendanceStatusBadge status="excused" />
                      <AttendanceStatusBadge status="pending" />
                    </div>
                  </div>
                  <div>
                    <p className="ds-field-label" style={{ marginBottom: 8 }}>Trạng thái buổi điểm danh</p>
                    <div className="ds-showcase-row">
                      <AttendanceStatusBadge status="ready" kind="session" />
                      <AttendanceStatusBadge status="running" kind="session" />
                      <AttendanceStatusBadge status="paused" kind="session" />
                      <AttendanceStatusBadge status="review" kind="session" />
                      <AttendanceStatusBadge status="saved" kind="session" />
                    </div>
                  </div>
                  <div>
                    <p className="ds-field-label" style={{ marginBottom: 8 }}>Chỉ báo Camera / AI</p>
                    <div className="ds-showcase-row">
                      <CameraStatusIndicator state="idle" />
                      <CameraStatusIndicator state="connecting" />
                      <CameraStatusIndicator state="active" detail="AI đang nhận frame" />
                      <CameraStatusIndicator state="reconnecting" />
                      <CameraStatusIndicator state="offline" />
                    </div>
                  </div>
                  <div>
                    <p className="ds-field-label" style={{ marginBottom: 8 }}>Avatar & StudentAvatar</p>
                    <div className="ds-showcase-row">
                      <Avatar name="Nguyễn Minh Anh" size="sm" tone="primary" />
                      <Avatar name="Trần Gia Bảo" size="md" tone="success" />
                      <Avatar name="Lê Phương Chi" size="lg" tone="warning" />
                      <StudentAvatar name="Phạm Hoàng Duy" code="SV240104 · CNTT-K24A" />
                    </div>
                  </div>
                </div>
              </CardBody>
            </Card>
          </div>
        </section>

        {/* 6. Tabs & DataTable */}
        <Card>
          <CardHeader
            title="7. Bảng dữ liệu (DataTable), FilterBar, Pagination & Tabs"
            description="Hỗ trợ trạng thái có dữ liệu, đang tải (Skeleton), trống (EmptyState) và lỗi (ErrorState)."
            action={
              <div className="ds-showcase-row">
                <Button size="sm" variant={tableState === 'data' ? 'primary' : 'secondary'} onClick={() => setTableState('data')}>Dữ liệu</Button>
                <Button size="sm" variant={tableState === 'loading' ? 'primary' : 'secondary'} onClick={() => setTableState('loading')}>Skeleton</Button>
                <Button size="sm" variant={tableState === 'empty' ? 'primary' : 'secondary'} onClick={() => setTableState('empty')}>Trống</Button>
                <Button size="sm" variant={tableState === 'error' ? 'primary' : 'secondary'} onClick={() => setTableState('error')}>Lỗi</Button>
              </div>
            }
          />
          <CardBody>
            <Tabs
              value={activeTab}
              onChange={setActiveTab}
              label="Nhóm hiển thị mẫu"
              tabs={[
                { value: 'overview', label: 'Danh sách điểm danh', count: filtered.length },
                { value: 'status', label: 'Nhãn trạng thái chung', count: 5 },
              ]}
            />
          </CardBody>
          {activeTab === 'overview' ? (
            <DataTable
              label="Bảng điểm danh mẫu"
              columns={tableColumns}
              data={tableState === 'empty' ? [] : filtered}
              loading={tableState === 'loading'}
              error={tableState === 'error' ? 'Không thể tải danh sách điểm danh từ máy chủ.' : null}
              onRetry={() => setTableState('data')}
              emptyTitle="Không tìm thấy sinh viên phù hợp"
              emptyDescription="Thử thay đổi từ khóa hoặc xóa bộ lọc trạng thái."
              emptyAction={<Button variant="secondary" size="sm" onClick={() => { setSearch(''); setStatusFilter(''); setTableState('data') }}>Xóa bộ lọc</Button>}
              toolbar={
                <FilterBar
                  hasActiveFilters={Boolean(search || statusFilter)}
                  onReset={() => { setSearch(''); setStatusFilter('') }}
                >
                  <SearchInput
                    label="Tìm sinh viên mẫu"
                    placeholder="Tìm tên hoặc mã sinh viên…"
                    value={search}
                    onChange={(e) => setSearch(e.target.value)}
                    onClear={() => setSearch('')}
                  />
                  <Select
                    label="Trạng thái"
                    showLabel={false}
                    value={statusFilter}
                    onChange={(e) => setStatusFilter(e.target.value)}
                    placeholder="Tất cả trạng thái"
                    options={[
                      { value: 'present', label: 'Có mặt' },
                      { value: 'late', label: 'Đi muộn' },
                      { value: 'absent', label: 'Vắng mặt' },
                      { value: 'excused', label: 'Vắng có phép' },
                      { value: 'pending', label: 'Chưa ghi nhận' },
                    ]}
                  />
                </FilterBar>
              }
              pagination={{
                result: { total: tableState === 'empty' ? 0 : filtered.length, page, page_size: 5 },
                noun: 'sinh viên',
                onChange: setPage,
              }}
            />
          ) : (
            <CardBody>
              <div className="ds-showcase-row">
                <StatusBadge tone="neutral">Mặc định</StatusBadge>
                <StatusBadge tone="primary">Đang xử lý</StatusBadge>
                <StatusBadge tone="success">Đã duyệt</StatusBadge>
                <StatusBadge tone="warning">Chờ xác minh</StatusBadge>
                <StatusBadge tone="danger">Từ chối</StatusBadge>
              </div>
            </CardBody>
          )}
        </Card>

        {/* 7. Dialogs, Toasts, Alerts & Loading/Empty/Error */}
        <section className="ds-showcase-grid--2" aria-label="Phản hồi và hộp thoại">
          <Card>
            <CardHeader title="8. Hộp thoại (Modal, ConfirmDialog) & Toast" description="Hỗ trợ phím Esc, focus trap và thông báo aria-live." />
            <CardBody>
              <div style={{ display: 'grid', gap: 12 }}>
                <div className="ds-showcase-row">
                  <Button variant="primary" onClick={() => setModalOpen(true)}>Mở Modal chuẩn</Button>
                  <Button variant="danger" onClick={() => setConfirmOpen(true)}>Mở ConfirmDialog</Button>
                </div>
                <div className="ds-showcase-row">
                  <Button variant="secondary" size="sm" onClick={() => toast.success('Đã lưu kết quả điểm danh thành công.', 'Thành công')}>Toast Thành công</Button>
                  <Button variant="secondary" size="sm" onClick={() => toast.warning('Còn 2 sinh viên chưa được xác nhận.', 'Cần lưu ý')}>Toast Cảnh báo</Button>
                  <Button variant="secondary" size="sm" onClick={() => toast.danger('Không thể kết nối tới dịch vụ nhận diện.', 'Lỗi hệ thống')}>Toast Lỗi</Button>
                  <Button variant="secondary" size="sm" onClick={() => toast.info('Đang đồng bộ danh sách lớp.')}>Toast Thông tin</Button>
                </div>
                {!dismissedAlert && (
                  <Alert tone="info" title="Lưu ý về xác minh AI" onDismiss={() => setDismissedAlert(true)}>
                    Nhận diện khuôn mặt chỉ đưa ra đề xuất; giảng viên luôn đối chiếu trước khi lưu chính thức.
                  </Alert>
                )}
                <Alert tone="success">Hồ sơ khuôn mặt đã được quản trị viên phê duyệt.</Alert>
                <Alert tone="warning">Phiên làm việc sẽ hết hạn sau 15 phút không hoạt động.</Alert>
                <Alert tone="danger">Tệp Excel nhập liệu có 3 dòng bị trùng mã sinh viên.</Alert>
              </div>
            </CardBody>
            <CardFooter>
              <Spinner label="Đang đồng bộ dữ liệu…" />
              <span className="ds-type-meta">prefers-reduced-motion được hỗ trợ</span>
            </CardFooter>
          </Card>

          <Card>
            <CardHeader title="9. Skeleton, EmptyState & ErrorState" description="Giảm nhảy bố cục (CLS) và cung cấp thao tác khôi phục." />
            <CardBody>
              <div style={{ display: 'grid', gap: 16 }}>
                <div className="ds-showcase-grid--2">
                  <SkeletonStatCard />
                  <SkeletonCard lines={2} />
                </div>
                <SkeletonTable columns={3} rows={2} />
                <ErrorState title="Không thể tải dữ liệu" onRetry={() => toast.info('Đã kích hoạt thử lại.')}>
                  Máy chủ không phản hồi. Kiểm tra kết nối mạng và thử lại.
                </ErrorState>
                <EmptyState
                  title="Chưa có buổi điểm danh"
                  description="Tạo buổi điểm danh mới để bắt đầu ghi nhận chuyên cần cho lớp học."
                  action={<Button size="sm" leftIcon={Plus} onClick={() => toast.info('Tạo buổi mẫu')}>Tạo buổi mới</Button>}
                />
              </div>
            </CardBody>
          </Card>
        </section>
      </main>

      {modalOpen && (
        <Modal
          title="Cấu hình buổi điểm danh (Mẫu)"
          description="Thay đổi thời gian cho phép đi muộn và cửa sổ nhận diện ổn định."
          onClose={() => setModalOpen(false)}
          footer={
            <>
              <Button variant="secondary" onClick={() => setModalOpen(false)}>Hủy</Button>
              <Button onClick={() => { setModalOpen(false); toast.success('Đã lưu cấu hình mẫu.') }}>Lưu thay đổi</Button>
            </>
          }
        >
          <div className="dialog-body edit-form">
            <Input label="Phút cho phép trước khi tính đi muộn" type="number" defaultValue="10" />
            <Input label="Cửa sổ nhận diện ổn định (giây)" type="number" defaultValue="8" />
          </div>
        </Modal>
      )}

      {confirmOpen && (
        <ConfirmDialog
          title="Xác nhận xóa dữ liệu mẫu"
          description="Thao tác này chỉ dùng để minh họa hộp thoại xác nhận nguy hiểm trong môi trường DEV."
          variant="danger"
          confirmLabel="Xóa ngay"
          onClose={() => setConfirmOpen(false)}
          onConfirm={() => { setConfirmOpen(false); toast.success('Đã xác nhận thao tác mẫu.') }}
        />
      )}
    </div>
  )
}
