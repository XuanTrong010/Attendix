import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { ArrowLeft, ScanFace } from 'lucide-react'
import { api } from '../api.js'
import { PageHeader, QueryState } from '../components/management.jsx'
import {
  Alert,
  Button,
  Card,
  CardBody,
  CardHeader,
  EmptyState,
  ErrorState,
  Input,
  Select,
  SkeletonText,
  StatusBadge,
  Table,
  buttonClass,
} from '../components/ui/index.js'
import { useAction, useQuery } from '../hooks/remote.js'

function FramePreview({ file, result }) {
  const [url, setUrl] = useState('')
  useEffect(() => {
    const source = URL.createObjectURL(file)
    setUrl(source)
    return () => URL.revokeObjectURL(source)
  }, [file])

  return (
    <figure className="frame-visual">
      {url && <img src={url} alt="Frame đang kiểm thử" />}
      {result?.faces.map(({ bounding_box: box, status }, index) => (
        <span
          key={index}
          aria-hidden="true"
          className={`frame-box frame-box--${status}`}
          style={{
            left: `${(100 * box.x) / result.image_width}%`,
            top: `${(100 * box.y) / result.image_height}%`,
            width: `${(100 * box.width) / result.image_width}%`,
            height: `${(100 * box.height) / result.image_height}%`,
          }}
        >
          <span>{index + 1}</span>
        </span>
      ))}
    </figure>
  )
}

export default function FrameTest({ role }) {
  const [classId, setClassId] = useState('')
  const [file, setFile] = useState(null)
  const [result, setResult] = useState(null)
  const classes = useQuery(role === 'admin' ? '/classes' : null)
  const { busy, error, run, clearError } = useAction()

  if (role !== 'admin') {
    return (
      <Card>
        <EmptyState icon={ScanFace} title="Cần quyền quản trị để kiểm thử nhận diện" />
      </Card>
    )
  }

  function submit(event) {
    event.preventDefault()
    if (!file || !classId) return
    setResult(null)
    const body = new FormData()
    body.set('frame', file)
    run(() => api(`/classes/${classId}/face-recognition/test`, { method: 'POST', body }), setResult)
  }

  return (
    <div className="cc-page">
      <PageHeader
        title="Kiểm thử nhận diện frame"
        description="So khớp một ảnh JPEG với hồ sơ khuôn mặt đã duyệt của lớp sinh hoạt được chọn."
        actions={
          <Link className={buttonClass('secondary', '', 'sm')} to="/diem-danh">
            <ArrowLeft size={15} aria-hidden="true" /> Về Điểm danh
          </Link>
        }
      />

      <Card>
        <CardHeader
          title="Thông tin kiểm thử"
          description="Kết quả chỉ hiển thị trong phiên kiểm thử này và không tạo bản ghi điểm danh."
        />
        <QueryState query={classes} skeleton={<CardBody><SkeletonText lines={3} /></CardBody>}>
          {({ items }) => (
            <CardBody>
              <form className="edit-form" onSubmit={submit}>
                <Select
                  label="Lớp sinh hoạt"
                  required
                  value={classId}
                  disabled={busy}
                  placeholder="Chọn lớp sinh hoạt"
                  options={items.map((item) => ({ value: item.id, label: `${item.class_code} · ${item.name}` }))}
                  onChange={(event) => {
                    setClassId(event.target.value)
                    setResult(null)
                    clearError()
                  }}
                />
                {!items.length && <Alert tone="warning">Tạo lớp sinh hoạt trước khi kiểm thử nhận diện.</Alert>}
                <Input
                  label="Tệp ảnh JPEG"
                  type="file"
                  accept="image/jpeg,.jpg,.jpeg"
                  helperText="Hỗ trợ ảnh JPEG, dung lượng tối đa 10 MiB và độ phân giải tối đa 25 megapixel."
                  disabled={busy}
                  onChange={(event) => {
                    setFile(event.target.files?.[0] ?? null)
                    setResult(null)
                    clearError()
                  }}
                />
                {error && <ErrorState>{error.message}</ErrorState>}
                <div className="dialog-actions">
                  <Button type="submit" leftIcon={ScanFace} loading={busy} disabled={!classId || !file}>
                    Kiểm thử nhận diện
                  </Button>
                </div>
              </form>
            </CardBody>
          )}
        </QueryState>
      </Card>

      {file && (
        <Card>
          <CardHeader
            title="Kết quả khung hình kiểm thử"
            description={result?.model_version ? `Phiên bản mô hình: ${result.model_version}` : 'Chưa chạy kiểm thử'}
          />
          <CardBody>
            <FramePreview file={file} result={result} />
          </CardBody>
          {result?.faces.length > 0 && (
            <Table
              label="Kết quả nhận diện"
              className="academic-table"
              columns={['Vị trí', 'Mã sinh viên', 'Họ và tên', 'Độ tương đồng', 'Kết quả']}
            >
              {result.faces.map((face, index) => (
                <tr key={index}>
                  <td>#{index + 1}</td>
                  <td>{face.student_code ?? '—'}</td>
                  <td><strong>{face.full_name ?? '—'}</strong></td>
                  <td className="cc-stat-num">{face.similarity?.toFixed(3) ?? '—'}</td>
                  <td>
                    <StatusBadge tone={face.status === 'matched' ? 'success' : 'neutral'} size="sm">
                      {face.status === 'matched' ? 'Đã khớp' : 'Chưa xác định'}
                    </StatusBadge>
                  </td>
                </tr>
              ))}
            </Table>
          )}
          {result && !result.faces.length && <EmptyState title="Không phát hiện khuôn mặt" icon={ScanFace} />}
        </Card>
      )}
    </div>
  )
}
