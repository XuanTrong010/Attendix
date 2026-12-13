import { useEffect, useId, useRef } from 'react'
import { Search, X } from 'lucide-react'

function mergeDescribedBy(...ids) {
  const list = ids.filter(Boolean)
  return list.length ? list.join(' ') : undefined
}

export function Input({
  label,
  showLabel = true,
  icon: Icon,
  helperText,
  error,
  className = '',
  id: providedId,
  required,
  'aria-invalid': ariaInvalid,
  'aria-describedby': ariaDescribedBy,
  ...props
}) {
  const autoId = useId()
  const id = providedId || autoId
  const hintId = helperText ? `${id}-hint` : undefined
  const errorId = error ? `${id}-error` : undefined
  const invalid = Boolean(error) || ariaInvalid === true || ariaInvalid === 'true'

  return (
    <div className={`field ds-field ${className}`.trim()}>
      {label && (
        <label htmlFor={id} className={showLabel ? 'field-label ds-field-label' : 'sr-only'}>
          {label}
          {showLabel && required && <span className="ds-required" aria-hidden="true"> *</span>}
        </label>
      )}
      <span className={`input-wrap ds-input-wrap ${Icon ? 'ds-input-wrap--icon' : ''}`.trim()}>
        {Icon && <Icon size={17} aria-hidden="true" />}
        <input
          id={id}
          className="input ds-input"
          required={required}
          aria-invalid={invalid || undefined}
          aria-describedby={mergeDescribedBy(ariaDescribedBy, errorId, hintId)}
          {...props}
        />
      </span>
      {error && <p id={errorId} className="field-error ds-field-error" role="alert">{error}</p>}
      {!error && helperText && <p id={hintId} className="ds-field-hint">{helperText}</p>}
    </div>
  )
}

export function SearchInput({ onClear, value, className = '', ...props }) {
  const showClear = Boolean(onClear && value)
  return (
    <div className={`ds-search-input ${showClear ? 'ds-search-input--clearable' : ''} ${className}`.trim()}>
      <Input type="search" showLabel={false} icon={Search} value={value} {...props} />
      {showClear && (
        <button
          type="button"
          className="ds-search-clear"
          aria-label="Xóa từ khóa tìm kiếm"
          onClick={onClear}
        >
          <X size={14} aria-hidden="true" />
        </button>
      )}
    </div>
  )
}

export function Select({
  label,
  showLabel = true,
  helperText,
  error,
  options,
  placeholder,
  children,
  className = '',
  id: providedId,
  required,
  'aria-invalid': ariaInvalid,
  'aria-describedby': ariaDescribedBy,
  ...props
}) {
  const autoId = useId()
  const id = providedId || autoId
  const labelId = `${id}-label`
  const hintId = helperText ? `${id}-hint` : undefined
  const errorId = error ? `${id}-error` : undefined
  const invalid = Boolean(error) || ariaInvalid === true || ariaInvalid === 'true'

  return (
    <div className={`field ds-field ${className}`.trim()}>
      {label && (
        <label htmlFor={id} id={labelId} className={showLabel ? 'field-label ds-field-label' : 'sr-only'}>
          {label}
          {showLabel && required && <span className="ds-required" aria-hidden="true"> *</span>}
        </label>
      )}
      <select
        id={id}
        className="select ds-select"
        aria-labelledby={label ? labelId : undefined}
        required={required}
        aria-invalid={invalid || undefined}
        aria-describedby={mergeDescribedBy(ariaDescribedBy, errorId, hintId)}
        {...props}
      >
        {placeholder && <option value="">{placeholder}</option>}
        {options
          ? options.map((opt) => (
              <option key={opt.value} value={opt.value} disabled={opt.disabled}>
                {opt.label ?? opt.text}
              </option>
            ))
          : children}
      </select>
      {error && <p id={errorId} className="field-error ds-field-error" role="alert">{error}</p>}
      {!error && helperText && <p id={hintId} className="ds-field-hint">{helperText}</p>}
    </div>
  )
}

