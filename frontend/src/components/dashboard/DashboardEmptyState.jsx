import { memo } from 'react'

export const DashboardEmptyState = memo(function DashboardEmptyState({
  icon: Icon,
  title,
  description,
  action,
}) {
  return (
    <div className="cc-dash-empty" role="status">
      {Icon && (
        <span className="cc-dash-empty-icon" aria-hidden="true">
          <Icon size={20} />
        </span>
      )}
      <strong className="cc-dash-empty-title">{title}</strong>
      {description && <p className="cc-dash-empty-desc">{description}</p>}
      {action && <div className="cc-dash-empty-action">{action}</div>}
    </div>
  )
})
