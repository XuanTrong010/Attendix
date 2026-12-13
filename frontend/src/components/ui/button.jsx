import { LoaderCircle } from 'lucide-react'

const variantMap = {
  primary: 'primary',
  secondary: 'secondary',
  outline: 'outline',
  ghost: 'ghost',
  danger: 'danger',
  icon: 'icon',
}

export function buttonClass(variant = 'primary', className = '', size = 'md') {
  const resolved = variantMap[variant] ?? 'primary'
  const sizeClass = resolved === 'icon' ? (size !== 'md' ? `ds-btn--icon-${size}` : '') : `ds-btn--${size}`
  return ['button', `button--${resolved}`, 'ds-btn', `ds-btn--${resolved}`, sizeClass, className]
    .filter(Boolean)
    .join(' ')
}

export function Button({
  variant = 'primary',
  size = 'md',
  className = '',
  type = 'button',
  loading = false,
  disabled = false,
  icon: Icon,
  leftIcon: LeftIcon,
  rightIcon: RightIcon,
  children,
  ...props
}) {
  const Leading = LeftIcon || Icon
  const isDisabled = disabled || loading
  const iconSize = size === 'sm' ? 15 : size === 'lg' ? 19 : 17

  return (
    <button
      type={type}
      className={buttonClass(variant, `${loading ? 'ds-btn--loading' : ''} ${className}`.trim(), size)}
      disabled={isDisabled}
      aria-busy={loading || undefined}
      {...props}
    >
      {loading ? (
        <LoaderCircle size={iconSize} className="ds-spin" aria-hidden="true" />
      ) : (
        Leading && <Leading size={iconSize} aria-hidden="true" />
      )}
      {children}
      {!loading && RightIcon && <RightIcon size={iconSize} aria-hidden="true" />}
    </button>
  )
}

export function IconButton({
  icon: Icon,
  label,
  variant = 'ghost',
  size = 'md',
  loading = false,
  disabled = false,
  className = '',
  children,
  ...props
}) {
  const iconSize = size === 'sm' ? 16 : size === 'lg' ? 20 : 18
  return (
    <button
      type="button"
      aria-label={label}
      title={props.title ?? label}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
      className={['button', 'button--icon', 'ds-icon-btn', `ds-icon-btn--${variant}`, `ds-icon-btn--${size}`, className]
        .filter(Boolean)
        .join(' ')}
      {...props}
    >
      {loading ? (
        <LoaderCircle size={iconSize} className="ds-spin" aria-hidden="true" />
      ) : Icon ? (
        <Icon size={iconSize} aria-hidden="true" />
      ) : (
        children
      )}
    </button>
  )
}
