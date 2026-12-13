import { useState } from 'react'
import { api } from '../api.js'
import { useAction } from '../hooks/remote.js'
import { classOption } from './student-editor.jsx'
import { Alert, Button, Checkbox, ErrorState, Modal, Select } from './ui/index.js'

export default function StudentTransfer({ student, classes, onClose, onSave }) {
  const [target, setTarget] = useState('')
  const [confirmed, setConfirmed] = useState(false)
  const { busy, error, run, clearError } = useAction()
  const previous = student.classroom
  const options = classes.filter(({ id }) => id !== previous?.id)

  function submit(event) {
    event.preventDefault()
    if (!confirmed || !target) return
    run(
      () =>
        api(`/students/${student.id}/transfer`, {
          method: 'POST',
          body: { from_class_id: previous?.id ?? null, to_class_id: Number(target) },
        }),
      onSave,
    )
  }

  return (
    <Modal
      title="Chuyển lớp chính"
      description={`${student.full_name} · ${student.student_code}`}
      onClose={onClose}
      busy={busy}
      size="sm"
    >
      <form className="dialog-body edit-form" onSubmit={submit}>
        <div className="cc-review-box">
          <strong>Lớp hiện tại</strong>
          <p>{previous ? classOption(previous) : 'Chưa có lớp chính'}</p>
        </div>

        <Select
          label="Lớp mới"
          value={target}
          disabled={busy || !options.length}
          required
          placeholder="Chọn lớp sinh hoạt"
          options={options.map((item) => ({ value: item.id, label: classOption(item) }))}
          onChange={(event) => {
            setTarget(event.target.value)
            setConfirmed(false)
            clearError()
          }}
        />

        {!options.length && <Alert tone="warning">Cần có ít nhất một lớp khác để chuyển sinh viên.</Alert>}

        <Checkbox
          label="Tôi xác nhận chuyển lớp chính cho sinh viên"
          description="Lịch sử điểm danh trước đó vẫn được bảo toàn."
          required
          checked={confirmed}
          disabled={busy || !target}
          onChange={(event) => setConfirmed(event.target.checked)}
        />

        {error && <ErrorState>{error.message}</ErrorState>}

        <div className="dialog-actions">
          <Button variant="secondary" onClick={onClose} disabled={busy}>Hủy</Button>
          <Button type="submit" loading={busy} disabled={!target || !confirmed}>
            Xác nhận chuyển lớp
          </Button>
        </div>
      </form>
    </Modal>
  )
}
