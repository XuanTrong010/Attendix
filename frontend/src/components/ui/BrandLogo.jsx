import { BRAND } from '../../config/brand.js'

export function AttendixMark({ size = 38, className = '', title }) {
  return (
    <svg
      xmlns="http://www.w3.org/2000/svg"
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      className={className || undefined}
      role={title ? 'img' : undefined}
      aria-label={title || undefined}
      aria-hidden={title ? undefined : true}
    >
      <rect width="40" height="40" rx="10" fill="var(--color-brand-mark, #142C49)" />
      <path
        d="M9.5 14.5V11.5C9.5 10.4 10.4 9.5 11.5 9.5H14.5"
        stroke="#FFFFFF"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M25.5 9.5H28.5C29.6 9.5 30.5 10.4 30.5 11.5V14.5"
        stroke="#FFFFFF"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M30.5 25.5V28.5C30.5 29.6 29.6 30.5 28.5 30.5H25.5"
        stroke="#FFFFFF"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M14.5 30.5H11.5C10.4 30.5 9.5 29.6 9.5 28.5V25.5"
        stroke="#FFFFFF"
        strokeWidth="2.5"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <path
        d="M14.5 20.5L18.3 24.3L26 16.2"
        stroke="#FFFFFF"
        strokeWidth="3"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  )
}

export function AttendixLogo({
  size = 'md',
  subtitle = BRAND.shortTagline,
  showText = true,
  className = '',
}) {
  const iconSize = size === 'lg' ? 44 : size === 'sm' ? 32 : 38
  return (
    <span className={`cc-brand-wordmark ${className}`.trim()}>
      <AttendixMark size={iconSize} />
      {showText && (
        <span className="cc-brand-text">
          <strong>{BRAND.name}</strong>
          {subtitle && <small>{subtitle}</small>}
        </span>
      )}
    </span>
  )
}