export function Textarea({
  label,
  showLabel = true,
  helperText,
  error,
  rows = 3,
  className = '',
  id: providedId,
  required,
  'aria-invalid': ariaInvalid,
  'aria-describedby': ariaDescribedBy,
  ...props
}) {
  const autoId = useId()
  const id = providedId || autoId
  const hintId = helperText ? `${id}-hint` : undefined
  const errorId = error ? `${id}-error` : undefined
  const invalid = Boolean(error) || ariaInvalid === true || ariaInvalid === 'true'

  return (
    <div className={`field ds-field ${className}`.trim()}>
      {label && (
        <label htmlFor={id} className={showLabel ? 'field-label ds-field-label' : 'sr-only'}>
          {label}
          {showLabel && required && <span className="ds-required" aria-hidden="true"> *</span>}
        </label>
      )}
      <textarea
        id={id}
        rows={rows}
        className="input ds-textarea"
        required={required}
        aria-invalid={invalid || undefined}
        aria-describedby={mergeDescribedBy(ariaDescribedBy, errorId, hintId)}
        {...props}
      />
      {error && <p id={errorId} className="field-error ds-field-error" role="alert">{error}</p>}
      {!error && helperText && <p id={hintId} className="ds-field-hint">{helperText}</p>}
    </div>
  )
}

export function Checkbox({
  label,
  description,
  error,
  indeterminate = false,
  className = '',
  id: providedId,
  ...props
}) {
  const autoId = useId()
  const id = providedId || autoId
  const ref = useRef(null)
  const errorId = error ? `${id}-error` : undefined

  useEffect(() => {
    if (ref.current) ref.current.indeterminate = Boolean(indeterminate)
  }, [indeterminate])

  return (
    <div className={`ds-check-field ${className}`.trim()}>
      <label className="ds-check-label" htmlFor={id}>
        <input
          ref={ref}
          id={id}
          type="checkbox"
          className="ds-checkbox"
          aria-invalid={Boolean(error) || undefined}
          aria-describedby={errorId}
          {...props}
        />
        <span className="ds-check-content">
          {label && <span className="ds-check-title">{label}</span>}
          {description && <span className="ds-check-desc">{description}</span>}
        </span>
      </label>
      {error && <p id={errorId} className="field-error ds-field-error" role="alert">{error}</p>}
    </div>
  )
}

export function Radio({
  label,
  description,
  className = '',
  id: providedId,
  ...props
}) {
  const autoId = useId()
  const id = providedId || autoId
  return (
    <label className={`ds-check-label ${className}`.trim()} htmlFor={id}>
      <input id={id} type="radio" className="ds-radio" {...props} />
      <span className="ds-check-content">
        {label && <span className="ds-check-title">{label}</span>}
        {description && <span className="ds-check-desc">{description}</span>}
      </span>
    </label>
  )
}

export function RadioGroup({ label, helperText, error, children, className = '', inline = false }) {
  const groupId = useId()
  return (
    <fieldset className={`ds-radio-group ${inline ? 'ds-radio-group--inline' : ''} ${className}`.trim()}>
      {label && <legend className="field-label ds-field-label">{label}</legend>}
      <div className="ds-radio-list" role="radiogroup" aria-describedby={error ? `${groupId}-err` : undefined}>
        {children}
      </div>
      {error && <p id={`${groupId}-err`} className="field-error ds-field-error" role="alert">{error}</p>}
      {!error && helperText && <p className="ds-field-hint">{helperText}</p>}
    </fieldset>
  )
}

export function Switch({
  label,
  description,
  checked = false,
  disabled = false,
  onChange,
  className = '',
  id: providedId,
}) {
  const autoId = useId()
  const id = providedId || autoId
  const labelId = `${id}-label`

  return (
    <div className={`ds-switch-field ${disabled ? 'ds-switch-field--disabled' : ''} ${className}`.trim()}>
      <button
        id={id}
        type="button"
        role="switch"
        aria-checked={Boolean(checked)}
        aria-labelledby={label ? labelId : undefined}
        disabled={disabled}
        className={`ds-switch ${checked ? 'ds-switch--on' : ''}`.trim()}
        onClick={() => onChange?.(!checked)}
      >
        <span className="ds-switch-thumb" aria-hidden="true" />
      </button>
      {(label || description) && (
        <label htmlFor={id} id={labelId} className="ds-check-content ds-switch-text">
          {label && <span className="ds-check-title">{label}</span>}
          {description && <span className="ds-check-desc">{description}</span>}
        </label>
      )}
    </div>
  )
}
