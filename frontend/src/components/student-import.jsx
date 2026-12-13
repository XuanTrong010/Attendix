import { useState } from 'react'
import { api, apiPath } from '../api.js'
import { useAction } from '../hooks/remote.js'
import { Pagination } from './management.jsx'
import { Alert, Button, ErrorState, Input, Modal, StatusBadge, Table } from './ui/index.js'

const pageSize = 20

export default function StudentImport({ classroom, onClose, onImport }) {
  const [file, setFile] = useState(null)
  const [preview, setPreview] = useState(null)
  const [page, setPage] = useState(1)
  const { busy, error, run, clearError } = useAction()
  const changed = error?.code === 'import_changed'
  const confirmable = !!preview?.token && error?.status !== 409

  function send(step, onSuccess) {
    const body = new FormData()
    body.set('file', file)
    if (step === 'confirm') body.set('token', preview.token)
    run(() => api(apiPath(`/students/import/${step}`, { class_id: classroom?.id }), { method: 'POST', body }), onSuccess)
  }

  return (
    <Modal
      title="Nhập sinh viên từ Excel"
      description={classroom ? `Phạm vi nhập: ${classroom.class_code} · ${classroom.name}` : 'Kiểm tra dữ liệu xem trước trước khi xác nhận lưu.'}
      onClose={onClose}
      busy={busy}
      size="lg"
    >
      <div className="dialog-body profile-body">
        <Alert tone="info">
          Dùng trang tính đầu tiên của tệp <code>.xlsx</code>, tối đa 2 MiB và 1.000 dòng. Dòng tiêu đề gồm{' '}
          <code>student_code</code>, <code>full_name</code>, <code>major</code>, <code>cohort</code> và <code>class_code</code>.
        </Alert>

        <Input
          label="Tệp Excel (.xlsx)"
          type="file"
          accept=".xlsx"
          disabled={busy}
          onChange={(event) => {
            setFile(event.target.files?.[0] ?? null)
            setPreview(null)
            clearError()
          }}
        />

        {error && <ErrorState>{error.message}</ErrorState>}

        {preview && (
          <div className="card">
            <div className="import-counts" aria-live="polite">
              <StatusBadge tone="success">
                {preview.valid_count - (changed ? Object.keys(error.fields).length : 0)} dòng hợp lệ
              </StatusBadge>
              <StatusBadge tone={preview.error_count + (changed ? Object.keys(error.fields).length : 0) > 0 ? 'danger' : 'neutral'}>
                {preview.error_count + (changed ? Object.keys(error.fields).length : 0)} dòng lỗi
              </StatusBadge>
            </div>
            <Table
              label="Xem trước tệp Excel"
              className="import-table"
              columns={['Dòng', 'Mã SV', 'Kiểm tra', 'Họ và tên', 'Ngành', 'Khóa', 'Lớp']}
            >
              {preview.rows.slice((page - 1) * pageSize, page * pageSize).map((row) => {
                const issue = (changed ? error.fields[String(row.row)] : null) || row.errors.join(' · ')
                return (
                  <tr key={row.row}>
                    <td>{row.row}</td>
                    <td><strong>{row.student_code}</strong></td>
                    <td>
                      {issue ? (
                        <span className="ds-field-error">{issue}</span>
                      ) : (
                        <StatusBadge tone="success" size="sm">Hợp lệ</StatusBadge>
                      )}
                    </td>
                    <td>{row.full_name}</td>
                    <td>{row.major}</td>
                    <td>{row.cohort}</td>
                    <td>{row.class_code}</td>
                  </tr>
                )
              })}
            </Table>
            <Pagination result={{ total: preview.rows.length, page, page_size: pageSize }} noun="dòng" onChange={setPage} />
          </div>
        )}

        <div className="dialog-actions">
          <Button variant="secondary" onClick={onClose} disabled={busy}>Hủy</Button>
          <Button
            variant="secondary"
            disabled={!file || busy}
            loading={busy && !preview}
            onClick={() => {
              setPreview(null)
              send('preview', (result) => {
                setPreview(result)
                setPage(1)
              })
            }}
          >
            Xem trước
          </Button>
          <Button
            loading={busy && Boolean(preview)}
            disabled={!confirmable || busy}
            onClick={() => send('confirm', ({ imported_count: count }) => onImport(count))}
          >
            Xác nhận nhập
          </Button>
        </div>
      </div>
    </Modal>
  )
}
