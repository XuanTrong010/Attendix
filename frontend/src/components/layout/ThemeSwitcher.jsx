import { useEffect, useId, useRef, useState } from 'react'
import { Check, Monitor, Moon, Sun } from 'lucide-react'
import { THEME_OPTIONS } from '../../utils/theme.js'
import { useTheme } from '../../hooks/use-theme.jsx'

const OPTION_ICON = {
  light: Sun,
  dark: Moon,
  system: Monitor,
}

export function ThemeSwitcher({ variant = 'header' }) {
  const { preference, setPreference } = useTheme()
  const [open, setOpen] = useState(false)
  const containerRef = useRef(null)
  const triggerRef = useRef(null)
  const menuRef = useRef(null)
  const menuId = useId()

  const CurrentIcon = OPTION_ICON[preference] || Sun
  const currentOption = THEME_OPTIONS.find((opt) => opt.value === preference) || THEME_OPTIONS[0]

  useEffect(() => {
    if (!open) return undefined
    const firstItem = menuRef.current?.querySelector('[role="menuitemradio"][aria-checked="true"]')
      || menuRef.current?.querySelector('[role="menuitemradio"]')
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
    const items = [...(menuRef.current?.querySelectorAll('[role="menuitemradio"]') ?? [])]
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
    <div className={`cc-theme-switcher cc-theme-switcher--${variant}`} ref={containerRef}>
      <button
        ref={triggerRef}
        type="button"
        className="cc-theme-trigger"
        title={`Chế độ giao diện: ${currentOption.label}`}
        aria-label={`Chuyển chế độ giao diện (hiện tại: ${currentOption.label})`}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        onClick={() => setOpen((prev) => !prev)}
      >
        <CurrentIcon size={17} aria-hidden="true" />
      </button>

      {open && (
        <div
          ref={menuRef}
          id={menuId}
          className="cc-theme-popover"
          role="menu"
          aria-label="Chọn chế độ giao diện"
          onKeyDown={handleMenuKeyDown}
        >
          <div className="cc-theme-popover-title">Chế độ giao diện</div>
          {THEME_OPTIONS.map((option) => {
            const Icon = OPTION_ICON[option.value] || Sun
            const checked = preference === option.value
            return (
              <button
                key={option.value}
                type="button"
                role="menuitemradio"
                aria-checked={checked}
                className={`cc-theme-option ${checked ? 'cc-theme-option--active' : ''}`.trim()}
                onClick={() => {
                  setPreference(option.value)
                  setOpen(false)
                  triggerRef.current?.focus()
                }}
              >
                <span className="cc-theme-option-icon" aria-hidden="true">
                  <Icon size={16} />
                </span>
                <span className="cc-theme-option-text">
                  <strong>{option.label}</strong>
                  <small>{option.subtitle}</small>
                </span>
                {checked && <Check size={15} className="cc-theme-option-check" aria-hidden="true" />}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}
