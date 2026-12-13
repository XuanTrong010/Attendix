import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from 'react'
import { AlertTriangle, CheckCircle2, CircleAlert, Info, X } from 'lucide-react'
import { IconButton } from './button.jsx'

const ToastContext = createContext(null)

const toneIcons = {
  success: CheckCircle2,
  warning: AlertTriangle,
  danger: CircleAlert,
  info: Info,
}

export function ToastItem({ toast, onDismiss }) {
  const Icon = toneIcons[toast.tone] ?? Info
  const role = toast.tone === 'danger' ? 'alert' : 'status'

  return (
    <div className={`ds-toast ds-toast--${toast.tone ?? 'info'}`} role={role}>
      <Icon size={18} className="ds-toast-icon" aria-hidden="true" />
      <div className="ds-toast-content">
        {toast.title && <strong className="ds-toast-title">{toast.title}</strong>}
        {toast.message && <p className="ds-toast-message">{toast.message}</p>}
      </div>
      <IconButton
        icon={X}
        label="Đóng thông báo"
        size="sm"
        variant="ghost"
        className="ds-toast-close"
        onClick={() => onDismiss(toast.id)}
      />
    </div>
  )
}

export function ToastProvider({ children, maxToasts = 4 }) {
  const [toasts, setToasts] = useState([])
  const timers = useRef(new Map())
  const sequence = useRef(0)

  const dismiss = useCallback((id) => {
    const timer = timers.current.get(id)
    if (timer) {
      clearTimeout(timer)
      timers.current.delete(id)
    }
    setToasts((current) => current.filter((item) => item.id !== id))
  }, [])

  const push = useCallback((input) => {
    const options = typeof input === 'string' ? { message: input } : input
    const id = ++sequence.current
    const duration = options.duration ?? 4500
    const next = {
      id,
      tone: options.tone ?? 'info',
      title: options.title,
      message: options.message,
    }
    setToasts((current) => [...current.slice(-(maxToasts - 1)), next])
    if (duration > 0) {
      const timer = setTimeout(() => dismiss(id), duration)
      timers.current.set(id, timer)
    }
    return id
  }, [dismiss, maxToasts])

  useEffect(() => {
    const currentTimers = timers.current
    return () => {
      currentTimers.forEach((timer) => clearTimeout(timer))
      currentTimers.clear()
    }
  }, [])

  const api = useMemo(() => ({
    push,
    dismiss,
    success: (message, title) => push({ tone: 'success', title, message }),
    warning: (message, title) => push({ tone: 'warning', title, message }),
    danger: (message, title) => push({ tone: 'danger', title, message }),
    info: (message, title) => push({ tone: 'info', title, message }),
  }), [push, dismiss])

  return (
    <ToastContext.Provider value={api}>
      {children}
      <div className="ds-toast-viewport" aria-live="polite" aria-label="Thông báo hệ thống">
        {toasts.map((toast) => (
          <ToastItem key={toast.id} toast={toast} onDismiss={dismiss} />
        ))}
      </div>
    </ToastContext.Provider>
  )
}

export function useToast() {
  const context = useContext(ToastContext)
  if (!context) {
    throw new Error('useToast phải được sử dụng bên trong ToastProvider.')
  }
  return context
}
