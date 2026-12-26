import { memo, useEffect, useId, useRef, useState } from 'react'
import {
  ChevronDown,
  KeyRound,
  LogOut,
  Menu,
  PanelLeftClose,
  PanelLeftOpen,
} from 'lucide-react'
import { useQuery } from '../../hooks/remote.js'
import { AttendixMark, Avatar, Breadcrumb, ErrorState, IconButton, Loading, StatusBadge } from '../ui/index.js'
import { PasswordEditor } from '../admin-area.jsx'
import { ROLE_LABELS } from './navigation.js'
import { ThemeSwitcher } from './ThemeSwitcher.jsx'

export const ServiceStatus = memo(function ServiceStatus({ ai = false, inverted = false }) {
  const [status, setStatus] = useState('checking')

  useEffect(() => {
    let controller
    let cancelled = false
    function check() {
      controller = new AbortController()
      const timeout = setTimeout(() => controller.abort(), 5000)
      fetch(ai ? '/api/health/ai' : '/api/health', { signal: controller.signal })
        .then(async (response) => {
          const health = response.ok ? await response.json() : null
          if (!cancelled) {
            setStatus(
              health?.status === (ai ? 'ready' : 'ok')
                ? 'online'
                : ai && health?.status === 'unavailable'
                  ? 'unavailable'
                  : 'offline',
            )
          }
        })
        .catch(() => {
          if (!cancelled) setStatus('offline')
        })
        .finally(() => clearTimeout(timeout))
    }
    check()
    const interval = setInterval(check, 45000)
    return () => {
      cancelled = true
      clearInterval(interval)
      controller?.abort()
    }
  }, [ai])

  if (status === 'online' || status === 'checking') {
    return null
  }

  const label = ai
    ? {
        unavailable: 'AI chưa sẵn sàng',
        offline: 'Mất kết nối AI',
      }[status]
    : 'Mất kết nối API'

  const shortLabel = ai
    ? (status === 'unavailable' ? 'AI !' : 'AI lỗi')
    : 'API lỗi'
  const tone = status === 'offline' ? 'offline' : 'warning'

  return (
    <span
      className={`cc-service-pill cc-service-pill--${tone} ${inverted ? 'cc-service-pill--inverted' : ''}`.trim()}
      role="alert"
      title={label}
    >
      <span className="cc-service-dot" aria-hidden="true" />
      <span className="cc-service-full">{label}</span>
      <span className="cc-service-short" aria-hidden="true">{shortLabel}</span>
    </span>
  )
})

