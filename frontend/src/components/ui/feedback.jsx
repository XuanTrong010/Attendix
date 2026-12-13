import { useEffect, useId, useRef } from 'react'
import { AlertTriangle, CheckCircle2, CircleAlert, Inbox, Info, LoaderCircle, RefreshCw, X } from 'lucide-react'
import { Button, IconButton } from './button.jsx'

export function Spinner({ size = 'md', label, className = '' }) {
  const px = size === 'sm' ? 15 : size === 'lg' ? 24 : 18
  return (
    <span className={`loading ds-spinner ds-spinner--${size} ${className}`.trim()} role="status">
      <LoaderCircle size={px} className="ds-spin" aria-hidden="true" />
      {label && <span>{label}</span>}
    </span>
  )
}

export function Loading({ children = 'Đang tải…', size = 'sm', className = '' }) {
  return <Spinner size={size} label={children} className={className} />
}

const alertIcons = {
  info: Info,
  success: CheckCircle2,
  warning: AlertTriangle,
  danger: CircleAlert,
}

export function Alert({
  tone = 'info',
  title,
  children,
  action,
  onDismiss,
  className = '',
}) {
  const Icon = alertIcons[tone] ?? Info
  const role = tone === 'danger' || tone === 'warning' ? 'alert' : 'status'
  return (
    <div className={`ds-alert ds-alert--${tone} ${className}`.trim()} role={role}>
      <Icon size={18} className="ds-alert-icon" aria-hidden="true" />
      <div className="ds-alert-body">
        {title && <strong className="ds-alert-title">{title}</strong>}
        {children && <div className="ds-alert-content">{children}</div>}
        {action && <div className="ds-alert-action">{action}</div>}
      </div>
      {onDismiss && (
        <IconButton
          icon={X}
          label="Đóng thông báo"
          size="sm"
          variant="ghost"
          className="ds-alert-dismiss"
          onClick={onDismiss}
        />
      )}
    </div>
  )
}

export function Modal({
  title,
  description,
  onClose,
  children,
  footer,
  drawer = false,
  busy = false,
  wide = false,
  size,
}) {
  const dialogRef = useRef(null)
  const titleId = useId()
  const descId = useId()
  const resolvedSize = size ?? (wide ? 'lg' : 'md')

  useEffect(() => {
    const dialog = dialogRef.current
    const previousFocus = document.activeElement
    if (dialog && !dialog.open) dialog.showModal()
    return () => {
      if (dialog?.open) dialog.close()
      if (previousFocus && typeof previousFocus.focus === 'function') {
        previousFocus.focus()
      }
    }
  }, [])

  return (
    <dialog
      ref={dialogRef}
      className={
        drawer
          ? 'dialog drawer ds-dialog ds-drawer'
          : `dialog ds-dialog ds-dialog--${resolvedSize} ${resolvedSize === 'lg' ? 'dialog--wide' : ''}`.trim()
      }
      aria-labelledby={titleId}
      aria-describedby={description ? descId : undefined}
      onCancel={(event) => {
        if (event.target !== event.currentTarget) return
        event.preventDefault()
        if (!busy) onClose?.()
      }}
      onClick={(event) => {
        if (!busy && event.target === event.currentTarget) onClose?.()
      }}
    >
      <div className="dialog-panel ds-dialog-panel">
        <div className="dialog-header ds-dialog-header">
          <div className="ds-dialog-heading">
            <h2 id={titleId}>{title}</h2>
            {description && <p id={descId} className="ds-dialog-desc">{description}</p>}
          </div>
          <Button variant="icon" aria-label="Đóng hộp thoại" onClick={onClose} disabled={busy} autoFocus>
            <X size={19} aria-hidden="true" />
          </Button>
        </div>
        {children}
        {footer && <div className="ds-dialog-footer">{footer}</div>}
      </div>
    </dialog>
  )
}

export const Dialog = Modal

