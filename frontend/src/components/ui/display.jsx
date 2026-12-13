import { useId, useRef } from 'react'
import { ChevronRight } from 'lucide-react'
import { Link } from 'react-router-dom'

const toneAliases = {
  neutral: 'neutral',
  primary: 'primary',
  blue: 'primary',
  info: 'info',
  success: 'success',
  teal: 'success',
  warning: 'warning',
  amber: 'warning',
  danger: 'danger',
  violet: 'primary',
}

export function getInitials(name = '') {
  const parts = String(name).trim().split(/\s+/).filter(Boolean)
  if (!parts.length) return '?'
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return parts.slice(-2).map((word) => word[0]).join('').toUpperCase()
}

export function Avatar({
  name = '',
  src,
  alt,
  size = 'md',
  tone = 'primary',
  className = '',
}) {
  const resolvedTone = toneAliases[tone] ?? 'primary'
  return (
    <span
      className={`ds-avatar ds-avatar--${size} ds-avatar--${resolvedTone} ${className}`.trim()}
      aria-hidden={!alt && !src ? 'true' : undefined}
    >
      {src ? <img src={src} alt={alt || name} /> : getInitials(name)}
    </span>
  )
}

export function Badge({
  tone = 'neutral',
  size = 'md',
  dot = false,
  icon: Icon,
  className = '',
  children,
}) {
  const resolved = toneAliases[tone] ?? 'neutral'
  return (
    <span className={`badge badge--${tone} ds-badge ds-badge--${resolved} ds-badge--${size} ${className}`.trim()}>
      {dot && <span className="ds-badge-dot" aria-hidden="true" />}
      {Icon && <Icon size={12} aria-hidden="true" />}
      <span>{children}</span>
    </span>
  )
}

export function StatusBadge({ tone = 'neutral', size = 'md', dot = true, ...props }) {
  return <Badge tone={tone} size={size} dot={dot} {...props} />
}

export function Card({
  className = '',
  as: Tag = 'section',
  padding = 'none',
  interactive = false,
  ...props
}) {
  return (
    <Tag
      className={[
        'card',
        'ds-card',
        padding !== 'none' ? `ds-card--pad-${padding}` : '',
        interactive ? 'ds-card--interactive' : '',
        className,
      ].filter(Boolean).join(' ')}
      {...props}
    />
  )
}

export function CardHeader({ title, description, action, children, className = '' }) {
  return (
    <header className={`card-header ds-card-header ${className}`.trim()}>
      <div className="ds-card-header-text">
        <h2>{title}</h2>
        {description && <p>{description}</p>}
      </div>
      {(action || children) && <div className="ds-card-header-action">{action || children}</div>}
    </header>
  )
}

export function CardBody({ className = '', children }) {
  return <div className={`ds-card-body ${className}`.trim()}>{children}</div>
}

export function CardFooter({ className = '', children }) {
  return <footer className={`ds-card-footer ${className}`.trim()}>{children}</footer>
}

export function StatCard({
  label,
  value,
  hint,
  icon: Icon,
  tone = 'primary',
  trend,
  loading = false,
  className = '',
}) {
  const resolved = toneAliases[tone] ?? 'primary'
  return (
    <Card className={`metric ds-stat-card ${className}`.trim()}>
      <div className="ds-stat-top">
        <span className="ds-stat-label">{label}</span>
        {Icon && (
          <span className={`ds-icon-tile ds-icon-tile--${resolved}`} aria-hidden="true">
            <Icon size={18} />
          </span>
        )}
      </div>
      {loading ? (
        <div className="ds-stat-skeleton" aria-hidden="true">
          <span className="ds-skeleton ds-skeleton--stat-value" />
          <span className="ds-skeleton ds-skeleton--stat-hint" />
        </div>
      ) : (
        <>
          <p className="ds-stat-value">{value}</p>
          {(hint || trend) && (
            <div className="ds-stat-meta">
              {trend && <Badge tone={trend.tone ?? 'neutral'} size="sm">{trend.label}</Badge>}
              {hint && <span className="ds-stat-hint">{hint}</span>}
            </div>
          )}
        </>
      )}
    </Card>
  )
}

export function Breadcrumb({ items = [], className = '' }) {
  if (!items.length) return null
  return (
    <nav aria-label="Đường dẫn" className={`ds-breadcrumb ${className}`.trim()}>
      <ol>
        {items.map((item, index) => {
          const isLast = index === items.length - 1
          return (
            <li key={`${item.label}-${index}`}>
              {index > 0 && <ChevronRight size={14} className="ds-breadcrumb-sep" aria-hidden="true" />}
              {isLast || !item.to ? (
                <span aria-current={isLast ? 'page' : undefined} className={isLast ? 'ds-breadcrumb-current' : 'ds-breadcrumb-muted'}>
                  {item.label}
                </span>
              ) : (
                <Link to={item.to} className="ds-breadcrumb-link">{item.label}</Link>
              )}
            </li>
          )
        })}
      </ol>
    </nav>
  )
}

export function Tabs({ tabs = [], value, onChange, label = 'Chuyển thẻ', className = '' }) {
  const baseId = useId()
  const listRef = useRef(null)

  function handleKeyDown(event, index) {
    const enabledIndices = tabs
      .map((tab, idx) => (tab.disabled ? -1 : idx))
      .filter((idx) => idx !== -1)
    const currentPos = enabledIndices.indexOf(index)
    if (currentPos === -1) return

    let nextPos = null
    if (event.key === 'ArrowRight') nextPos = (currentPos + 1) % enabledIndices.length
    else if (event.key === 'ArrowLeft') nextPos = (currentPos - 1 + enabledIndices.length) % enabledIndices.length
    else if (event.key === 'Home') nextPos = 0
    else if (event.key === 'End') nextPos = enabledIndices.length - 1

    if (nextPos !== null) {
      event.preventDefault()
      const targetIndex = enabledIndices[nextPos]
      const targetTab = tabs[targetIndex]
      onChange?.(targetTab.value)
      const buttons = listRef.current?.querySelectorAll('[role="tab"]')
      buttons?.[targetIndex]?.focus()
    }
  }

  const activeTab = tabs.find((tab) => tab.value === value) ?? tabs[0]

  return (
    <div className={`ds-tabs ${className}`.trim()}>
      <div ref={listRef} className="ds-tablist" role="tablist" aria-label={label}>
        {tabs.map((tab, index) => {
          const selected = tab.value === activeTab?.value
          const Icon = tab.icon
          return (
            <button
              key={tab.value}
              id={`${baseId}-tab-${tab.value}`}
              type="button"
              role="tab"
              aria-selected={selected}
              aria-controls={tab.content !== undefined ? `${baseId}-panel-${tab.value}` : undefined}
              tabIndex={selected ? 0 : -1}
              disabled={tab.disabled}
              className={`ds-tab ${selected ? 'ds-tab--active' : ''}`.trim()}
              onClick={() => onChange?.(tab.value)}
              onKeyDown={(event) => handleKeyDown(event, index)}
            >
              {Icon && <Icon size={15} aria-hidden="true" />}
              <span>{tab.label}</span>
              {tab.count !== undefined && <span className="ds-tab-count">{tab.count}</span>}
            </button>
          )
        })}
      </div>
      {activeTab?.content !== undefined && (
        <div
          id={`${baseId}-panel-${activeTab.value}`}
          role="tabpanel"
          aria-labelledby={`${baseId}-tab-${activeTab.value}`}
          className="ds-tabpanel"
        >
          {activeTab.content}
        </div>
      )}
    </div>
  )
}