export function UserMenu({ session }) {
  const containerRef = useRef(null)
  const triggerRef = useRef(null)
  const menuRef = useRef(null)
  const menuId = useId()
  const [open, setOpen] = useState(false)
  const [editing, setEditing] = useState(false)
  const profile = useQuery(open ? '/auth/profile' : null)
  const { username, role } = session.active
  const displayName = profile.data?.full_name || username
  const roleLabel = ROLE_LABELS[role] || role

  useEffect(() => {
    if (!open) return
    const firstItem = menuRef.current?.querySelector('[role="menuitem"]:not(:disabled)')
    firstItem?.focus()
    const handlePointerDown = (event) => {
      if (containerRef.current && !containerRef.current.contains(event.target)) {
        setOpen(false)
      }
    }
    const handleKeyDown = (event) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        setOpen(false)
        triggerRef.current?.focus()
      }
    }
    document.addEventListener('pointerdown', handlePointerDown)
    document.addEventListener('keydown', handleKeyDown)
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown)
      document.removeEventListener('keydown', handleKeyDown)
    }
  }, [open])

  function handleMenuKeyDown(event) {
    if (!['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return
    const items = [...(menuRef.current?.querySelectorAll('[role="menuitem"]:not(:disabled)') ?? [])]
    if (!items.length) return
    event.preventDefault()
    const currentIndex = items.indexOf(document.activeElement)
    let nextIndex = 0
    if (event.key === 'ArrowDown') nextIndex = (currentIndex + 1) % items.length
    else if (event.key === 'ArrowUp') nextIndex = (currentIndex - 1 + items.length) % items.length
    else if (event.key === 'Home') nextIndex = 0
    else if (event.key === 'End') nextIndex = items.length - 1
    items[nextIndex]?.focus()
  }

  return (
    <>
      <div className="cc-user-menu" ref={containerRef}>
        <button
          ref={triggerRef}
          type="button"
          className="cc-user-trigger"
          aria-label="Menu tài khoản người dùng"
          aria-haspopup="menu"
          aria-expanded={open}
          aria-controls={open ? menuId : undefined}
          onClick={() => setOpen((value) => !value)}
        >
          <Avatar name={displayName} size="sm" tone="primary" />
          <span className="cc-user-meta">
            <span className="cc-user-name">{displayName}</span>
            <span className="cc-user-role">{roleLabel}</span>
          </span>
          <ChevronDown
            size={15}
            className={`cc-user-chevron ${open ? 'cc-user-chevron--open' : ''}`.trim()}
            aria-hidden="true"
          />
        </button>

        {open && (
          <div
            ref={menuRef}
            id={menuId}
            className="cc-user-popover"
            role="menu"
            aria-label="Tùy chọn tài khoản"
            onKeyDown={handleMenuKeyDown}
          >
            <div className="cc-user-popover-head">
              <Avatar name={displayName} size="md" tone="primary" />
              <div className="cc-user-popover-info">
                <strong>{displayName}</strong>
                <span>@{username}</span>
                <div className="cc-user-popover-badge">
                  <StatusBadge tone="primary" size="sm" dot={false}>{roleLabel}</StatusBadge>
                </div>
              </div>
            </div>
            {profile.loading && (
              <div className="cc-user-popover-status">
                <Loading>Đang tải hồ sơ…</Loading>
              </div>
            )}
            {profile.error && (
              <div className="cc-user-popover-status">
                <ErrorState>Không tải được chi tiết hồ sơ.</ErrorState>
              </div>
            )}
            <div className="cc-user-popover-actions">
              <button
                type="button"
                role="menuitem"
                className="cc-menu-item"
                onClick={() => {
                  setOpen(false)
                  setEditing(true)
                }}
              >
                <KeyRound size={16} aria-hidden="true" />
                <span>Đổi mật khẩu</span>
              </button>
              <button
                type="button"
                role="menuitem"
                className="cc-menu-item cc-menu-item--danger"
                disabled={session.busy}
                onClick={session.logout}
              >
                <LogOut size={16} aria-hidden="true" />
                <span>{session.busy ? 'Đang đăng xuất…' : 'Đăng xuất'}</span>
              </button>
            </div>
            {session.logoutError && (
              <div className="cc-user-popover-status">
                <ErrorState>{session.logoutError.message}</ErrorState>
              </div>
            )}
          </div>
        )}
      </div>

      {editing && (
        <PasswordEditor
          onClose={() => {
            setEditing(false)
            triggerRef.current?.focus()
          }}
          onChanged={session.passwordChanged}
        />
      )}
    </>
  )
}

export function Header({
  role,
  title,
  breadcrumbs,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onOpenMobile,
  session,
}) {
  return (
    <header className="cc-header">
      <div className="cc-header-left">
        <IconButton
          icon={Menu}
          label="Mở menu điều hướng"
          variant="ghost"
          className="cc-header-mobile-trigger"
          aria-haspopup="dialog"
          aria-expanded={mobileOpen}
          onClick={onOpenMobile}
        />
        <IconButton
          icon={collapsed ? PanelLeftOpen : PanelLeftClose}
          label={collapsed ? 'Mở rộng thanh điều hướng' : 'Thu gọn thanh điều hướng'}
          variant="ghost"
          className="cc-header-collapse-trigger"
          aria-expanded={!collapsed}
          onClick={onToggleCollapse}
        />
        <div className="cc-header-context">
          <Breadcrumb items={breadcrumbs} className="cc-header-breadcrumb" />
          <span className="cc-header-mobile-brand">
            <AttendixMark size={24} className="cc-header-mobile-logo" />
            <span className="cc-header-mobile-title" aria-current="page">{title}</span>
          </span>
        </div>
      </div>

      <div className="cc-header-right">
        <div className="cc-header-services" aria-label="Cảnh báo dịch vụ hệ thống">
          <ServiceStatus inverted />
          {(role === 'admin' || role === 'teacher') && <ServiceStatus ai inverted />}
        </div>
        <ThemeSwitcher variant="header" />
        {session.active && <UserMenu session={session} />}
      </div>
    </header>
  )
}
