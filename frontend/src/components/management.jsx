import { useState } from 'react'
import { api } from '../api.js'
import { useAction } from '../hooks/remote.js'
import {
  Alert,
  Button,
  ConfirmDialog,
  ErrorState,
  Input,
  Loading,
  Modal,
  Pagination,
  Select,
  StatusBadge,
} from './ui/index.js'

export { Pagination }

export function PageHeader({ title, description, actions, children }) {
  const right = actions ?? children
  return (
    <header className="cc-page-header">
      <div className="cc-page-header-text">
        <h1>{title}</h1>
        {description && <p>{description}</p>}
      </div>
      {right && <div className="cc-page-header-actions">{right}</div>}
    </header>
  )
}

export function QueryState({ query, skeleton, children }) {
  if (query.error) {
    return (
      <div className="cc-query-state">
        <ErrorState onRetry={query.refresh}>{query.error.message}</ErrorState>
      </div>
    )
  }
  if (!query.data) {
    if (skeleton) {
      return <div className="cc-query-skeleton" aria-busy="true">{skeleton}</div>
    }
    return (
      <div className="cc-query-state" aria-busy="true">
        <Loading />
      </div>
    )
  }
  return children(query.data)
}

export function SuccessNotice({ children }) {
  if (!children) return null
  return <Alert tone="success">{children}</Alert>
}

export function FaceStatus({ status }) {
  const labels = {
    pending_ai: ['warning', 'Chờ AI xử lý'],
    registered: ['success', 'Đã duyệt khuôn mặt'],
    failed: ['danger', 'Xử lý thất bại'],
    pending_review: ['warning', 'Chờ admin duyệt'],
    rejected: ['danger', 'Đã từ chối'],
    incomplete: ['warning', 'Chưa đủ ảnh'],
    no_images: ['neutral', 'Chưa có ảnh'],
  }
  const [tone, label] = labels[status] ?? labels.no_images
  return <StatusBadge tone={tone}>{label}</StatusBadge>
}

export function EntityEditor({ fields, values, defaults, title, description, path, onClose, onSave }) {
  const [form, setForm] = useState(() =>
    Object.fromEntries(fields.map(({ name }) => [name, String((values ?? defaults)?.[name] ?? '')])),
  )
  const { busy, error, run, clearError } = useAction()

  function submit(event) {
    event.preventDefault()
    const body = Object.fromEntries(
      fields.map(({ name, serialize }) => {
        const value = form[name].trim()
        return [name, serialize ? serialize(value) : value]
      }),
    )
    run(() => api(path, { method: values ? 'PUT' : 'POST', body }), onSave)
  }

  return (
    <Modal title={title} description={description} onClose={onClose} busy={busy}>
      <form className="dialog-body edit-form" onSubmit={submit}>
        {fields.map(({ name, label, type, maxLength, required, options, step, helperText }) => {
          const fieldError = error?.fields?.[name]
          const sharedProps = {
            label,
            name,
            value: form[name],
            required,
            disabled: busy,
            helperText,
            error: fieldError,
            onChange: (event) => {
              setForm({ ...form, [name]: event.target.value })
              clearError()
            },
          }
          return (
            <div key={name}>
              {options ? (
                <Select {...sharedProps} placeholder={`Chọn ${label.toLowerCase()}`} options={options} />
              ) : (
                <Input {...sharedProps} type={type} maxLength={maxLength} step={step} />
              )}
            </div>
          )
        })}
        {error && <ErrorState>{error.message}</ErrorState>}
        <div className="dialog-actions">
          <Button variant="secondary" onClick={onClose} disabled={busy}>Hủy</Button>
          <Button type="submit" loading={busy}>Lưu</Button>
        </div>
      </form>
    </Modal>
  )
}

export function DeleteConfirmation({ title, children, onClose, perform, onSuccess, label = 'Xóa' }) {
  const { busy, error, run } = useAction()
  return (
    <ConfirmDialog
      title={title}
      variant="danger"
      confirmLabel={label}
      loading={busy}
      error={error}
      onClose={onClose}
      onConfirm={() => run(perform, onSuccess)}
    >
      <p className="operation-copy">{children}</p>
    </ConfirmDialog>
  )
}