export function ConfirmDialog({
  title,
  description,
  children,
  confirmLabel = 'Xác nhận',
  cancelLabel = 'Hủy',
  variant = 'primary',
  busy = false,
  loading = false,
  error,
  onConfirm,
  onClose,
}) {
  const isBusy = busy || loading
  return (
    <Modal title={title} onClose={onClose} busy={isBusy} size="sm">
      <div className="dialog-body edit-form ds-confirm-body">
        {description && <p className="operation-copy">{description}</p>}
        {children}
        {error && <ErrorState>{typeof error === 'string' ? error : error.message}</ErrorState>}
        <div className="dialog-actions">
          <Button variant="secondary" onClick={onClose} disabled={isBusy}>{cancelLabel}</Button>
          <Button variant={variant === 'danger' ? 'danger' : 'primary'} onClick={onConfirm} loading={isBusy}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </Modal>
  )
}

export function Skeleton({ width, height, radius, circle = false, className = '' }) {
  return (
    <span
      className={`ds-skeleton ${circle ? 'ds-skeleton--circle' : ''} ${className}`.trim()}
      style={{
        width,
        height,
        borderRadius: circle ? '9999px' : radius,
      }}
      aria-hidden="true"
    />
  )
}

export function SkeletonText({ lines = 3, className = '' }) {
  return (
    <div className={`ds-skeleton-stack ${className}`.trim()} aria-hidden="true">
      {Array.from({ length: lines }).map((_, idx) => (
        <Skeleton
          key={idx}
          height="12px"
          width={idx === lines - 1 ? '68%' : '100%'}
        />
      ))}
    </div>
  )
}

export function SkeletonCard({ lines = 3, className = '' }) {
  return (
    <div className={`card ds-card ds-skeleton-card ${className}`.trim()} aria-hidden="true">
      <div className="ds-skeleton-card-head">
        <Skeleton width="38px" height="38px" radius="8px" />
        <div className="ds-skeleton-stack" style={{ flex: 1 }}>
          <Skeleton width="45%" height="14px" />
          <Skeleton width="70%" height="11px" />
        </div>
      </div>
      <SkeletonText lines={lines} />
    </div>
  )
}

export function SkeletonStatCard({ className = '' }) {
  return (
    <div className={`card ds-card ds-stat-card ${className}`.trim()} aria-hidden="true">
      <div className="ds-stat-top">
        <Skeleton width="90px" height="13px" />
        <Skeleton width="34px" height="34px" radius="8px" />
      </div>
      <Skeleton width="72px" height="28px" className="ds-mt-3" />
      <Skeleton width="120px" height="11px" className="ds-mt-2" />
    </div>
  )
}

export function SkeletonTable({ columns = 4, rows = 5, className = '' }) {
  return (
    <div className={`ds-skeleton-table ${className}`.trim()} aria-hidden="true">
      <div className="ds-skeleton-row ds-skeleton-row--head" style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}>
        {Array.from({ length: columns }).map((_, colIdx) => (
          <Skeleton key={colIdx} height="12px" width="65%" />
        ))}
      </div>
      {Array.from({ length: rows }).map((_, rowIdx) => (
        <div key={rowIdx} className="ds-skeleton-row" style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}>
          {Array.from({ length: columns }).map((_, colIdx) => (
            <Skeleton key={colIdx} height="13px" width={colIdx === 0 ? '82%' : '68%'} />
          ))}
        </div>
      ))}
    </div>
  )
}

export function EmptyState({ title, description, icon: Icon = Inbox, action, children, className = '' }) {
  return (
    <div className={`empty-state ds-empty-state ${className}`.trim()}>
      <span className="ds-icon-tile ds-icon-tile--primary ds-icon-tile--lg" aria-hidden="true">
        <Icon size={22} />
      </span>
      <h3>{title}</h3>
      {description && <p>{description}</p>}
      {(action || children) && <div className="ds-empty-actions">{action || children}</div>}
    </div>
  )
}

export function ErrorState({ title, children, message, onRetry, retryLabel = 'Thử lại', className = '' }) {
  const content = children ?? message
  return (
    <div className={`error-state ds-error-state ${className}`.trim()} role="alert">
      <CircleAlert size={18} className="ds-error-icon" aria-hidden="true" />
      <div className="ds-error-body">
        {title && <strong className="ds-error-title">{title}</strong>}
        <div className="ds-error-text">{content}</div>
      </div>
      {onRetry && (
        <Button variant="secondary" size="sm" leftIcon={RefreshCw} onClick={onRetry}>
          {retryLabel}
        </Button>
      )}
    </div>
  )
}
