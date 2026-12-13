import { memo, useEffect, useId, useRef } from 'react'
import { Link, NavLink } from 'react-router-dom'
import { Database, X } from 'lucide-react'
import { BRAND } from '../../config/brand.js'
import { AttendixMark } from '../ui/index.js'
import { ROLE_HOME, getNavigationGroups } from './navigation.js'

export function SidebarItem({ item, collapsed = false, onNavigate }) {
  const Icon = item.icon
  return (
    <NavLink
      to={item.path}
      end={item.path === '/'}
      onClick={onNavigate}
      title={collapsed ? item.title : undefined}
      aria-label={collapsed ? item.title : undefined}
      data-tooltip={collapsed ? item.title : undefined}
      className={({ isActive }) =>
        ['cc-nav-item', isActive ? 'cc-nav-item--active' : '', collapsed ? 'cc-nav-item--collapsed' : '']
          .filter(Boolean)
          .join(' ')
      }
    >
      <Icon size={19} strokeWidth={1.85} className="cc-nav-icon" aria-hidden="true" />
      {!collapsed && <span className="cc-nav-label">{item.title}</span>}
    </NavLink>
  )
}

export function SidebarGroup({ group, collapsed = false, onNavigate }) {
  return (
    <div className="cc-nav-group" role="group" aria-label={group.label}>
      {collapsed ? (
        <span className="cc-nav-divider" aria-hidden="true" />
      ) : (
        <p className="cc-nav-group-label">{group.label}</p>
      )}
      <div className="cc-nav-list">
        {group.items.map((item) => (
          <SidebarItem key={item.path} item={item} collapsed={collapsed} onNavigate={onNavigate} />
        ))}
      </div>
    </div>
  )
}

function SidebarInner({ role, collapsed = false, onNavigate, closeButton }) {
  const groups = getNavigationGroups(role)
  const homePath = ROLE_HOME[role] || '/'

  return (
    <div className={`cc-sidebar-inner ${collapsed ? 'cc-sidebar-inner--collapsed' : ''}`.trim()}>
      <div className="cc-sidebar-brand-row">
        <Link
          to={homePath}
          className="cc-sidebar-brand"
          onClick={onNavigate}
          title={collapsed ? `${BRAND.name} · ${BRAND.shortTagline}` : undefined}
          aria-label={`${BRAND.name} — Về trang chính`}
        >
          <span className="cc-brand-mark" aria-hidden="true">
            <AttendixMark size={38} />
          </span>
          {!collapsed && (
            <span className="cc-brand-text">
              <strong>{BRAND.name}</strong>
              <small>{BRAND.shortTagline}</small>
            </span>
          )}
        </Link>
        {closeButton}
      </div>

      <nav className="cc-sidebar-nav" aria-label="Điều hướng chính">
        {groups.map((group) => (
          <SidebarGroup key={group.id} group={group} collapsed={collapsed} onNavigate={onNavigate} />
        ))}
      </nav>

      <footer
        className="cc-sidebar-footer"
        title={collapsed ? 'Lưu trữ cục bộ · SQLite' : undefined}
      >
        <span className="cc-sidebar-footer-icon" aria-hidden="true">
          <Database size={16} />
        </span>
        {!collapsed && (
          <div className="cc-sidebar-footer-text">
            <strong>Lưu trữ cục bộ</strong>
            <small>Cơ sở dữ liệu SQLite</small>
          </div>
        )}
      </footer>
    </div>
  )
}

export const Sidebar = memo(function Sidebar({ role, collapsed = false }) {
  return (
    <aside
      className={`cc-sidebar ${collapsed ? 'cc-sidebar--collapsed' : ''}`.trim()}
      aria-label="Thanh điều hướng bên"
    >
      <SidebarInner role={role} collapsed={collapsed} />
    </aside>
  )
})

export function MobileNavigation({ open, role, onClose }) {
  const dialogRef = useRef(null)
  const titleId = useId()

  useEffect(() => {
    if (!open) return
    const dialog = dialogRef.current
    const previousFocus = document.activeElement
    if (dialog && !dialog.open) dialog.showModal()
    return () => {
      if (dialog?.open) dialog.close()
      if (previousFocus && typeof previousFocus.focus === 'function') {
        previousFocus.focus()
      }
    }
  }, [open])

  if (!open) return null

  return (
    <dialog
      ref={dialogRef}
      className="cc-mobile-drawer"
      aria-labelledby={titleId}
      onCancel={(event) => {
        if (event.target !== event.currentTarget) return
        event.preventDefault()
        onClose()
      }}
      onClick={(event) => {
        if (event.target === event.currentTarget) onClose()
      }}
    >
      <h2 id={titleId} className="sr-only">Điều hướng chính</h2>
      <SidebarInner
        role={role}
        collapsed={false}
        onNavigate={onClose}
        closeButton={
          <button
            type="button"
            className="cc-drawer-close"
            aria-label="Đóng menu điều hướng"
            onClick={onClose}
            autoFocus
          >
            <X size={20} aria-hidden="true" />
          </button>
        }
      />
    </dialog>
  )
}
