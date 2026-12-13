import { memo } from 'react'
import { NavLink } from 'react-router-dom'
import { Menu } from 'lucide-react'
import { getMobileBottomNavItems } from './navigation.js'

export const MobileBottomNav = memo(function MobileBottomNav({ role, mobileOpen, onOpenMore }) {
  const items = getMobileBottomNavItems(role)
  if (!items.length) return null

  return (
    <nav className="cc-mobile-bottom-nav" aria-label="Điều hướng chính trên di động">
      {items.map((item) => {
        const Icon = item.icon
        return (
          <NavLink
            key={item.path}
            to={item.path}
            end={item.path === '/'}
            className={({ isActive }) =>
              `cc-bottom-nav-item ${isActive ? 'cc-bottom-nav-item--active' : ''}`.trim()
            }
          >
            <Icon size={20} className="cc-bottom-nav-icon" aria-hidden="true" />
            <span className="cc-bottom-nav-label">{item.shortTitle}</span>
          </NavLink>
        )
      })}
      <button
        type="button"
        className={`cc-bottom-nav-item ${mobileOpen ? 'cc-bottom-nav-item--active' : ''}`.trim()}
        aria-label="Mở thêm chức năng"
        aria-haspopup="dialog"
        aria-expanded={mobileOpen}
        onClick={onOpenMore}
      >
        <Menu size={20} className="cc-bottom-nav-icon" aria-hidden="true" />
        <span className="cc-bottom-nav-label">Thêm</span>
      </button>
    </nav>
  )
})
